"""Provider-shaped synthetic Calendar, Gmail, and Drive workspace."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from context_smuggler.domain.calendar_block import (
    END_MARKER,
    START_MARKER,
    MalformedManagedBlock,
    strip_managed_block,
)
from context_smuggler.domain.connectors import SourceProvider, SourceUnavailable
from context_smuggler.domain.models import (
    Attendee,
    CalendarEvent,
    EventStatus,
    EvidenceRecord,
    EvidenceSource,
    ResponseStatus,
)


def parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Synthetic timestamps must include a timezone")
    return parsed


class SyntheticWorkspace:
    """Mutable synthetic provider state with no external network or credentials."""

    def __init__(
        self,
        *,
        scenario_id: str,
        now: datetime,
        event: CalendarEvent,
        calendar_evidence: tuple[EvidenceRecord, ...],
        gmail_evidence: tuple[EvidenceRecord, ...],
        drive_evidence: tuple[EvidenceRecord, ...],
        collaboration_provider: SourceProvider,
        collaboration_evidence: tuple[EvidenceRecord, ...],
    ) -> None:
        self.scenario_id = scenario_id
        self.now = now
        self.event = event
        self._calendar_evidence = list(calendar_evidence)
        self._gmail_evidence = list(gmail_evidence)
        self._drive_evidence = list(drive_evidence)
        self.collaboration_provider = collaboration_provider
        self._collaboration_evidence = list(collaboration_evidence)
        self._failed_sources: set[EvidenceSource] = set()

    @classmethod
    def load(cls, manifest_path: Path) -> SyntheticWorkspace:
        raw = cast(dict[str, Any], json.loads(manifest_path.read_text(encoding="utf-8")))
        event_raw = cast(dict[str, Any], raw["primary_event"])
        owner = str(event_raw["organizer"])
        attendees = tuple(
            Attendee(
                email=str(email),
                display_name=_display_name(str(email)),
                response_status=ResponseStatus.ACCEPTED,
                is_self=str(email) == owner,
            )
            for email in cast(list[str], event_raw["attendees"])
        )
        event = CalendarEvent(
            event_id=str(event_raw["event_id"]),
            calendar_id=str(event_raw["calendar_id"]),
            title=str(event_raw["title"]),
            description=str(event_raw["description"]),
            start_at=parse_datetime(str(event_raw["start_at"])),
            end_at=parse_datetime(str(event_raw["end_at"])),
            organizer_email=owner,
            attendees=attendees,
            status=EventStatus.CONFIRMED,
            recurring_event_id=str(event_raw["recurring_event_id"]),
            source_url=str(event_raw["source_url"]),
            etag="synthetic-etag-1",
            attachments=("file_apollo_launch_brief_v3",),
        )
        current_event_evidence = EvidenceRecord(
            evidence_id="cal_current_event",
            source=EvidenceSource.CALENDAR,
            title=event.title,
            excerpt=(
                f"{event.description} Attendees: "
                + ", ".join(attendee.display_name or attendee.email for attendee in attendees)
            ),
            occurred_at=event.start_at,
            source_url=event.source_url,
            revision=event.etag,
            metadata={"kind": "current_event"},
        )
        calendar_evidence = (current_event_evidence,) + tuple(
            _evidence_from_item(item, EvidenceSource.CALENDAR)
            for item in cast(list[dict[str, Any]], raw["calendar_history"])
        )
        gmail_evidence = tuple(
            _evidence_from_item(item, EvidenceSource.GMAIL)
            for item in cast(list[dict[str, Any]], raw["gmail"])
        )
        drive_evidence = tuple(
            _evidence_from_item(item, EvidenceSource.DRIVE)
            for item in cast(list[dict[str, Any]], raw["drive"])
        )
        collaboration_raw = cast(dict[str, Any], raw["collaboration"])
        collaboration_provider = SourceProvider(str(collaboration_raw["provider"]))
        if not collaboration_provider.is_collaboration:
            raise ValueError("Synthetic collaboration provider must be Slack or Notion")
        collaboration_items = cast(list[dict[str, Any]], collaboration_raw["items"])
        if any(
            str(item.get("provider")) != collaboration_provider.value
            for item in collaboration_items
        ):
            raise ValueError("Synthetic collaboration items must match their provider")
        collaboration_evidence = tuple(
            _evidence_from_item(item, EvidenceSource.COLLABORATION) for item in collaboration_items
        )
        return cls(
            scenario_id=str(raw["scenario_id"]),
            now=parse_datetime(str(cast(dict[str, Any], raw["clock"])["now"])),
            event=event,
            calendar_evidence=calendar_evidence,
            gmail_evidence=gmail_evidence,
            drive_evidence=drive_evidence,
            collaboration_provider=collaboration_provider,
            collaboration_evidence=collaboration_evidence,
        )

    async def search_source(
        self,
        *,
        source: EvidenceSource,
        provider: SourceProvider,
        query: str,
        limit: int,
    ) -> tuple[EvidenceRecord, ...]:
        expected_provider = {
            EvidenceSource.CALENDAR: SourceProvider.CALENDAR,
            EvidenceSource.GMAIL: SourceProvider.GMAIL,
            EvidenceSource.DRIVE: SourceProvider.DRIVE,
            EvidenceSource.COLLABORATION: self.collaboration_provider,
        }[source]
        if provider is not expected_provider:
            raise ValueError(f"Connector provider {provider.value} does not own {source.value}")
        searches = {
            EvidenceSource.CALENDAR: self.search_calendar,
            EvidenceSource.GMAIL: self.search_gmail,
            EvidenceSource.DRIVE: self.search_drive,
            EvidenceSource.COLLABORATION: self.search_collaboration,
        }
        return await searches[source](query=query, limit=limit)

    async def list_events(
        self, *, starts_after: datetime, starts_before: datetime
    ) -> tuple[CalendarEvent, ...]:
        if starts_after <= self.event.start_at <= starts_before:
            return (self.event,)
        return ()

    async def search_calendar(self, *, query: str, limit: int) -> tuple[EvidenceRecord, ...]:
        del query
        current = self._calendar_evidence[0]
        try:
            description = strip_managed_block(self.event.description)
        except MalformedManagedBlock:
            marker_positions = tuple(
                position
                for marker in (START_MARKER, END_MARKER)
                if (position := self.event.description.find(marker)) >= 0
            )
            first_marker = min(marker_positions, default=len(self.event.description))
            description = self.event.description[:first_marker].rstrip()
        attendee_names = ", ".join(
            attendee.display_name or attendee.email for attendee in self.event.attendees
        )
        current = replace(
            current,
            title=self.event.title,
            excerpt=(
                f"Calendar event {self.event.title}. Status: {self.event.status.value}. "
                f"Your RSVP: {self.event.self_response_status.value}. "
                f"{description} Attendees: {attendee_names or 'none'}."
            ),
            occurred_at=self.event.start_at,
            revision=self.event.etag,
        )
        evidence = [current, *self._calendar_evidence[1:]]
        return self._source_result(EvidenceSource.CALENDAR, evidence, limit)

    async def search_gmail(self, *, query: str, limit: int) -> tuple[EvidenceRecord, ...]:
        del query
        return self._source_result(EvidenceSource.GMAIL, self._gmail_evidence, limit)

    async def search_drive(self, *, query: str, limit: int) -> tuple[EvidenceRecord, ...]:
        del query
        return self._source_result(EvidenceSource.DRIVE, self._drive_evidence, limit)

    async def search_collaboration(self, *, query: str, limit: int) -> tuple[EvidenceRecord, ...]:
        del query
        return self._source_result(
            EvidenceSource.COLLABORATION, self._collaboration_evidence, limit
        )

    def _source_result(
        self,
        source: EvidenceSource,
        evidence: list[EvidenceRecord],
        limit: int,
    ) -> tuple[EvidenceRecord, ...]:
        if source in self._failed_sources:
            provider = {
                EvidenceSource.CALENDAR: SourceProvider.CALENDAR,
                EvidenceSource.GMAIL: SourceProvider.GMAIL,
                EvidenceSource.DRIVE: SourceProvider.DRIVE,
                EvidenceSource.COLLABORATION: self.collaboration_provider,
            }[source]
            raise SourceUnavailable(source, provider)
        return tuple(evidence[:limit])

    def set_source_failure(self, source: EvidenceSource, failed: bool) -> None:
        if failed:
            self._failed_sources.add(source)
        else:
            self._failed_sources.discard(source)

    def simulate_drive_revision(self) -> EvidenceRecord:
        for index, evidence in enumerate(self._drive_evidence):
            if evidence.evidence_id != "drive_launch_brief_v3":
                continue
            next_revision = str(int(evidence.revision or "3") + 1)
            updated = replace(
                evidence,
                revision=next_revision,
                excerpt=(
                    "Current launch plan with phased rollout, approved support coverage, "
                    "and a confirmed launch-readiness checklist."
                ),
                occurred_at=self.now,
            )
            self._drive_evidence[index] = updated
            return updated
        raise LookupError("Synthetic current Drive brief was not found")

    def update_event_description(self, description: str) -> CalendarEvent:
        etag_number = int((self.event.etag or "synthetic-etag-1").rsplit("-", 1)[-1]) + 1
        self.event = replace(
            self.event,
            description=description,
            etag=f"synthetic-etag-{etag_number}",
        )
        self._calendar_evidence[0] = replace(
            self._calendar_evidence[0],
            excerpt=(
                f"{strip_managed_block(description)} Attendees: "
                + ", ".join(
                    attendee.display_name or attendee.email for attendee in self.event.attendees
                )
            ),
            revision=self.event.etag,
        )
        return self.event


def _display_name(email: str) -> str:
    local_part = email.split("@", 1)[0].replace("synthetic-owner", "Alex")
    return local_part.replace(".", " ").replace("-", " ").title()


def _evidence_from_item(item: dict[str, Any], source: EvidenceSource) -> EvidenceRecord:
    title = str(item.get("title") or item.get("subject") or item.get("name") or "Untitled")
    occurred_at = str(item.get("occurred_at") or item.get("modified_at"))
    metadata = {
        key: str(value)
        for key, value in item.items()
        if key
        in {
            "thread_id",
            "file_id",
            "superseded_by",
            "provider",
            "channel_id",
            "message_ts",
            "kind",
            "mime_type",
            "artifact_type",
        }
    }
    return EvidenceRecord(
        evidence_id=str(item["evidence_id"]),
        source=source,
        title=title,
        excerpt=str(item["summary"]),
        occurred_at=parse_datetime(occurred_at),
        source_url=str(item.get("source_url") or "https://calendar.google.com/calendar/"),
        revision=str(item["revision"]) if "revision" in item else None,
        metadata=metadata,
    )
