import asyncio
from dataclasses import replace
from datetime import timedelta

from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.calendar_block import START_MARKER
from context_smuggler.domain.models import EvidenceSource
from context_smuggler.domain.records import JobTrigger, PublicationStatus
from context_smuggler.domain.state import JobState
from context_smuggler.services.runtime import DemoRuntime


def runtime() -> DemoRuntime:
    settings = Settings.model_validate({"APP_ENV": "test", "MODEL_MODE": "fake"})
    return DemoRuntime(settings, build_providers(settings))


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
    assert {citation.source for citation in first.citations} == set(EvidenceSource)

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
