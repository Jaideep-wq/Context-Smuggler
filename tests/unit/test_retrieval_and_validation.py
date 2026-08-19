import asyncio

import pytest

from context_smuggler.agent.schemas import Claim, MeetingBriefOutput
from context_smuggler.agent.synthesis import FakeSynthesizer
from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.models import Confidence, EvidenceSource
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace
from context_smuggler.services.retrieval import RetrievalResult, Retriever
from context_smuggler.services.validation import (
    BriefingValidationError,
    validate_and_resolve_citations,
)


async def retrieval_fixture() -> tuple[SyntheticWorkspace, RetrievalResult, MeetingBriefOutput]:
    workspace = SyntheticWorkspace.load(build_providers(Settings()).manifest_path)
    result = await Retriever(workspace).retrieve(workspace.event)
    output = await FakeSynthesizer().synthesize(
        event=workspace.event,
        retrieval=result,
        job_id="test-job",
    )
    return workspace, result, output


def test_retrieval_deduplicates_old_revision_and_ranks_current_evidence() -> None:
    _, result, _ = asyncio.run(retrieval_fixture())
    ids = [item.evidence_id for item in result.evidence]

    assert "drive_launch_brief_v3" in ids
    assert "drive_launch_brief_v2" not in ids
    assert ids[0] == "cal_current_event"
    assert result.diagnostics.duplicate_count == 1


def test_partial_source_failure_is_visible_and_excluded() -> None:
    workspace = SyntheticWorkspace.load(build_providers(Settings()).manifest_path)
    workspace.set_source_failure(EvidenceSource.GMAIL, True)
    result = asyncio.run(Retriever(workspace).retrieve(workspace.event))

    assert result.missing_sources == (EvidenceSource.GMAIL,)
    assert all(item.source is not EvidenceSource.GMAIL for item in result.evidence)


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
        validate_and_resolve_citations(bad_id, result.evidence)
    with pytest.raises(BriefingValidationError, match="arbitrary URLs"):
        validate_and_resolve_citations(bad_url, result.evidence)
