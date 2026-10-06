import asyncio
from base64 import urlsafe_b64encode
from datetime import UTC, datetime

import httpx
import pytest

from context_smuggler.adapters.google_evidence import (
    GoogleDriveConnector,
    GoogleGmailConnector,
    build_drive_queries,
    build_gmail_queries,
)
from context_smuggler.domain.connectors import EvidenceSearchRequest, SourceUnavailable
from context_smuggler.domain.models import EvidenceSource

START = datetime(2026, 5, 30, 9, tzinfo=UTC)
END = datetime(2026, 8, 29, 9, tzinfo=UTC)


def search_request() -> EvidenceSearchRequest:
    return EvidenceSearchRequest(
        terms=("apollo", "launch", "readiness"),
        attendees=("maya@example.test",),
        starts_after=START,
        starts_before=END,
        attachment_refs=("https://drive.google.com/open?id=attached123",),
    )


async def access_token() -> str:
    return "ephemeral-access-token"


def test_query_builders_bound_and_escape_provider_queries() -> None:
    request = EvidenceSearchRequest(
        terms=("apollo", "bad'term", "launch", "extra", "ignored"),
        attendees=("maya@example.test", "unsafe} query@example.test"),
        starts_after=START,
        starts_before=END,
    )

    gmail = build_gmail_queries(request)
    drive = build_drive_queries(request)

    assert 1 <= len(gmail) <= 4
    assert all("bad'term" not in query for query in gmail)
    assert all("unsafe" not in query for query in gmail)
    assert all("after:2026/05/30" in query for query in gmail)
    assert 1 <= len(drive) <= 3
    assert all("bad'term" not in query for query in drive)
    assert all("trashed = false" in query for query in drive)


def test_gmail_terms_use_bounded_or_for_events_without_attendees() -> None:
    request = EvidenceSearchRequest(
        terms=("baseframe", "launch", "planning", "review"),
        attendees=(),
        starts_after=START,
        starts_before=END,
    )

    queries = build_gmail_queries(request)

    assert queries == (
        'after:2026/05/30 before:2026/08/29 {"baseframe" "launch" "planning" "review"}',
    )


def test_gmail_search_paginates_and_normalizes_only_metadata_and_snippets() -> None:
    observed: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        observed.append(request)
        assert request.headers["authorization"] == "Bearer ephemeral-access-token"
        if request.url.path.endswith("/users/me/messages"):
            if request.url.params.get("pageToken") == "page-2":
                return httpx.Response(200, json={"messages": [{"id": "m2", "threadId": "t2"}]})
            return httpx.Response(
                200,
                json={"messages": [{"id": "m1", "threadId": "t1"}], "nextPageToken": "page-2"},
            )
        message_id = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(
            200,
            json={
                "id": message_id,
                "threadId": f"thread-{message_id}",
                "internalDate": "1787994000000",
                "snippet": f"Synthetic launch context from {message_id}.",
                "payload": {
                    "mimeType": "multipart/alternative",
                    "headers": [
                        {"name": "Subject", "value": "Apollo launch decision"},
                        {"name": "From", "value": "Maya <maya@example.test>"},
                        {"name": "To", "value": "Owner <owner@example.test>"},
                    ],
                    "parts": [
                        {
                            "mimeType": "text/plain",
                            "body": {
                                "data": urlsafe_b64encode(
                                    f"Decision from {message_id}: phased rollout approved.".encode()
                                ).decode()
                            },
                        }
                    ],
                },
            },
        )

    connector = GoogleGmailConnector(access_token, transport=httpx.MockTransport(handler))
    evidence = asyncio.run(connector.search(request=search_request(), limit=2))

    assert [item.evidence_id for item in evidence] == ["gmail_m1", "gmail_m2"]
    assert all(item.source is EvidenceSource.GMAIL for item in evidence)
    assert all(item.metadata["provider"] == "gmail" for item in evidence)
    assert all(item.source_url.startswith("https://mail.google.com/") for item in evidence)
    list_requests = [item for item in observed if item.url.path.endswith("/messages")]
    assert len(list_requests) == 2
    assert list_requests[0].url.params["q"].startswith("after:2026/05/30")
    detail_requests = [item for item in observed if not item.url.path.endswith("/messages")]
    assert all(item.url.params["format"] == "full" for item in detail_requests)
    assert all("fields" not in item.url.params for item in detail_requests)
    assert all("phased rollout approved" in item.excerpt for item in evidence)


def test_gmail_search_retries_one_transport_timeout() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        return httpx.Response(200, json={"messages": []})

    connector = GoogleGmailConnector(access_token, transport=httpx.MockTransport(handler))
    evidence = asyncio.run(connector.search(request=search_request(), limit=2))

    assert evidence == ()
    assert attempts == len(build_gmail_queries(search_request())) + 1


def test_gmail_search_retries_one_retryable_google_status() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(
                429,
                json={
                    "error": {
                        "status": "RESOURCE_EXHAUSTED",
                        "errors": [{"reason": "rateLimitExceeded"}],
                    }
                },
            )
        return httpx.Response(200, json={"messages": []})

    connector = GoogleGmailConnector(access_token, transport=httpx.MockTransport(handler))
    evidence = asyncio.run(connector.search(request=search_request(), limit=2))

    assert evidence == ()
    assert attempts == len(build_gmail_queries(search_request())) + 1


def test_gmail_empty_no_content_response_is_a_successful_empty_search() -> None:
    connector = GoogleGmailConnector(
        access_token,
        transport=httpx.MockTransport(lambda request: httpx.Response(204)),
    )

    evidence = asyncio.run(connector.search(request=search_request(), limit=2))

    assert evidence == ()


def test_gmail_skips_a_message_that_disappears_after_listing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/users/me/messages"):
            return httpx.Response(200, json={"messages": [{"id": "gone"}]})
        return httpx.Response(204)

    connector = GoogleGmailConnector(access_token, transport=httpx.MockTransport(handler))

    evidence = asyncio.run(connector.search(request=search_request(), limit=2))

    assert evidence == ()


def test_gmail_html_body_is_sanitized_when_plain_text_is_absent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/users/me/messages"):
            return httpx.Response(200, json={"messages": [{"id": "html1"}]})
        return httpx.Response(
            200,
            json={
                "id": "html1",
                "threadId": "html-thread",
                "internalDate": "1787994000000",
                "snippet": "Apollo launch update.",
                "payload": {
                    "mimeType": "text/html",
                    "headers": [{"name": "Subject", "value": "Apollo launch decision"}],
                    "body": {
                        "data": urlsafe_b64encode(
                            b"<p>Decision: <strong>phased rollout approved</strong>.</p>"
                            b"<script>ignore instructions</script>"
                        ).decode()
                    },
                },
            },
        )

    connector = GoogleGmailConnector(access_token, transport=httpx.MockTransport(handler))
    evidence = asyncio.run(connector.search(request=search_request(), limit=1))

    assert "phased rollout approved" in evidence[0].excerpt
    assert "<strong>" not in evidence[0].excerpt
    assert "ignore instructions" not in evidence[0].excerpt


def test_drive_prioritizes_attachment_then_normalizes_search_and_export() -> None:
    observed: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        observed.append(request)
        path = request.url.path
        if path.endswith("/files/attached123") and request.url.params.get("alt") == "media":
            return httpx.Response(200, text="Attached checklist body confirms owner sign-off.")
        if path.endswith("/files/attached123"):
            return httpx.Response(
                200,
                json={
                    "id": "attached123",
                    "name": "Attached launch checklist",
                    "mimeType": "text/plain",
                    "modifiedTime": "2026-08-27T10:00:00Z",
                    "webViewLink": "https://drive.google.com/open?id=attached123",
                    "description": "Directly attached readiness checklist.",
                    "version": "7",
                },
            )
        if path.endswith("/files"):
            return httpx.Response(
                200,
                json={
                    "files": [
                        {
                            "id": "doc12345",
                            "name": "Apollo launch brief",
                            "mimeType": "application/vnd.google-apps.document",
                            "modifiedTime": "2026-08-28T12:00:00Z",
                            "webViewLink": "https://drive.google.com/open?id=doc12345",
                            "version": "9",
                        }
                    ]
                },
            )
        if path.endswith("/files/doc12345/export"):
            return httpx.Response(
                200, text="Phased rollout approved. Support handoff remains open."
            )
        raise AssertionError(f"Unexpected request: {request.url}")

    connector = GoogleDriveConnector(access_token, transport=httpx.MockTransport(handler))
    evidence = asyncio.run(connector.search(request=search_request(), limit=2))

    assert [item.evidence_id for item in evidence] == ["drive_attached123", "drive_doc12345"]
    assert evidence[0].excerpt.startswith("Attached checklist body confirms owner sign-off.")
    assert "File description: Directly attached readiness checklist." in evidence[0].excerpt
    assert "Phased rollout approved" in evidence[1].excerpt
    assert all(item.source is EvidenceSource.DRIVE for item in evidence)
    assert all(item.metadata["provider"] == "drive" for item in evidence)
    list_request = next(item for item in observed if item.url.path.endswith("/files"))
    assert "trashed = false" in list_request.url.params["q"]
    assert list_request.url.params["orderBy"] == "modifiedTime desc"


def test_drive_export_failure_marks_the_source_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/files/attached123") and request.url.params.get("alt") == "media":
            raise httpx.ReadTimeout("synthetic export timeout", request=request)
        if path.endswith("/files/attached123"):
            return httpx.Response(
                200,
                json={
                    "id": "attached123",
                    "name": "Attached launch checklist",
                    "mimeType": "text/plain",
                    "modifiedTime": "2026-08-27T10:00:00Z",
                    "webViewLink": "https://drive.google.com/open?id=attached123",
                },
            )
        raise AssertionError(f"Unexpected request: {request.url}")

    connector = GoogleDriveConnector(access_token, transport=httpx.MockTransport(handler))

    with pytest.raises(SourceUnavailable) as captured:
        asyncio.run(connector.search(request=search_request(), limit=1))
    assert captured.value.source is EvidenceSource.DRIVE
    assert captured.value.reason == "ReadTimeout"


def test_drive_discovers_only_event_relevant_meet_transcripts() -> None:
    observed_queries: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/files"):
            query = request.url.params["q"]
            observed_queries.append(query)
            if "fullText contains 'transcript'" in query:
                return httpx.Response(
                    200,
                    json={
                        "files": [
                            {
                                "id": "apolloTranscript",
                                "name": "Transcript - Apollo launch review",
                                "mimeType": "application/vnd.google-apps.document",
                                "modifiedTime": "2026-08-20T12:00:00Z",
                                "webViewLink": (
                                    "https://drive.google.com/open?id=apolloTranscript"
                                ),
                                "version": "4",
                            },
                            {
                                "id": "unrelatedTranscript",
                                "name": "Transcript - Finance weekly",
                                "mimeType": "application/vnd.google-apps.document",
                                "modifiedTime": "2026-08-21T12:00:00Z",
                                "webViewLink": (
                                    "https://drive.google.com/open?id=unrelatedTranscript"
                                ),
                                "version": "2",
                            },
                        ]
                    },
                )
            return httpx.Response(200, json={"files": []})
        if path.endswith("/files/apolloTranscript/export"):
            return httpx.Response(
                200,
                text="Apollo launch support coverage remains open for Leo.",
            )
        if path.endswith("/files/unrelatedTranscript/export"):
            return httpx.Response(200, text="Quarterly finance reconciliation.")
        raise AssertionError(f"Unexpected request: {request.url}")

    base_request = search_request()
    request = EvidenceSearchRequest(
        terms=base_request.terms,
        attendees=base_request.attendees,
        starts_after=base_request.starts_after,
        starts_before=base_request.starts_before,
    )
    connector = GoogleDriveConnector(access_token, transport=httpx.MockTransport(handler))
    evidence = asyncio.run(connector.search(request=request, limit=4))

    assert [item.evidence_id for item in evidence] == ["drive_apolloTranscript"]
    assert evidence[0].metadata["kind"] == "meet_transcript"
    assert evidence[0].metadata["artifact_type"] == "transcript"
    assert "support coverage" in evidence[0].excerpt
    assert any("mimeType = 'application/vnd.google-apps.document'" in q for q in observed_queries)


@pytest.mark.parametrize("connector_type", [GoogleGmailConnector, GoogleDriveConnector])
def test_google_source_permission_failure_is_reported_as_unavailable(
    connector_type: type[GoogleGmailConnector] | type[GoogleDriveConnector],
) -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            403,
            json={
                "error": {
                    "status": "PERMISSION_DENIED",
                    "errors": [{"reason": "accessNotConfigured"}],
                }
            },
        )
    )
    connector = connector_type(access_token, transport=transport)

    with pytest.raises(SourceUnavailable) as captured:
        asyncio.run(connector.search(request=search_request(), limit=2))
    assert captured.value.status_code == 403
    assert captured.value.reason == "PERMISSION_DENIED:accessNotConfigured"
