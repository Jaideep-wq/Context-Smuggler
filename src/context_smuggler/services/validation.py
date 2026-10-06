"""Deterministic grounding, disclosure validation, and citation resolution."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from context_smuggler.agent.schemas import Claim, MeetingBriefOutput
from context_smuggler.domain.models import Confidence, EvidenceRecord, EvidenceSource
from context_smuggler.domain.records import Citation

ALLOWED_SOURCE_HOSTS = {"calendar.google.com", "drive.google.com", "mail.google.com"}
ALLOWED_SOURCE_SUFFIXES = (".slack.com",)
URL_IN_TEXT = re.compile(r"https?://", flags=re.IGNORECASE)
EMAIL_IN_TEXT = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b")
TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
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
REQUIRED_CLAIM_FIELDS = {"why", "talking_points"}
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "before",
    "by",
    "for",
    "from",
    "has",
    "have",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "this",
    "to",
    "was",
    "were",
    "with",
}
MATERIAL_ASSERTIONS = {
    "approve",
    "cancel",
    "decline",
    "delay",
    "fail",
    "postpone",
    "reject",
}
NEGATION_TOKENS = {"neither", "never", "no", "nor", "not", "without"}
FORBIDDEN_SUMMARY_PHRASES = {
    "confidence reasoning",
    "evidence excerpt",
    "missing source",
    "private note",
    "relationship history",
    "source link",
}
SAFE_CALENDAR_SUMMARY_FALLBACK = "Context Smuggler briefing ready."


class BriefingValidationError(ValueError):
    """Raised when model output cannot be safely grounded or disclosed."""


class ShortSummaryValidationError(BriefingValidationError):
    """Raised when only the disclosure-safe Calendar summary is invalid."""


@dataclass(frozen=True, slots=True)
class ValidatedBriefing:
    output: MeetingBriefOutput
    citations: tuple[Citation, ...]
    removed_claim_count: int


def validate_briefing(
    output: MeetingBriefOutput,
    evidence: tuple[EvidenceRecord, ...],
    missing_sources: tuple[EvidenceSource, ...] = (),
    deterministic_uncertainties: tuple[str, ...] = (),
    searched_sources: tuple[EvidenceSource, ...] = (),
) -> ValidatedBriefing:
    """Remove unsupported optional claims and reject unsafe required content."""

    evidence_by_id = {item.evidence_id: item for item in evidence}
    sanitized_sections: dict[str, tuple[Claim, ...]] = {}
    removed_claim_count = 0

    for field_name in CLAIM_FIELDS:
        retained: list[Claim] = []
        for claim in getattr(output, field_name):
            cited = _resolve_claim_evidence(claim, evidence_by_id)
            if _text_is_supported(claim.text, cited):
                retained.append(claim)
            else:
                removed_claim_count += 1
        if field_name in REQUIRED_CLAIM_FIELDS and not retained:
            raise BriefingValidationError(
                f"Required section has no grounded claims after validation: {field_name}"
            )
        sanitized_sections[field_name] = tuple(retained)

    _validate_short_summary(output, evidence_by_id)
    if searched_sources:
        source_coverage = tuple(
            source for source in searched_sources if source not in set(missing_sources)
        )
    else:
        if set(output.source_coverage) - {item.source for item in evidence}:
            raise BriefingValidationError("Source coverage claims a source absent from evidence")
        source_coverage = output.source_coverage

    uncertainties = (
        *(
            f"{source.value.title()} was unavailable or not connected, "
            "so related context may be incomplete."
            for source in missing_sources
        ),
        *deterministic_uncertainties,
    )[:8]
    if removed_claim_count:
        note = (
            f"{removed_claim_count} generated claim(s) were removed because the cited "
            "evidence did not provide enough support."
        )
        uncertainties = (*uncertainties[:7], note)
    sanitized = MeetingBriefOutput.model_validate(
        {
            **output.model_dump(),
            **sanitized_sections,
            "uncertainties": uncertainties,
            "source_coverage": source_coverage,
        }
    )
    citations = _resolve_citations(sanitized, evidence_by_id)
    return ValidatedBriefing(
        output=sanitized,
        citations=citations,
        removed_claim_count=removed_claim_count,
    )


def validate_briefing_with_safe_summary(
    output: MeetingBriefOutput,
    evidence: tuple[EvidenceRecord, ...],
    missing_sources: tuple[EvidenceSource, ...] = (),
    deterministic_uncertainties: tuple[str, ...] = (),
    searched_sources: tuple[EvidenceSource, ...] = (),
) -> ValidatedBriefing:
    """Apply one bounded deterministic repair for required or disclosure-safe content."""

    try:
        return validate_briefing(
            output,
            evidence,
            missing_sources=missing_sources,
            deterministic_uncertainties=deterministic_uncertainties,
            searched_sources=searched_sources,
        )
    except ShortSummaryValidationError:
        repair_field = None
    except BriefingValidationError as error:
        prefix = "Required section has no grounded claims after validation: "
        if not str(error).startswith(prefix):
            raise
        repair_field = str(error).removeprefix(prefix)
        if repair_field not in REQUIRED_CLAIM_FIELDS:
            raise
    current = next(
        (item for item in evidence if item.metadata.get("kind") == "current_event"),
        None,
    )
    if current is None:
        raise BriefingValidationError("Current Calendar evidence is required for safe fallback")
    if repair_field == "why":
        fallback = output.model_copy(
            update={
                "why": (_calendar_fallback_claim("Calendar schedules", current),),
            }
        )
    elif repair_field == "talking_points":
        fallback = output.model_copy(
            update={
                "talking_points": (
                    _calendar_fallback_claim("Review the available Calendar details for", current),
                ),
            }
        )
    else:
        fallback = output.model_copy(
            update={
                "short_summary": SAFE_CALENDAR_SUMMARY_FALLBACK,
                "short_summary_evidence_ids": (current.evidence_id,),
            }
        )
    return validate_briefing(
        fallback,
        evidence,
        missing_sources=missing_sources,
        deterministic_uncertainties=deterministic_uncertainties,
        searched_sources=searched_sources,
    )


def _calendar_fallback_claim(prefix: str, current: EvidenceRecord) -> Claim:
    return Claim(
        text=f"{prefix} {current.title}.",
        evidence_ids=(current.evidence_id,),
        confidence=Confidence.HIGH,
    )


def _resolve_claim_evidence(
    claim: Claim,
    evidence_by_id: dict[str, EvidenceRecord],
) -> tuple[EvidenceRecord, ...]:
    if URL_IN_TEXT.search(claim.text):
        raise BriefingValidationError("Model claim text must not contain arbitrary URLs")
    cited: list[EvidenceRecord] = []
    for evidence_id in claim.evidence_ids:
        try:
            cited.append(evidence_by_id[evidence_id])
        except KeyError as error:
            raise BriefingValidationError(f"Unknown evidence ID: {evidence_id}") from error
    return tuple(cited)


def _validate_short_summary(
    output: MeetingBriefOutput,
    evidence_by_id: dict[str, EvidenceRecord],
) -> None:
    summary = output.short_summary
    if URL_IN_TEXT.search(summary):
        raise ShortSummaryValidationError("Calendar summary must not contain arbitrary URLs")
    if EMAIL_IN_TEXT.search(summary):
        raise ShortSummaryValidationError("Calendar summary must not contain email addresses")
    if "\n" in summary or "\r" in summary or "<!--" in summary or "-->" in summary:
        raise ShortSummaryValidationError("Calendar summary must be one marker-free line")
    normalized = " ".join(summary.casefold().split())
    if any(phrase in normalized for phrase in FORBIDDEN_SUMMARY_PHRASES):
        raise ShortSummaryValidationError("Calendar summary contains private briefing details")
    if any(evidence_id.casefold() in normalized for evidence_id in evidence_by_id):
        raise ShortSummaryValidationError("Calendar summary must not expose evidence IDs")

    cited: list[EvidenceRecord] = []
    for evidence_id in output.short_summary_evidence_ids:
        try:
            cited.append(evidence_by_id[evidence_id])
        except KeyError as error:
            raise ShortSummaryValidationError(
                f"Unknown short-summary evidence ID: {evidence_id}"
            ) from error
    if any(item.metadata.get("kind") != "current_event" for item in cited):
        raise ShortSummaryValidationError(
            "Calendar summary must use only the current shared event as evidence"
        )
    if summary == SAFE_CALENDAR_SUMMARY_FALLBACK:
        return
    if not _text_is_supported(summary, tuple(cited)):
        raise ShortSummaryValidationError("Calendar summary is not grounded in its cited evidence")
    if _copies_long_evidence_phrase(summary, tuple(cited)):
        raise ShortSummaryValidationError("Calendar summary exposes an evidence excerpt")


def _text_is_supported(text: str, evidence: tuple[EvidenceRecord, ...]) -> bool:
    anchors = _claim_anchors(text, evidence)
    return any(_record_supports_text(text, item, anchors) for item in evidence)


def _record_supports_text(
    text: str,
    evidence: EvidenceRecord,
    anchors: set[str],
) -> bool:
    claim_tokens = _content_tokens(text)
    evidence_text = f"{evidence.title} {evidence.excerpt}"
    evidence_tokens = _content_tokens(evidence_text)
    if not claim_tokens:
        return False
    overlap = claim_tokens & evidence_tokens
    minimum_overlap = min(2, len(claim_tokens))
    if len(overlap) < minimum_overlap:
        return False
    if len(overlap) / len(claim_tokens) < 0.35:
        return False
    material_claims = claim_tokens & MATERIAL_ASSERTIONS
    if not material_claims <= evidence_tokens:
        return False
    if not anchors <= evidence_tokens:
        return False
    for assertion in material_claims:
        claim_polarities = _term_polarities(text, assertion)
        evidence_polarities = _term_polarities(evidence_text, assertion)
        if not claim_polarities <= evidence_polarities:
            return False
    if _has_negation(text) and not _has_negation(evidence_text):
        return False
    return True


def _claim_anchors(text: str, evidence: tuple[EvidenceRecord, ...]) -> set[str]:
    """Return entity-like cited tokens that must occur together in one record."""

    claim_tokens = _content_tokens(text)
    cited_named_tokens = {
        _normalize_token(token.casefold())
        for item in evidence
        for token in re.findall(
            r"\b[A-Z][A-Za-z0-9]*\b",
            f"{item.title} {item.excerpt}",
        )
    }
    return claim_tokens & cited_named_tokens


def _content_tokens(text: str) -> set[str]:
    return {
        normalized
        for token in TOKEN_PATTERN.findall(text.casefold())
        if (normalized := _normalize_token(token)) not in STOPWORDS and len(normalized) > 1
    }


def _normalize_token(token: str) -> str:
    if token.startswith("attend"):
        return "attend"
    irregular = {
        "approval": "approve",
        "approved": "approve",
        "cancelled": "cancel",
        "chose": "choose",
        "chosen": "choose",
        "declined": "decline",
        "delayed": "delay",
        "failed": "fail",
        "postponed": "postpone",
        "rejected": "reject",
    }
    if token in irregular:
        return irregular[token]
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 4 and token.endswith("ies"):
        return f"{token[:-3]}y"
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _term_polarities(text: str, term: str) -> set[bool]:
    tokens = [_normalize_token(token) for token in TOKEN_PATTERN.findall(text.casefold())]
    polarities: set[bool] = set()
    for index, token in enumerate(tokens):
        if token != term:
            continue
        preceding = tokens[max(0, index - 3) : index]
        polarities.add(any(item in NEGATION_TOKENS for item in preceding))
    return polarities


def _has_negation(text: str) -> bool:
    return any(
        _normalize_token(token) in NEGATION_TOKENS
        for token in TOKEN_PATTERN.findall(text.casefold())
    )


def _copies_long_evidence_phrase(
    summary: str,
    evidence: tuple[EvidenceRecord, ...],
    *,
    phrase_length: int = 8,
) -> bool:
    summary_tokens = TOKEN_PATTERN.findall(summary.casefold())
    if len(summary_tokens) < phrase_length:
        return False
    summary_phrases = {
        tuple(summary_tokens[index : index + phrase_length])
        for index in range(len(summary_tokens) - phrase_length + 1)
    }
    for item in evidence:
        source_tokens = TOKEN_PATTERN.findall(item.excerpt.casefold())
        for index in range(len(source_tokens) - phrase_length + 1):
            if tuple(source_tokens[index : index + phrase_length]) in summary_phrases:
                return True
    return False


def _is_allowed_source_url(url: str) -> bool:
    parsed = urlparse(url)
    hostname = parsed.hostname or ""
    return parsed.scheme == "https" and (
        hostname in ALLOWED_SOURCE_HOSTS
        or any(hostname.endswith(suffix) for suffix in ALLOWED_SOURCE_SUFFIXES)
    )


def _resolve_citations(
    output: MeetingBriefOutput,
    evidence_by_id: dict[str, EvidenceRecord],
) -> tuple[Citation, ...]:
    referenced_ids: list[str] = []
    for claim in _all_claims(output):
        for evidence_id in claim.evidence_ids:
            if evidence_id not in referenced_ids:
                referenced_ids.append(evidence_id)
    for evidence_id in output.short_summary_evidence_ids:
        if evidence_id not in referenced_ids:
            referenced_ids.append(evidence_id)

    citations: list[Citation] = []
    for evidence_id in referenced_ids:
        item = evidence_by_id[evidence_id]
        if not _is_allowed_source_url(item.source_url):
            raise BriefingValidationError(f"Untrusted source URL for {evidence_id}")
        citations.append(
            Citation(
                evidence_id=item.evidence_id,
                source=item.source,
                provider=item.metadata.get("provider", item.source.value),
                title=item.title,
                source_url=item.source_url,
                occurred_at=item.occurred_at,
            )
        )
    return tuple(citations)


def _all_claims(output: MeetingBriefOutput) -> tuple[Claim, ...]:
    return tuple(claim for field_name in CLAIM_FIELDS for claim in getattr(output, field_name))
