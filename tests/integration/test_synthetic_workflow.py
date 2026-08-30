import asyncio
from dataclasses import replace
from datetime import timedelta

import pytest

from context_smuggler.agent.schemas import MeetingBriefOutput
from context_smuggler.agent.synthesis import FakeSynthesizer
from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.calendar_block import END_MARKER, START_MARKER
from context_smuggler.domain.models import (
    CalendarEvent,
    EventStatus,
    EvidenceSource,
    ResponseStatus,
)
from context_smuggler.domain.records import JobTrigger, PublicationStatus
from context_smuggler.domain.state import JobState
from context_smuggler.services.retrieval import RetrievalResult
from context_smuggler.services.runtime import DemoRuntime


def runtime() -> DemoRuntime:
    settings = Settings.model_validate({"APP_ENV": "test", "MODEL_MODE": "fake"})
    return DemoRuntime(settings, build_providers(settings))


class EventMutatingSynthesizer:
    def __init__(self, demo: DemoRuntime, *, cancel: bool = False) -> None:
        self.demo = demo
        self.cancel = cancel
        self.delegate = FakeSynthesizer()

    async def synthesize(
        self,
        *,
        event: CalendarEvent,
        retrieval: RetrievalResult,
        job_id: str,
    ) -> MeetingBriefOutput:
        output = await self.delegate.synthesize(
            event=event,
            retrieval=retrieval,
            job_id=job_id,
        )
        if self.cancel:
            self.demo.workspace.event = replace(
                self.demo.workspace.event,
                status=EventStatus.CANCELLED,
                etag="external-cancellation",
            )
        else:
            self.demo.workspace.event = replace(
                self.demo.workspace.event,
                description=f"{event.description}\nUser edit during synthesis.",
                etag="external-description-edit",
            )
        return output


def test_autonomous_cycle_runs_at_t_minus_45_and_is_idempotent() -> None:
    demo = runtime()
    original_description = demo.workspace.event.description

    first = asyncio.run(demo.run_autonomous_cycle())
    assert first is not None
    expected_time = demo.workspace.event.start_at - timedelta(minutes=45)
    assert first.generated_at == expected_time
    assert first.version == 1
    assert first.publication_status is PublicationStatus.PUBLISHED
    assert first.calendar_description.startswith(original_description)
    assert first.calendar_description.count(START_MARKER) == 1
    assert "mail.google.com" not in first.calendar_description
    assert "drive.google.com" not in first.calendar_description
    assert {citation.source for citation in first.citations} == {
        EvidenceSource.CALENDAR,
        EvidenceSource.GMAIL,
        EvidenceSource.DRIVE,
    }
    assert any(
        citation.evidence_id == "drive_apollo_meet_transcript" for citation in first.citations
    )
    assert any("Leo committed" in claim.text for claim in first.output.commitments)

    replay = asyncio.run(demo.run_autonomous_cycle())
    assert replay is first
    assert len(demo.repository.briefings_by_id) == 1
    assert demo.workspace.event.description.count(START_MARKER) == 1


def test_refresh_no_change_then_source_change_creates_one_new_version() -> None:
    demo = runtime()
    first = asyncio.run(demo.run_autonomous_cycle())
    unchanged = asyncio.run(demo.manual_refresh())
    changed = asyncio.run(demo.simulate_source_change())

    assert first is not None
    assert unchanged is first
    assert changed is not None
    assert changed.version == 2
    assert changed.briefing_id != first.briefing_id
    assert len(demo.repository.briefings_by_id) == 2
    assert demo.workspace.event.description.count(START_MARKER) == 1


def test_source_outage_safely_degrades_to_partial_briefing() -> None:
    demo = runtime()
    assert asyncio.run(demo.run_autonomous_cycle()) is not None
    partial = asyncio.run(demo.simulate_gmail_outage())

    assert partial is not None
    assert partial.missing_sources == (EvidenceSource.GMAIL,)
    assert all(citation.source is not EvidenceSource.GMAIL for citation in partial.citations)
    latest_job = tuple(demo.repository.jobs_by_id.values())[-1]
    assert latest_job.state is JobState.PARTIALLY_COMPLETE
    assert any("Gmail was unavailable" in note for note in partial.output.uncertainties)


def test_user_edited_calendar_block_is_never_overwritten() -> None:
    demo = runtime()
    first = asyncio.run(demo.run_autonomous_cycle())
    assert first is not None
    edited_description = demo.workspace.event.description.replace("Prep ready:", "USER EDIT:")
    demo.workspace.event = replace(demo.workspace.event, description=edited_description)

    partial = asyncio.run(demo.simulate_source_change())

    assert partial is not None
    assert partial.publication_status is PublicationStatus.FAILED
    assert partial.calendar_description == edited_description
    assert demo.workspace.event.description == edited_description
    assert partial.is_partially_complete


def test_failed_publication_never_becomes_the_trusted_calendar_baseline() -> None:
    demo = runtime()
    assert asyncio.run(demo.run_autonomous_cycle()) is not None
    edited_description = demo.workspace.event.description.replace("Prep ready:", "USER EDIT:")
    demo.workspace.event = replace(demo.workspace.event, description=edited_description)

    first_failure = asyncio.run(demo.simulate_source_change())
    second_failure = asyncio.run(demo.simulate_source_change())

    assert first_failure is not None
    assert second_failure is not None
    assert first_failure.publication_status is PublicationStatus.FAILED
    assert second_failure.publication_status is PublicationStatus.FAILED
    assert demo.workspace.event.description == edited_description


@pytest.mark.parametrize("damage", ["missing_end", "reversed"])
def test_malformed_calendar_block_only_prevents_publication(damage: str) -> None:
    demo = runtime()
    assert asyncio.run(demo.run_autonomous_cycle()) is not None
    description = demo.workspace.event.description
    if damage == "missing_end":
        malformed = description.replace(END_MARKER, "")
    else:
        malformed = (
            description.replace(START_MARKER, "__END_MARKER__")
            .replace(END_MARKER, START_MARKER)
            .replace("__END_MARKER__", END_MARKER)
        )
    demo.workspace.event = replace(
        demo.workspace.event,
        description=malformed,
        etag=f"malformed-{damage}",
    )

    partial = asyncio.run(demo.simulate_source_change())

    assert partial is not None
    assert partial.version == 2
    assert partial.publication_status is PublicationStatus.FAILED
    assert partial.calendar_description == malformed
    assert demo.workspace.event.description == malformed
    latest_job = tuple(demo.repository.jobs_by_id.values())[-1]
    assert latest_job.state is JobState.PARTIALLY_COMPLETE


def test_manual_refresh_retries_failed_publication_with_unchanged_evidence() -> None:
    demo = runtime()
    published = asyncio.run(demo.run_autonomous_cycle())
    assert published is not None
    edited_description = demo.workspace.event.description.replace("Prep ready:", "USER EDIT:")
    demo.workspace.event = replace(demo.workspace.event, description=edited_description)
    failed = asyncio.run(demo.simulate_source_change())
    assert failed is not None
    assert failed.publication_status is PublicationStatus.FAILED
    demo.workspace.event = replace(
        demo.workspace.event,
        description=published.calendar_description,
    )

    recovered = asyncio.run(demo.manual_refresh())

    assert recovered is not None
    assert recovered.version == 3
    assert recovered.source_fingerprint == failed.source_fingerprint
    assert recovered.publication_status is PublicationStatus.PUBLISHED
    assert demo.workspace.event.description.count(START_MARKER) == 1


def test_recurring_event_move_reschedules_its_pending_job() -> None:
    demo = runtime()
    original_start = demo.workspace.event.start_at
    demo.workspace.event = replace(
        demo.workspace.event,
        original_start_at=original_start,
    )
    first = asyncio.run(demo.workflow.reconcile())[-1]
    moved_start = original_start + timedelta(hours=2)
    demo.workspace.event = replace(
        demo.workspace.event,
        start_at=moved_start,
        end_at=demo.workspace.event.end_at + timedelta(hours=2),
        etag="rescheduled-etag",
    )

    reconciled = asyncio.run(demo.workflow.reconcile())[-1]

    assert reconciled is first
    assert reconciled.due_at == moved_start - timedelta(minutes=45)
    assert demo.queue.next_due_at() == reconciled.due_at
    assert len(demo.queue) == 1
    assert demo.repository.audit_entries[-1].action == "event_rescheduled"


def test_previously_skipped_event_is_scheduled_after_override_is_removed() -> None:
    demo = runtime()
    original_description = demo.workspace.event.description
    demo.workspace.event = replace(
        demo.workspace.event,
        description=f"{original_description} #nobrief",
    )

    skipped = asyncio.run(demo.workflow.reconcile())[-1]
    assert skipped.state is JobState.SKIPPED
    assert len(demo.queue) == 0

    demo.workspace.event = replace(demo.workspace.event, description=original_description)
    scheduled = asyncio.run(demo.workflow.reconcile())[-1]

    assert scheduled.state is JobState.SCHEDULED
    assert scheduled.job_id != skipped.job_id
    assert len(demo.queue) == 1


def test_refresh_reprocesses_a_fingerprint_after_source_state_cycles() -> None:
    demo = runtime()
    initial = asyncio.run(demo.run_autonomous_cycle())
    first_outage = asyncio.run(demo.simulate_gmail_outage())
    demo.workspace.set_source_failure(EvidenceSource.GMAIL, False)
    recovered = asyncio.run(
        demo.workflow.refresh(event=demo.workspace.event, trigger=JobTrigger.SOURCE_CHANGE)
    )
    second_outage = asyncio.run(demo.simulate_gmail_outage())

    assert initial is not None
    assert first_outage is not None
    assert recovered is not None
    assert second_outage is not None
    assert [
        initial.version,
        first_outage.version,
        recovered.version,
        second_outage.version,
    ] == [1, 2, 3, 4]
    assert recovered.missing_sources == ()
    assert second_outage.missing_sources == (EvidenceSource.GMAIL,)
    assert second_outage.briefing_id != first_outage.briefing_id


def test_concurrent_event_edit_is_preserved_and_calendar_publish_is_refused() -> None:
    demo = runtime()
    demo.workflow.synthesizer = EventMutatingSynthesizer(demo)

    briefing = asyncio.run(demo.run_autonomous_cycle())

    assert briefing is not None
    assert briefing.publication_status is PublicationStatus.FAILED
    assert briefing.is_partially_complete
    assert "User edit during synthesis." in demo.workspace.event.description
    assert START_MARKER not in demo.workspace.event.description


@pytest.mark.parametrize(
    ("status", "response_status", "status_word"),
    [
        (EventStatus.CANCELLED, ResponseStatus.ACCEPTED, "cancelled"),
        (EventStatus.CONFIRMED, ResponseStatus.DECLINED, "declined"),
    ],
)
def test_initial_cancelled_or_declined_event_generates_private_only_briefing(
    status: EventStatus,
    response_status: ResponseStatus,
    status_word: str,
) -> None:
    demo = runtime()
    demo.workspace.event = replace(
        demo.workspace.event,
        status=status,
        self_response_status=response_status,
        etag=f"initial-{status_word}",
    )

    briefing = asyncio.run(demo.run_autonomous_cycle())

    assert briefing is not None
    assert briefing.publication_status is PublicationStatus.NOT_ATTEMPTED
    assert status_word in briefing.output.why[0].text.casefold()
    assert START_MARKER not in demo.workspace.event.description


def test_concurrent_cancellation_regenerates_private_briefing_without_publication() -> None:
    demo = runtime()
    demo.workflow.synthesizer = EventMutatingSynthesizer(demo, cancel=True)

    briefing = asyncio.run(demo.run_autonomous_cycle())

    assert briefing is not None
    assert briefing.publication_status is PublicationStatus.NOT_ATTEMPTED
    assert "cancelled" in briefing.output.why[0].text.casefold()
    assert demo.current_briefing() is briefing
    assert START_MARKER not in demo.workspace.event.description
    latest_job = tuple(demo.repository.jobs_by_id.values())[-1]
    assert latest_job.state is JobState.READY
    assert any(
        entry.action == "status_changed_during_synthesis" for entry in demo.repository.audit_entries
    )
