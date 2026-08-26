import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from context_smuggler.adapters.calendar_google import (
    CalendarAuthorizationError,
    GoogleCalendarAdapter,
)
from context_smuggler.domain.eligibility import EligibilityReason, classify_event
from context_smuggler.domain.models import EventStatus, EventType, ResponseStatus


async def access_token() -> str:
    return "ephemeral-access-token"


def event_payload(
    *,
    event_id: str = "evt-live-1",
    status: str = "confirmed",
    start: str = "2026-08-24T10:00:00+05:30",
) -> dict[str, object]:
    return {
        "id": event_id,
        "etag": '"live-etag-1"',
        "status": status,
        "htmlLink": "https://calendar.google.com/calendar/event?eid=live-test",
        "summary": "Apollo Live Review",
        "description": "Review the synthetic launch plan.",
        "visibility": "private",
        "eventType": "default",
        "start": {"dateTime": start, "timeZone": "Asia/Kolkata"},
        "end": {"dateTime": "2026-08-24T10:45:00+05:30", "timeZone": "Asia/Kolkata"},
        "organizer": {
            "email": "owner@example.test",
            "displayName": "Owner",
            "self": True,
        },
        "attendees": [
            {
                "email": "owner@example.test",
                "displayName": "Owner",
                "self": True,
                "responseStatus": "accepted",
            },
            {
                "email": "maya@example.test",
                "displayName": "Maya",
                "responseStatus": "tentative",
            },
        ],
        "recurringEventId": "series-live-apollo",
        "originalStartTime": {
            "dateTime": "2026-08-24T09:30:00+05:30",
            "timeZone": "Asia/Kolkata",
        },
        "attachments": [
            {
                "fileUrl": "https://drive.google.com/open?id=synthetic",
                "fileId": "file-synthetic",
            }
        ],
    }


def test_list_maps_real_calendar_fields_and_uses_bounded_read_only_request() -> None:
    observed: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        observed.append(request)
        return httpx.Response(200, json={"items": [event_payload()]})

    adapter = GoogleCalendarAdapter(
        access_token,
        transport=httpx.MockTransport(handler),
    )

    events = asyncio.run(
        adapter.list_events(
            starts_after=datetime(2026, 8, 24, 3, tzinfo=UTC),
            starts_before=datetime(2026, 8, 25, 3, tzinfo=UTC),
        )
    )

    assert len(events) == 1
    event = events[0]
    assert event.event_id == "evt-live-1"
    assert event.title == "Apollo Live Review"
    assert event.status is EventStatus.CONFIRMED
    assert event.event_type is EventType.DEFAULT
    assert event.self_response_status is ResponseStatus.ACCEPTED
    assert event.attendees[1].response_status is ResponseStatus.TENTATIVE
    assert event.recurring_event_id == "series-live-apollo"
    assert event.original_start_at == datetime.fromisoformat("2026-08-24T09:30:00+05:30")
    assert event.instance_key.endswith("2026-08-24T09:30:00+05:30")
    assert event.attachments == ("https://drive.google.com/open?id=synthetic",)
    request = observed[0]
    assert request.headers["authorization"] == "Bearer ephemeral-access-token"
    assert request.url.path == "/calendar/v3/calendars/primary/events"
    assert request.url.params["singleEvents"] == "true"
    assert request.url.params["showDeleted"] == "true"
    assert request.url.params["maxResults"] == "100"
    assert "timeMin" in request.url.params
    assert "timeMax" in request.url.params
    assert "fields" in request.url.params


def test_all_day_cancelled_and_declined_values_map_for_deterministic_policy() -> None:
    payload = event_payload(status="cancelled")
    payload["start"] = {"date": "2026-08-24"}
    payload["end"] = {"date": "2026-08-25"}
    attendees = payload["attendees"]
    assert isinstance(attendees, list)
    self_attendee = attendees[0]
    assert isinstance(self_attendee, dict)
    self_attendee["responseStatus"] = "declined"

    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json={"items": [payload]})

    event = asyncio.run(
        GoogleCalendarAdapter(
            access_token,
            transport=httpx.MockTransport(handler),
        ).list_events(
            starts_after=datetime(2026, 8, 23, tzinfo=UTC),
            starts_before=datetime(2026, 8, 25, tzinfo=UTC),
        )
    )[0]

    assert event.is_all_day
    assert event.status is EventStatus.CANCELLED
    assert event.self_response_status is ResponseStatus.DECLINED


def test_recurring_history_uses_instances_and_excludes_current_occurrence() -> None:
    current_payload = event_payload()
    previous_payload = event_payload(
        event_id="evt-live-previous",
        start="2026-08-17T10:00:00+05:30",
    )
    previous_payload["end"] = {
        "dateTime": "2026-08-17T10:45:00+05:30",
        "timeZone": "Asia/Kolkata",
    }
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path.endswith("/events/evt-live-1"):
            return httpx.Response(200, json=current_payload)
        return httpx.Response(200, json={"items": [previous_payload, current_payload]})

    adapter = GoogleCalendarAdapter(
        access_token,
        transport=httpx.MockTransport(handler),
    )
    current = asyncio.run(adapter.get_event("evt-live-1"))
    history = asyncio.run(adapter.list_history(current, limit=5))

    assert [item.event_id for item in history] == ["evt-live-previous"]
    assert calls[0].url.path.endswith("/events/evt-live-1")
    assert calls[1].url.path.endswith("/events/series-live-apollo/instances")
    assert calls[1].url.params["maxResults"] == "6"


def test_pagination_is_bounded_to_two_pages() -> None:
    pages = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal pages
        pages += 1
        return httpx.Response(
            200,
            json={
                "items": [event_payload(event_id=f"event-{pages}")],
                "nextPageToken": f"page-{pages + 1}",
            },
        )

    events = asyncio.run(
        GoogleCalendarAdapter(
            access_token,
            transport=httpx.MockTransport(handler),
        ).list_events(
            starts_after=datetime(2026, 8, 24, tzinfo=UTC),
            starts_before=datetime(2026, 8, 25, tzinfo=UTC),
        )
    )

    assert pages == 2
    assert [event.event_id for event in events] == ["event-1", "event-2"]


def test_authorization_failure_is_classified_without_provider_body() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            401,
            json={"error": {"message": "sensitive provider response"}},
        )

    adapter = GoogleCalendarAdapter(
        access_token,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CalendarAuthorizationError) as captured:
        asyncio.run(
            adapter.list_events(
                starts_after=datetime(2026, 8, 24, tzinfo=UTC),
                starts_before=datetime(2026, 8, 25, tzinfo=UTC),
            )
        )

    assert "sensitive provider response" not in str(captured.value)


def test_non_organizer_private_event_maps_only_visible_fields() -> None:
    payload = event_payload()
    organizer = payload["organizer"]
    assert isinstance(organizer, dict)
    organizer["self"] = False
    organizer["email"] = "organizer@example.test"

    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json=payload)

    event = asyncio.run(
        GoogleCalendarAdapter(
            access_token,
            transport=httpx.MockTransport(handler),
        ).get_event("evt-live-1")
    )

    assert event.organizer_email == "organizer@example.test"
    assert event.visibility == "private"
    assert event.self_response_status is ResponseStatus.ACCEPTED
    assert classify_event(event).eligible


def test_opaque_private_event_is_skipped_as_insufficient_meeting_context() -> None:
    payload = event_payload()
    payload.pop("summary")
    payload.pop("description")
    payload.pop("attendees")

    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json=payload)

    event = asyncio.run(
        GoogleCalendarAdapter(
            access_token,
            transport=httpx.MockTransport(handler),
        ).get_event("evt-live-1")
    )
    decision = classify_event(event)

    assert not decision.eligible
    assert decision.reason is EligibilityReason.NO_ATTENDEES
