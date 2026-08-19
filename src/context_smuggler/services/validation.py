"""Deterministic validation and trusted citation resolution."""

import re
from urllib.parse import urlparse

from context_smuggler.agent.schemas import Claim, MeetingBriefOutput
from context_smuggler.domain.models import EvidenceRecord
from context_smuggler.domain.records import Citation

ALLOWED_SOURCE_HOSTS = {"calendar.google.com", "drive.google.com", "mail.google.com"}
URL_IN_TEXT = re.compile(r"https?://", flags=re.IGNORECASE)


class BriefingValidationError(ValueError):
    """Raised when model output cannot be safely grounded."""


def validate_and_resolve_citations(
    output: MeetingBriefOutput,
    evidence: tuple[EvidenceRecord, ...],
) -> tuple[Citation, ...]:
    evidence_by_id = {item.evidence_id: item for item in evidence}
    referenced_ids: list[str] = []
    for claim in _all_claims(output):
        if URL_IN_TEXT.search(claim.text):
            raise BriefingValidationError("Model claim text must not contain arbitrary URLs")
        for evidence_id in claim.evidence_ids:
            if evidence_id not in evidence_by_id:
                raise BriefingValidationError(f"Unknown evidence ID: {evidence_id}")
            if evidence_id not in referenced_ids:
                referenced_ids.append(evidence_id)
    for evidence_id in output.short_summary_evidence_ids:
        if evidence_id not in evidence_by_id:
            raise BriefingValidationError(f"Unknown short-summary evidence ID: {evidence_id}")
        if evidence_id not in referenced_ids:
            referenced_ids.append(evidence_id)
    if set(output.source_coverage) - {item.source for item in evidence}:
        raise BriefingValidationError("Source coverage claims a source absent from evidence")

    citations: list[Citation] = []
    for evidence_id in referenced_ids:
        item = evidence_by_id[evidence_id]
        parsed = urlparse(item.source_url)
        if parsed.scheme != "https" or parsed.hostname not in ALLOWED_SOURCE_HOSTS:
            raise BriefingValidationError(f"Untrusted source URL for {evidence_id}")
        citations.append(
            Citation(
                evidence_id=item.evidence_id,
                source=item.source,
                title=item.title,
                source_url=item.source_url,
                occurred_at=item.occurred_at,
            )
        )
    return tuple(citations)


def _all_claims(output: MeetingBriefOutput) -> tuple[Claim, ...]:
    return (
        output.why
        + output.attendees
        + output.history
        + output.decisions
        + output.open_questions
        + output.commitments
        + output.relevant_materials
        + output.talking_points
    )
