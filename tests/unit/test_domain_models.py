from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta

import pytest

from context_smuggler.domain.models import (
    Attendee,
    BriefingClaim,
    CalendarEvent,
    Confidence,
    EventStatus,
    EvidenceRecord,
    EvidenceSource,
    MeetingBrief,
    ResponseStatus,
)


def test_provider_neutral_meeting_contract_links_claims_to_evidence() -> None:
    start_at = datetime(2026, 8, 19, 9, tzinfo=UTC)
    attendee = Attendee(
        email="maya@example.test",
        display_name="Maya",
        response_status=ResponseStatus.ACCEPTED,
    )
    event = CalendarEvent(
        event_id="evt_apollo",
        calendar_id="synthetic-owner@example.test",
        title="Apollo Launch Review",
        start_at=start_at,
        end_at=start_at + timedelta(minutes=45),
        organizer_email="synthetic-owner@example.test",
        source_url="https://calendar.google.com/calendar/event?eid=synthetic-apollo",
        attendees=(attendee,),
        status=EventStatus.CONFIRMED,
    )
    evidence = EvidenceRecord(
        evidence_id="gmail_rollout_decision",
        source=EvidenceSource.GMAIL,
        title="Re: Apollo rollout approach",
        excerpt="Maya confirmed the phased rollout decision.",
        occurred_at=datetime(2026, 8, 13, 14, 20, tzinfo=UTC),
        source_url="https://mail.google.com/mail/u/0/#inbox/synthetic-thread-apollo",
    )
    claim = BriefingClaim(
        text="The team chose a phased rollout.",
        evidence_ids=(evidence.evidence_id,),
        confidence=Confidence.HIGH,
    )
    brief = MeetingBrief(
        event_id=event.event_id,
        purpose=(claim,),
        history=(),
        decisions=(claim,),
        open_questions=(),
        commitments=(),
        talking_points=(),
        source_coverage=(evidence.source,),
    )

    assert brief.decisions[0].evidence_ids == (evidence.evidence_id,)
    assert brief.source_coverage == (EvidenceSource.GMAIL,)


def test_domain_values_are_immutable() -> None:
    attendee = Attendee(email="maya@example.test")

    with pytest.raises(FrozenInstanceError):
        attendee.email = "changed@example.test"  # type: ignore[misc]
