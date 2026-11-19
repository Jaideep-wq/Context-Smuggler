import asyncio
from dataclasses import replace

import pytest

from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.models import (
    CalendarEvent,
    EventStatus,
    EvidenceRecord,
    EvidenceSource,
    ResponseStatus,
)
from context_smuggler.domain.records import ContextOutcome
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace
from context_smuggler.services.live_briefing import (
    CalendarOnlySynthesizer,
    CalendarRetrieval,
    build_calendar_retrieval,
    build_connected_retrieval,
)
from context_smuggler.services.retrieval import RetrievalDiagnostics, RetrievalResult
from context_smuggler.services.validation import ValidatedBriefing, validate_briefing


def event() -> CalendarEvent:
    providers = build_providers(Settings.model_validate({"MOCK_MODE": True}))
    return SyntheticWorkspace.load(providers.manifest_path).event


def synthesize_and_validate(
    candidate: CalendarEvent,
) -> tuple[CalendarRetrieval, ValidatedBriefing]:
    retrieval = build_calendar_retrieval(candidate, ())
    output = asyncio.run(
        CalendarOnlySynthesizer().synthesize(
            event=candidate,
            retrieval=retrieval.result,
            job_id="job-live-test",
        )
    )
    return retrieval, validate_briefing(
        output,
        retrieval.result.evidence,
        missing_sources=retrieval.result.missing_sources,
        deterministic_uncertainties=retrieval.deterministic_uncertainties,
    )


def test_attendee_less_event_generates_a_grounded_calendar_briefing() -> None:
    candidate = replace(
        event(),
        title="Submit hackathon entry",
        description="Finish the Devpost checklist before the deadline.",
        attendees=(),
    )

    retrieval, validated = synthesize_and_validate(candidate)

    assert retrieval.outcome is ContextOutcome.FOUND
    assert validated.output.attendees == ()
    assert validated.output.why
    assert validated.output.talking_points
    assert validated.citations
    assert {citation.source for citation in validated.citations} == {EvidenceSource.CALENDAR}
    assert validated.output.uncertainties[:2] == (
        "Gmail was unavailable or not connected, so related context may be incomplete.",
        "Drive was unavailable or not connected, so related context may be incomplete.",
    )


@pytest.mark.parametrize(
    ("candidate", "status_phrase", "reason_phrase"),
    [
        (
            replace(event(), status=EventStatus.CANCELLED, description=""),
            "cancelled",
            "cancellation reason",
        ),
        (
            replace(
                event(),
                self_response_status=ResponseStatus.DECLINED,
                description="",
            ),
            "declined",
            "decline reason",
        ),
    ],
)
def test_cancelled_and_declined_events_get_status_briefings_without_invented_reasons(
    candidate: CalendarEvent, status_phrase: str, reason_phrase: str
) -> None:
    retrieval, validated = synthesize_and_validate(candidate)

    assert retrieval.outcome is ContextOutcome.FOUND
    assert status_phrase in validated.output.why[0].text.casefold()
    assert any(reason_phrase in item.casefold() for item in validated.output.uncertainties)
    assert not any("because" in claim.text.casefold() for claim in validated.output.why)


def test_unavailable_sources_never_produce_no_context() -> None:
    candidate = replace(event(), title="Meeting", description="", attendees=(), attachments=())

    retrieval = build_calendar_retrieval(candidate, ())

    assert retrieval.outcome is ContextOutcome.PARTIAL
    assert EvidenceSource.GMAIL in retrieval.result.missing_sources
    assert EvidenceSource.DRIVE in retrieval.result.missing_sources
    assert not any("no useful context" in item for item in retrieval.deterministic_uncertainties)


def test_no_context_requires_a_successful_search_of_every_enabled_source() -> None:
    candidate = replace(event(), title="Meeting", description="", attendees=(), attachments=())

    retrieval = build_calendar_retrieval(
        candidate,
        (),
        searched_sources=tuple(EvidenceSource),
        unavailable_sources=(),
    )

    assert retrieval.outcome is ContextOutcome.NO_CONTEXT
    assert retrieval.result.missing_sources == ()
    assert retrieval.deterministic_uncertainties == (
        "All enabled sources were searched successfully, but no useful context was found.",
    )


def test_evidence_backed_status_reason_does_not_claim_the_reason_is_missing() -> None:
    candidate = replace(
        event(),
        status=EventStatus.CANCELLED,
        description="Cancelled due to the release moving to next week.",
    )

    retrieval = build_calendar_retrieval(candidate, ())

    assert not any(
        "cancellation reason" in item.casefold() for item in retrieval.deterministic_uncertainties
    )


def test_connected_status_reason_does_not_claim_the_reason_is_missing() -> None:
    candidate = replace(event(), status=EventStatus.CANCELLED, description="")
    gmail_reason = EvidenceRecord(
        evidence_id="gmail_cancellation_reason",
        source=EvidenceSource.GMAIL,
        title="Apollo launch change",
        excerpt="The meeting was cancelled because the release moved to next week.",
        occurred_at=candidate.start_at,
        source_url="https://mail.google.com/mail/u/0/#all/reason",
    )
    external = RetrievalResult(
        evidence=(gmail_reason,),
        missing_sources=(),
        fingerprint="external-reason",
        diagnostics=RetrievalDiagnostics(
            candidate_count=1,
            retained_count=1,
            duplicate_count=0,
            counts_by_source={EvidenceSource.GMAIL: 1},
        ),
        searched_sources=(EvidenceSource.GMAIL, EvidenceSource.DRIVE),
    )

    retrieval = build_connected_retrieval(candidate, (), external)

    assert not any(
        "cancellation reason" in item.casefold() for item in retrieval.deterministic_uncertainties
    )


def test_unrelated_causal_phrase_does_not_hide_unknown_status_reason() -> None:
    candidate = replace(event(), status=EventStatus.CANCELLED, description="")
    unrelated_reason = EvidenceRecord(
        evidence_id="gmail_unrelated_reason",
        source=EvidenceSource.GMAIL,
        title="Apollo launch budget",
        excerpt="The budget remains open because procurement needs another review.",
        occurred_at=candidate.start_at,
        source_url="https://mail.google.com/mail/u/0/#all/unrelated-reason",
    )
    external = RetrievalResult(
        evidence=(unrelated_reason,),
        missing_sources=(),
        fingerprint="unrelated-reason",
        diagnostics=RetrievalDiagnostics(
            candidate_count=1,
            retained_count=1,
            duplicate_count=0,
            counts_by_source={EvidenceSource.GMAIL: 1},
        ),
        searched_sources=(EvidenceSource.GMAIL, EvidenceSource.DRIVE),
    )

    retrieval = build_connected_retrieval(candidate, (), external)

    assert any(
        "cancellation reason" in item.casefold() for item in retrieval.deterministic_uncertainties
    )


def test_successfully_searched_empty_sources_are_reported_as_covered() -> None:
    candidate = replace(event(), title="Meeting", description="", attendees=(), attachments=())
    external = RetrievalResult(
        evidence=(),
        missing_sources=(),
        fingerprint="empty-successful-search",
        diagnostics=RetrievalDiagnostics(
            candidate_count=0,
            retained_count=0,
            duplicate_count=0,
            counts_by_source={},
        ),
        searched_sources=(EvidenceSource.GMAIL, EvidenceSource.DRIVE),
    )
    retrieval = build_connected_retrieval(candidate, (), external)
    output = asyncio.run(
        CalendarOnlySynthesizer().synthesize(
            event=candidate,
            retrieval=retrieval.result,
            job_id="empty-source-coverage",
        )
    )

    validated = validate_briefing(
        output,
        retrieval.result.evidence,
        missing_sources=retrieval.result.missing_sources,
        searched_sources=retrieval.result.searched_sources,
    )

    assert validated.output.source_coverage == (
        EvidenceSource.CALENDAR,
        EvidenceSource.GMAIL,
        EvidenceSource.DRIVE,
    )
