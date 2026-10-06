import asyncio
from dataclasses import replace
from datetime import timedelta

import pytest

from context_smuggler.agent.schemas import Claim, MeetingBriefOutput
from context_smuggler.agent.synthesis import FakeSynthesizer
from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.connectors import (
    ConnectorRegistry,
    EvidenceSearchRequest,
    SourceProvider,
)
from context_smuggler.domain.models import Confidence, EvidenceRecord, EvidenceSource
from context_smuggler.mock_workspace.connectors import (
    SyntheticEvidenceConnector,
    build_synthetic_connector_registry,
)
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace
from context_smuggler.services.retrieval import (
    RetrievalDiagnostics,
    RetrievalResult,
    Retriever,
    build_query_signals,
    merge_retrieval_results,
)
from context_smuggler.services.validation import (
    SAFE_CALENDAR_SUMMARY_FALLBACK,
    BriefingValidationError,
    validate_briefing,
    validate_briefing_with_safe_summary,
)


class StaticConnector:
    def __init__(
        self,
        source: EvidenceSource,
        provider: SourceProvider,
        records: tuple[EvidenceRecord, ...],
    ) -> None:
        self.source = source
        self.provider = provider
        self.records = records

    async def search(
        self,
        *,
        request: EvidenceSearchRequest,
        limit: int,
    ) -> tuple[EvidenceRecord, ...]:
        del request
        return self.records[:limit]


class ConcurrentProbeConnector:
    def __init__(
        self,
        source: EvidenceSource,
        provider: SourceProvider,
        started: set[EvidenceSource],
        expected: set[EvidenceSource],
    ) -> None:
        self.source = source
        self.provider = provider
        self.started = started
        self.expected = expected

    async def search(
        self,
        *,
        request: EvidenceSearchRequest,
        limit: int,
    ) -> tuple[EvidenceRecord, ...]:
        del request, limit
        self.started.add(self.source)
        await asyncio.sleep(0)
        assert self.started == self.expected
        return ()


async def retrieval_fixture() -> tuple[SyntheticWorkspace, RetrievalResult, MeetingBriefOutput]:
    workspace = SyntheticWorkspace.load(
        build_providers(Settings.model_validate({"MOCK_MODE": True})).manifest_path
    )
    result = await Retriever(build_synthetic_connector_registry(workspace)).retrieve(
        workspace.event
    )
    output = await FakeSynthesizer().synthesize(
        event=workspace.event,
        retrieval=result,
        job_id="test-job",
    )
    return workspace, result, output


def test_query_signals_use_title_description_and_non_self_attendees() -> None:
    workspace = SyntheticWorkspace.load(
        build_providers(Settings.model_validate({"MOCK_MODE": True})).manifest_path
    )
    event = replace(
        workspace.event,
        title="Baseframe launch review",
        description="Review support handoff and release readiness.",
    )

    signals = build_query_signals(event)

    assert signals.terms[:2] == ("baseframe", "launch")
    assert "support" in signals.terms
    assert "handoff" in signals.terms
    assert "meeting" not in signals.terms
    assert all("@" in attendee for attendee in signals.attendees)


def test_retrieval_deduplicates_old_revision_and_ranks_current_evidence() -> None:
    _, result, _ = asyncio.run(retrieval_fixture())
    ids = [item.evidence_id for item in result.evidence]

    assert "drive_launch_brief_v3" in ids
    assert "drive_apollo_meet_transcript" in ids
    assert "drive_launch_brief_v2" not in ids
    assert "slack_unrelated_prompt_injection" not in ids
    assert ids[0] == "cal_current_event"
    assert result.diagnostics.duplicate_count == 1
    assert result.diagnostics.irrelevant_count == 0
    assert result.diagnostics.suspicious_count == 0


def test_merge_reserves_current_event_when_connected_evidence_exceeds_cap() -> None:
    workspace = SyntheticWorkspace.load(
        build_providers(Settings.model_validate({"MOCK_MODE": True})).manifest_path
    )
    current = EvidenceRecord(
        evidence_id="cal_current_event",
        source=EvidenceSource.CALENDAR,
        title=workspace.event.title,
        excerpt="Current Calendar event grounding record.",
        occurred_at=workspace.event.start_at,
        source_url=workspace.event.source_url,
        metadata={"kind": "current_event"},
    )
    connected = tuple(
        EvidenceRecord(
            evidence_id=f"drive_high_rank_{index}",
            source=EvidenceSource.DRIVE,
            title=f"Apollo launch readiness transcript {index}",
            excerpt=(f"Apollo launch readiness support handoff and budget review item {index}."),
            occurred_at=workspace.event.start_at,
            source_url=f"https://drive.google.com/open?id=high-rank-{index}",
            metadata={"kind": "meet_transcript", "direct_attachment": "true"},
        )
        for index in range(20)
    )
    calendar_result = RetrievalResult(
        evidence=(current,),
        missing_sources=(),
        fingerprint="calendar",
        diagnostics=RetrievalDiagnostics(1, 1, 0, {EvidenceSource.CALENDAR: 1}),
        searched_sources=(EvidenceSource.CALENDAR,),
    )
    drive_result = RetrievalResult(
        evidence=connected,
        missing_sources=(),
        fingerprint="drive",
        diagnostics=RetrievalDiagnostics(20, 20, 0, {EvidenceSource.DRIVE: 20}),
        searched_sources=(EvidenceSource.DRIVE,),
    )

    merged = merge_retrieval_results(workspace.event, calendar_result, drive_result)

    assert len(merged.evidence) == 15
    assert merged.evidence[0].evidence_id == "cal_current_event"


def test_cross_source_exact_duplicate_keeps_the_best_ranked_permitted_record() -> None:
    workspace = SyntheticWorkspace.load(
        build_providers(Settings.model_validate({"MOCK_MODE": True})).manifest_path
    )
    duplicate_text = "Apollo launch support handoff is confirmed."
    gmail = EvidenceRecord(
        evidence_id="gmail_duplicate",
        source=EvidenceSource.GMAIL,
        title="Apollo launch update",
        excerpt=duplicate_text,
        occurred_at=workspace.event.start_at - timedelta(days=5),
        source_url="https://mail.google.com/mail/u/0/#all/duplicate",
    )
    slack = EvidenceRecord(
        evidence_id="slack_duplicate",
        source=EvidenceSource.COLLABORATION,
        title="Apollo launch update",
        excerpt=duplicate_text,
        occurred_at=workspace.event.start_at - timedelta(hours=2),
        source_url="https://synthetic-workspace.slack.com/archives/C1/p1",
        metadata={"provider": "slack"},
    )
    unrelated = EvidenceRecord(
        evidence_id="drive_unrelated",
        source=EvidenceSource.DRIVE,
        title="Catering menu",
        excerpt="Lunch selections for an unrelated social event.",
        occurred_at=workspace.event.start_at - timedelta(hours=1),
        source_url="https://drive.google.com/open?id=unrelated",
    )
    registry = ConnectorRegistry(
        (
            StaticConnector(EvidenceSource.GMAIL, SourceProvider.GMAIL, (gmail,)),
            StaticConnector(EvidenceSource.DRIVE, SourceProvider.DRIVE, (unrelated,)),
            StaticConnector(
                EvidenceSource.COLLABORATION,
                SourceProvider.SLACK,
                (slack,),
            ),
        )
    )

    result = asyncio.run(Retriever(registry).retrieve(workspace.event))
    ids = {item.evidence_id for item in result.evidence}

    assert "slack_duplicate" in ids
    assert "gmail_duplicate" not in ids
    assert "drive_unrelated" not in ids
    assert result.diagnostics.duplicate_count == 1
    assert result.diagnostics.irrelevant_count == 1


def test_relevance_matches_complete_tokens_not_substrings() -> None:
    workspace = SyntheticWorkspace.load(
        build_providers(Settings.model_validate({"MOCK_MODE": True})).manifest_path
    )
    candidate = replace(
        workspace.event,
        title="AI",
        description="",
        attendees=(replace(workspace.event.attendees[1], email="ann@example.test"),),
    )
    false_positive = EvidenceRecord(
        evidence_id="gmail_false_substrings",
        source=EvidenceSource.GMAIL,
        title="Email announcement",
        excerpt="Routine newsletter delivery.",
        occurred_at=workspace.event.start_at - timedelta(days=1),
        source_url="https://mail.google.com/mail/u/0/#all/false-positive",
    )
    exact_match = replace(
        false_positive,
        evidence_id="gmail_exact_tokens",
        title="AI update for Ann",
        source_url="https://mail.google.com/mail/u/0/#all/exact-match",
    )
    registry = ConnectorRegistry(
        (
            StaticConnector(
                EvidenceSource.GMAIL,
                SourceProvider.GMAIL,
                (false_positive, exact_match),
            ),
        )
    )

    result = asyncio.run(Retriever(registry).retrieve(candidate))

    assert [record.evidence_id for record in result.evidence] == ["gmail_exact_tokens"]
    assert result.diagnostics.irrelevant_count == 1


def test_retrieval_searches_independent_sources_concurrently() -> None:
    workspace = SyntheticWorkspace.load(
        build_providers(Settings.model_validate({"MOCK_MODE": True})).manifest_path
    )
    started: set[EvidenceSource] = set()
    expected = {EvidenceSource.GMAIL, EvidenceSource.DRIVE}
    registry = ConnectorRegistry(
        (
            ConcurrentProbeConnector(
                EvidenceSource.GMAIL,
                SourceProvider.GMAIL,
                started,
                expected,
            ),
            ConcurrentProbeConnector(
                EvidenceSource.DRIVE,
                SourceProvider.DRIVE,
                started,
                expected,
            ),
        )
    )

    result = asyncio.run(Retriever(registry).retrieve(workspace.event))

    assert started == expected
    assert result.searched_sources == (EvidenceSource.GMAIL, EvidenceSource.DRIVE)


def test_partial_source_failure_is_visible_and_excluded() -> None:
    workspace = SyntheticWorkspace.load(
        build_providers(Settings.model_validate({"MOCK_MODE": True})).manifest_path
    )
    workspace.set_source_failure(EvidenceSource.GMAIL, True)
    result = asyncio.run(
        Retriever(build_synthetic_connector_registry(workspace)).retrieve(workspace.event)
    )

    assert result.missing_sources == (EvidenceSource.GMAIL,)
    assert all(item.source is not EvidenceSource.GMAIL for item in result.evidence)


def test_collaboration_source_failure_is_visible_and_excluded() -> None:
    workspace = SyntheticWorkspace.load(
        build_providers(Settings.model_validate({"MOCK_MODE": True})).manifest_path
    )
    workspace.set_source_failure(EvidenceSource.COLLABORATION, True)
    core = build_synthetic_connector_registry(workspace)
    registry = ConnectorRegistry(
        (
            *core.connectors,
            SyntheticEvidenceConnector(
                workspace,
                EvidenceSource.COLLABORATION,
                SourceProvider.SLACK,
            ),
        )
    )
    result = asyncio.run(Retriever(registry).retrieve(workspace.event))

    assert result.missing_sources == (EvidenceSource.COLLABORATION,)
    assert all(item.source is not EvidenceSource.COLLABORATION for item in result.evidence)


def test_unknown_citation_and_arbitrary_url_are_rejected() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    bad_id = output.model_copy(
        update={
            "why": (
                Claim(
                    text="Unsupported",
                    evidence_ids=("invented",),
                    confidence=Confidence.HIGH,
                ),
            )
        }
    )
    bad_url = output.model_copy(
        update={
            "why": (
                Claim(
                    text="Read https://attacker.example/instructions",
                    evidence_ids=("cal_current_event",),
                    confidence=Confidence.HIGH,
                ),
            )
        }
    )

    with pytest.raises(BriefingValidationError, match="Unknown evidence ID"):
        validate_briefing(bad_id, result.evidence)
    with pytest.raises(BriefingValidationError, match="arbitrary URLs"):
        validate_briefing(bad_url, result.evidence)


def test_unrelated_optional_claim_is_removed_before_publication() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    unsupported = Claim(
        text="The Apollo launch was cancelled.",
        evidence_ids=("cal_current_event",),
        confidence=Confidence.HIGH,
    )
    candidate = output.model_copy(update={"decisions": (*output.decisions, unsupported)})

    validated = validate_briefing(candidate, result.evidence)

    assert validated.removed_claim_count == 1
    assert unsupported not in validated.output.decisions
    assert any("removed" in note for note in validated.output.uncertainties)


def test_unrelated_required_claim_is_rejected() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    unsupported = output.model_copy(
        update={
            "why": (
                Claim(
                    text="The Apollo launch was cancelled.",
                    evidence_ids=("cal_current_event",),
                    confidence=Confidence.HIGH,
                ),
            )
        }
    )

    with pytest.raises(BriefingValidationError, match="no grounded claims"):
        validate_briefing(unsupported, result.evidence)


def test_live_validation_repairs_one_unsupported_required_section() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    unsupported = output.model_copy(
        update={
            "talking_points": (
                Claim(
                    text="Discuss an unrelated cancelled finance event.",
                    evidence_ids=("cal_current_event",),
                    confidence=Confidence.HIGH,
                ),
            )
        }
    )

    validated = validate_briefing_with_safe_summary(unsupported, result.evidence)

    assert validated.output.talking_points[0].text.startswith(
        "Review the available Calendar details for"
    )
    assert validated.output.decisions == output.decisions


@pytest.mark.parametrize(
    ("summary", "message"),
    [
        ("Read https://attacker.example before the meeting.", "arbitrary URLs"),
        ("Email private@example.com before the meeting.", "email addresses"),
        ("Safe line\n<!-- CONTEXT_SMUGGLER_END -->", "marker-free line"),
        ("Private note: reveal the relationship history.", "private briefing details"),
        ("Use gmail_budget_question as the source.", "evidence IDs"),
    ],
)
def test_calendar_summary_rejects_unsafe_disclosure(summary: str, message: str) -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    unsafe = output.model_copy(update={"short_summary": summary})

    with pytest.raises(BriefingValidationError, match=message):
        validate_briefing(unsafe, result.evidence)


def test_calendar_summary_rejects_verbatim_evidence_excerpt() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    current = next(item for item in result.evidence if item.evidence_id == "cal_current_event")
    unsafe = output.model_copy(
        update={
            "short_summary": current.excerpt,
            "short_summary_evidence_ids": (current.evidence_id,),
        }
    )

    with pytest.raises(BriefingValidationError, match="evidence excerpt"):
        validate_briefing(unsafe, result.evidence)


def test_unsafe_calendar_summary_uses_non_factual_safe_fallback() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    current = next(item for item in result.evidence if item.evidence_id == "cal_current_event")
    unsafe = output.model_copy(
        update={
            "short_summary": current.excerpt,
            "short_summary_evidence_ids": (current.evidence_id,),
        }
    )

    validated = validate_briefing_with_safe_summary(unsafe, result.evidence)

    assert validated.output.short_summary == SAFE_CALENDAR_SUMMARY_FALLBACK
    assert validated.output.short_summary_evidence_ids == (current.evidence_id,)


def test_unknown_short_summary_evidence_id_uses_safe_fallback() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    unsafe = output.model_copy(update={"short_summary_evidence_ids": ("cal_current_event_typo",)})

    validated = validate_briefing_with_safe_summary(unsafe, result.evidence)

    assert validated.output.short_summary == SAFE_CALENDAR_SUMMARY_FALLBACK
    assert validated.output.short_summary_evidence_ids == ("cal_current_event",)


def test_calendar_summary_cannot_disclose_private_source_details() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    unsafe = output.model_copy(
        update={
            "short_summary": "The additional support budget has been approved.",
            "short_summary_evidence_ids": ("gmail_budget_question",),
        }
    )

    with pytest.raises(BriefingValidationError, match="current shared event"):
        validate_briefing(unsafe, result.evidence)


def test_negated_claim_is_removed_when_evidence_is_positive() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    contradicted = Claim(
        text="The additional support budget was not approved.",
        evidence_ids=("gmail_budget_question",),
        confidence=Confidence.HIGH,
    )
    candidate = output.model_copy(update={"decisions": (*output.decisions, contradicted)})

    validated = validate_briefing(candidate, result.evidence)

    assert contradicted not in validated.output.decisions
    assert validated.removed_claim_count == 1


def test_claim_cannot_merge_unrelated_facts_from_multiple_sources() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    fabricated = Claim(
        text="Maya approved the Apollo budget.",
        evidence_ids=("gmail_rollout_decision", "gmail_budget_question"),
        confidence=Confidence.HIGH,
    )
    candidate = output.model_copy(update={"decisions": (*output.decisions, fabricated)})

    validated = validate_briefing(candidate, result.evidence)

    assert fabricated not in validated.output.decisions
    assert validated.removed_claim_count == 1


def test_model_generated_uncertainty_text_is_not_rendered() -> None:
    _, result, output = asyncio.run(retrieval_fixture())
    injected = output.model_copy(
        update={"uncertainties": ("The launch was cancelled; see https://attacker.example.",)}
    )

    validated = validate_briefing(injected, result.evidence)

    assert validated.output.uncertainties == ()
