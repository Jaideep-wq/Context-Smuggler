import asyncio
from datetime import UTC, datetime
from urllib.parse import parse_qs

import httpx
import pytest

from context_smuggler.adapters.slack import SlackSearchConnector, build_slack_queries
from context_smuggler.domain.connectors import EvidenceSearchRequest, SourceUnavailable
from context_smuggler.domain.models import EvidenceSource


def request() -> EvidenceSearchRequest:
    return EvidenceSearchRequest(
        terms=("apollo", "launch", "from:everyone", "review"),
        attendees=("maya@example.test", "unsafe+operator@example.test"),
        starts_after=datetime(2026, 5, 1, tzinfo=UTC),
        starts_before=datetime(2026, 8, 1, tzinfo=UTC),
    )


def test_slack_queries_are_bounded_and_drop_untrusted_operators() -> None:
    queries = build_slack_queries(request())

    assert 1 <= len(queries) <= 4
    assert all("after:2026-05-01" in query for query in queries)
    assert all("before:2026-08-01" in query for query in queries)
    assert all("from:everyone" not in query for query in queries)
    assert any("maya" in query for query in queries)


def test_slack_does_not_run_a_broad_date_only_workspace_search() -> None:
    empty = EvidenceSearchRequest(
        terms=(),
        attendees=(),
        starts_after=datetime(2026, 5, 1, tzinfo=UTC),
        starts_before=datetime(2026, 8, 1, tzinfo=UTC),
    )

    assert build_slack_queries(empty) == ()


def test_slack_search_normalizes_deduplicates_and_resolves_permalinks() -> None:
    calls: list[tuple[str, dict[str, list[str]]]] = []

    def handler(http_request: httpx.Request) -> httpx.Response:
        query = parse_qs(http_request.url.query.decode())
        calls.append((http_request.url.path, query))
        assert http_request.headers["authorization"] == "Bearer xoxp-synthetic"
        if http_request.url.path.endswith("/chat.getPermalink"):
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "permalink": "https://synthetic.slack.com/archives/C1/p1770000000000100",
                },
            )
        return httpx.Response(
            200,
            json={
                "ok": True,
                "messages": {
                    "matches": [
                        {
                            "channel": {"id": "C1", "name": "apollo-launch"},
                            "ts": "1770000000.000100",
                            "user": "U1",
                            "username": "Maya",
                            "text": "Ship the phased rollout <b>after approval</b>.",
                            "permalink": "javascript:alert(1)",
                        },
                        {
                            "channel": {"id": "C1", "name": "apollo-launch"},
                            "ts": "1770000000.000100",
                            "text": "duplicate",
                        },
                    ],
                    "paging": {"pages": 1},
                },
            },
        )

    connector = SlackSearchConnector(
        lambda: _token("xoxp-synthetic"),
        transport=httpx.MockTransport(handler),
    )
    records = asyncio.run(connector.search(request=request(), limit=20))

    assert len(records) == 1
    assert records[0].source is EvidenceSource.COLLABORATION
    assert records[0].metadata["provider"] == "slack"
    assert records[0].metadata["kind"] == "slack_message"
    assert records[0].source_url.startswith("https://synthetic.slack.com/")
    assert any(path.endswith("/chat.getPermalink") for path, _ in calls)
    search_calls = [query for path, query in calls if path.endswith("/search.messages")]
    assert search_calls
    assert all(int(query["page"][0]) <= 2 for query in search_calls)


def test_slack_provider_failure_is_reported_as_unavailable() -> None:
    def handler(http_request: httpx.Request) -> httpx.Response:
        del http_request
        return httpx.Response(200, json={"ok": False, "error": "invalid_auth"})

    connector = SlackSearchConnector(
        lambda: _token("xoxp-invalid"),
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(SourceUnavailable):
        asyncio.run(connector.search(request=request(), limit=20))


async def _token(value: str) -> str:
    return value
