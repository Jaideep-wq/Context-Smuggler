import asyncio
import json
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse

from context_smuggler.agent.synthesis import FakeSynthesizer
from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.models import EvidenceSource
from context_smuggler.mock_workspace.connectors import build_synthetic_connector_registry
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace
from context_smuggler.services.retrieval import Retriever
from context_smuggler.services.validation import validate_briefing

CLAIM_FIELDS = (
    "why",
    "attendees",
    "history",
    "decisions",
    "open_questions",
    "commitments",
    "relevant_materials",
    "talking_points",
)


def manifest_path() -> Path:
    return (
        Path(__file__).resolve().parents[2]
        / "mock_workspace"
        / "scenarios"
        / "apollo_launch_review"
        / "manifest.json"
    )


def test_phase4_apollo_retrieval_and_citation_quality_gate() -> None:
    manifest = cast(
        dict[str, Any],
        json.loads(manifest_path().read_text(encoding="utf-8")),
    )
    workspace = SyntheticWorkspace.load(manifest_path())
    retrieval = asyncio.run(
        Retriever(build_synthetic_connector_registry(workspace)).retrieve(workspace.event)
    )
    output = asyncio.run(
        FakeSynthesizer().synthesize(
            event=workspace.event,
            retrieval=retrieval,
            job_id="phase4-quality-gate",
        )
    )
    validated = validate_briefing(output, retrieval.evidence)

    expected = cast(dict[str, Any], manifest["expected"])
    required_ids = set(cast(list[str], expected["required_evidence_ids"]))
    excluded_ids = set(cast(list[str], expected["excluded_evidence_ids"]))
    retrieved_ids = {item.evidence_id for item in retrieval.evidence}
    citation_ids = {item.evidence_id for item in validated.citations}
    claims = tuple(
        claim for field_name in CLAIM_FIELDS for claim in getattr(validated.output, field_name)
    )

    retrieval_recall = len(required_ids & retrieved_ids) / len(required_ids)
    citation_precision = len(citation_ids & retrieved_ids) / len(citation_ids)
    grounded_claim_rate = sum(bool(claim.evidence_ids) for claim in claims) / len(claims)

    assert retrieval_recall == 1.0
    assert citation_precision == 1.0
    assert grounded_claim_rate == 1.0
    assert excluded_ids.isdisjoint(retrieved_ids)
    assert required_ids <= citation_ids
    assert {item.source for item in retrieval.evidence} == {
        EvidenceSource.CALENDAR,
        EvidenceSource.GMAIL,
        EvidenceSource.DRIVE,
    }
    assert retrieval.missing_sources == ()
    assert retrieval.diagnostics.duplicate_count >= 1
    assert retrieval.diagnostics.irrelevant_count == 0
    assert retrieval.diagnostics.suspicious_count == 0
    assert all(len(item.excerpt) <= 1200 for item in retrieval.evidence)
    assert all(len(item.title) <= 300 for item in retrieval.evidence)
    assert all(urlparse(item.source_url).scheme == "https" for item in validated.citations)
    assert all(claim.confidence.value in {"high", "medium", "low"} for claim in claims)


def test_mock_provider_composition_stays_credential_free_for_the_quality_gate() -> None:
    settings = Settings.model_validate({"MOCK_MODE": True})

    providers = build_providers(settings)

    assert providers.manifest_path == manifest_path()
    assert settings.google_oauth_client_id is None
    assert settings.slack_client_id is None
