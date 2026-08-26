"""Read-only, bounded Google Calendar REST adapter."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, time
from enum import StrEnum
from typing import Any
from urllib.parse import quote

import httpx

from context_smuggler.domain.models import (
    Attendee,
    CalendarEvent,
    EventStatus,
    EventType,
    ResponseStatus,
)

CALENDAR_API_ROOT = "https://www.googleapis.com/calendar/v3"
EVENT_FIELDS = (
    "id,etag,status,htmlLink,summary,description,visibility,eventType,"
    "start,end,organizer,attendees,recurringEventId,originalStartTime,attachments"
)
LIST_FIELDS = f"nextPageToken,items({EVENT_FIELDS})"
MAX_PAGES = 2
MAX_RESULTS = 100


class CalendarProviderError(RuntimeError):
    """Calendar failed without exposing provider response content."""


class CalendarAuthorizationError(CalendarProviderError):
    """Calendar authorization must be reconnected."""


class CalendarPayloadError(CalendarProviderError):
    """Calendar returned an event that cannot be mapped safely."""


class GoogleCalendarAdapter:
    def __init__(
        self,
        access_token: Callable[[], Awaitable[str]],
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._access_token = access_token
        self._transport = transport

    async def list_events(
        self,
        *,
        starts_after: datetime,
        starts_before: datetime,
    ) -> tuple[CalendarEvent, ...]:
        _require_aware(starts_after)
        _require_aware(starts_before)
        params = {
            "timeMin": _rfc3339(starts_after),
            "timeMax": _rfc3339(starts_before),
            "singleEvents": "true",
            "orderBy": "startTime",
            "showDeleted": "true",
            "maxResults": str(MAX_RESULTS),
            "fields": LIST_FIELDS,
        }
        return await self._list("/calendars/primary/events", params)

    async def get_event(self, event_id: str) -> CalendarEvent:
        payload = await self._get(
            f"/calendars/primary/events/{quote(event_id, safe='')}",
            {"fields": EVENT_FIELDS},
        )
        return _map_event(payload)

    async def list_history(
        self,
        event: CalendarEvent,
        *,
        limit: int,
    ) -> tuple[CalendarEvent, ...]:
        if limit < 1 or event.recurring_event_id is None:
            return ()
        params = {
            "timeMax": _rfc3339(event.start_at),
            "showDeleted": "false",
            "maxResults": str(min(limit + 1, MAX_RESULTS)),
            "fields": LIST_FIELDS,
        }
        instances = await self._list(
            f"/calendars/primary/events/{quote(event.recurring_event_id, safe='')}/instances",
            params,
        )
        prior = [item for item in instances if item.start_at < event.start_at]
        return tuple(sorted(prior, key=lambda item: item.start_at, reverse=True)[:limit])

    async def _list(
        self,
        path: str,
        params: dict[str, str],
    ) -> tuple[CalendarEvent, ...]:
        mapped: list[CalendarEvent] = []
        page_token: str | None = None
        for _ in range(MAX_PAGES):
            request_params = dict(params)
            if page_token is not None:
                request_params["pageToken"] = page_token
            payload = await self._get(path, request_params)
            items = payload.get("items", ())
            if not isinstance(items, list):
                raise CalendarPayloadError("Calendar list omitted a valid items collection")
            for item in items:
                if not isinstance(item, dict):
                    continue
                mapped.append(_map_event(item))
            raw_page_token = payload.get("nextPageToken")
            page_token = raw_page_token if isinstance(raw_page_token, str) else None
            if page_token is None:
                break
        return tuple(mapped)

    async def _get(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        token = await self._access_token()
        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=10,
            ) as client:
                response = await client.get(
                    f"{CALENDAR_API_ROOT}{path}",
                    params=params,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/json",
                    },
                )
        except httpx.HTTPError as error:
            raise CalendarProviderError("Google Calendar was unavailable") from error
        if response.status_code in {401, 403}:
            raise CalendarAuthorizationError("Google Calendar authorization is unavailable")
        if response.is_error:
            raise CalendarProviderError(
                f"Google Calendar failed with status {response.status_code}"
            )
        try:
            payload = response.json()
        except ValueError as error:
            raise CalendarPayloadError("Google Calendar returned invalid JSON") from error
        if not isinstance(payload, dict):
            raise CalendarPayloadError("Google Calendar returned an invalid payload")
        return payload


def _map_event(payload: dict[str, Any]) -> CalendarEvent:
    event_id = _string(payload, "id", required=True)
    start_raw = _mapping(payload.get("start"))
    original_raw = _mapping(payload.get("originalStartTime"))
    original_start = _parse_event_time(original_raw) if original_raw else None
    start_at = _parse_event_time(start_raw) if start_raw else original_start
    if start_at is None:
        raise CalendarPayloadError("Calendar event omitted its start")
    end_raw = _mapping(payload.get("end"))
    end_at = _parse_event_time(end_raw) if end_raw else start_at
    attendees = tuple(
        _map_attendee(item)
        for item in _list_of_mappings(payload.get("attendees"))
        if isinstance(item.get("email"), str)
    )
    organizer = _mapping(payload.get("organizer"))
    self_attendee = next((item for item in attendees if item.is_self), None)
    if self_attendee is not None:
        self_response = self_attendee.response_status
    elif organizer.get("self") is True:
        self_response = ResponseStatus.ACCEPTED
    else:
        self_response = ResponseStatus.NEEDS_ACTION
    event_type_value = payload.get("eventType", EventType.DEFAULT.value)
    status_value = payload.get("status", EventStatus.CONFIRMED.value)
    html_link = payload.get("htmlLink")
    source_url = (
        html_link
        if isinstance(html_link, str) and html_link.startswith("https://calendar.google.com/")
        else "https://calendar.google.com/calendar/"
    )
    attachments = tuple(
        value
        for item in _list_of_mappings(payload.get("attachments"))
        if (value := _attachment_reference(item)) is not None
    )
    return CalendarEvent(
        event_id=event_id,
        calendar_id="primary",
        title=_string(payload, "summary"),
        description=_string(payload, "description"),
        start_at=start_at,
        end_at=end_at,
        organizer_email=(
            str(organizer["email"]) if isinstance(organizer.get("email"), str) else ""
        ),
        source_url=source_url,
        attendees=attendees,
        status=_enum_or_default(EventStatus, status_value, EventStatus.CONFIRMED),
        event_type=_enum_or_default(EventType, event_type_value, EventType.DEFAULT),
        self_response_status=self_response,
        is_all_day="date" in start_raw,
        visibility=_string(payload, "visibility") or "default",
        recurring_event_id=_optional_string(payload.get("recurringEventId")),
        original_start_at=original_start,
        etag=_optional_string(payload.get("etag")),
        attachments=attachments,
    )


def _map_attendee(payload: dict[str, Any]) -> Attendee:
    response = payload.get("responseStatus", ResponseStatus.NEEDS_ACTION.value)
    return Attendee(
        email=str(payload["email"]),
        display_name=_optional_string(payload.get("displayName")),
        response_status=_enum_or_default(
            ResponseStatus,
            response,
            ResponseStatus.NEEDS_ACTION,
        ),
        is_self=payload.get("self") is True,
    )


def _parse_event_time(payload: dict[str, Any]) -> datetime:
    date_time = payload.get("dateTime")
    if isinstance(date_time, str):
        parsed = datetime.fromisoformat(date_time.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise CalendarPayloadError("Calendar dateTime omitted a timezone")
        return parsed
    date_value = payload.get("date")
    if isinstance(date_value, str):
        return datetime.combine(date.fromisoformat(date_value), time.min, tzinfo=UTC)
    raise CalendarPayloadError("Calendar event time is invalid")


def _rfc3339(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _require_aware(value: datetime) -> None:
    if value.tzinfo is None:
        raise ValueError("Calendar query timestamps must be timezone-aware")


def _mapping(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list_of_mappings(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _string(payload: dict[str, Any], key: str, *, required: bool = False) -> str:
    value = payload.get(key)
    if isinstance(value, str):
        return value
    if required:
        raise CalendarPayloadError(f"Calendar event omitted {key}")
    return ""


def _optional_string(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _attachment_reference(payload: dict[str, Any]) -> str | None:
    for key in ("fileUrl", "fileId"):
        value = payload.get(key)
        if isinstance(value, str):
            return value
    return None


def _enum_or_default[EnumValue: StrEnum](
    enum_type: type[EnumValue],
    value: object,
    default: EnumValue,
) -> EnumValue:
    if not isinstance(value, str):
        return default
    try:
        return enum_type(value)
    except (TypeError, ValueError):
        return default
