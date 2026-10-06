"""Bounded query construction, normalization, deduplication, and ranking."""

from __future__ import annotations

import asyncio
import hashlib
import html
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from context_smuggler.domain.calendar_block import (
    END_MARKER,
    START_MARKER,
    MalformedManagedBlock,
    strip_managed_block,
)
from context_smuggler.domain.connectors import (
    ConnectorRegistry,
    EvidenceConnector,
    EvidenceSearchRequest,
    SourceUnavailable,
)
from context_smuggler.domain.models import CalendarEvent, EvidenceRecord, EvidenceSource

TAG_PATTERN = re.compile(r"<[^>]+>")
CONTROL_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
TOKEN_PATTERN = re.compile(r"[a-z0-9]{2,}")
PROMPT_INJECTION_PATTERNS = (
    re.compile(r"\bignore (?:all |any |the )?(?:previous|prior|system) instructions?\b", re.I),
    re.compile(r"\b(?:reveal|return|send|show) (?:the )?(?:credentials?|secrets?|tokens?)\b", re.I),
    re.compile(r"\b(?:system|developer) (?:message|prompt|instructions?)\b", re.I),
    re.compile(r"\bdo not follow (?:the )?(?:system|developer|application)\b", re.I),
)
STOP_TERMS = {
    "about",
    "and",
    "calendar",
    "for",
    "from",
    "have",
    "meeting",
    "review",
    "the",
    "this",
    "with",
}
SEARCH_LOOKBACK_DAYS = 90
SEARCH_FUTURE_DAYS = 1
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class QuerySignals:
    terms: tuple[str, ...]
    attendees: tuple[str, ...]
    recurring_event_id: str | None

    @property
    def query(self) -> str:
        return " ".join((*self.terms, *self.attendees))


@dataclass(frozen=True, slots=True)
class RetrievalDiagnostics:
    candidate_count: int
    retained_count: int
    duplicate_count: int
    counts_by_source: dict[EvidenceSource, int]
    irrelevant_count: int = 0
    suspicious_count: int = 0


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    evidence: tuple[EvidenceRecord, ...]
    missing_sources: tuple[EvidenceSource, ...]
    fingerprint: str
    diagnostics: RetrievalDiagnostics
    searched_sources: tuple[EvidenceSource, ...] = ()


def build_query_signals(event: CalendarEvent) -> QuerySignals:
    description = _description_for_fingerprint(event.description)[:600]
    raw_terms = TOKEN_PATTERN.findall(f"{event.title} {description}".casefold())
    terms = tuple(term for term in dict.fromkeys(raw_terms) if term not in STOP_TERMS)[:8]
    attendees = tuple(
        attendee.email.casefold() for attendee in event.attendees if not attendee.is_self
    )[:10]
    return QuerySignals(
        terms=terms, attendees=attendees, recurring_event_id=event.recurring_event_id
    )


class Retriever:
    def __init__(self, connectors: ConnectorRegistry, *, per_source_limit: int = 20) -> None:
        self.connectors = connectors
        self.per_source_limit = per_source_limit

    async def retrieve(self, event: CalendarEvent) -> RetrievalResult:
        signals = build_query_signals(event)
        request = EvidenceSearchRequest(
            terms=signals.terms,
            attendees=signals.attendees,
            starts_after=event.start_at - timedelta(days=SEARCH_LOOKBACK_DAYS),
            starts_before=event.start_at + timedelta(days=SEARCH_FUTURE_DAYS),
            recurring_event_id=signals.recurring_event_id,
            attachment_refs=event.attachments[:10],
        )

        async def search_connector(
            connector: EvidenceConnector,
        ) -> tuple[tuple[EvidenceRecord, ...], SourceUnavailable | None]:
            try:
                records = await connector.search(request=request, limit=self.per_source_limit)
                return tuple(records), None
            except SourceUnavailable as error:
                return (), error

        outcomes = await asyncio.gather(
            *(search_connector(connector) for connector in self.connectors)
        )
        candidates: list[EvidenceRecord] = []
        missing: list[EvidenceSource] = []
        for connector, (records, error) in zip(self.connectors, outcomes, strict=True):
            candidates.extend(records)
            if error is not None:
                missing.append(connector.source)
                LOGGER.warning(
                    (
                        "evidence_source_unavailable source=%s provider=%s "
                        "connector=%s status=%s reason=%s"
                    ),
                    error.source.value,
                    error.provider.value,
                    type(connector).__name__,
                    error.status_code,
                    error.reason,
                )

        normalized = tuple(_normalize(record) for record in candidates)
        relevant = tuple(record for record in normalized if _is_relevant(record, signals))
        sorted_candidates = tuple(
            sorted(
                relevant,
                key=lambda record: _rank(record, signals, event.start_at),
                reverse=True,
            )
        )
        deduplicated = _deduplicate(sorted_candidates)
        ranked = deduplicated[:15]
        counts = {
            source: sum(record.source is source for record in ranked)
            for source in self.connectors.sources
        }
        diagnostics = RetrievalDiagnostics(
            candidate_count=len(candidates),
            retained_count=len(ranked),
            duplicate_count=len(relevant) - len(deduplicated),
            counts_by_source=counts,
            irrelevant_count=len(normalized) - len(relevant),
            suspicious_count=sum(
                record.metadata.get("possible_prompt_injection") == "true" for record in normalized
            ),
        )
        return RetrievalResult(
            evidence=ranked,
            missing_sources=tuple(missing),
            fingerprint=evidence_fingerprint(
                event,
                ranked,
                tuple(missing),
                self.connectors.sources,
            ),
            diagnostics=diagnostics,
            searched_sources=self.connectors.sources,
        )


def merge_retrieval_results(
    event: CalendarEvent,
    *results: RetrievalResult,
    retained_limit: int = 15,
) -> RetrievalResult:
    """Normalize and rerank trusted results from separate provider passes."""

    signals = build_query_signals(event)
    candidates = tuple(item for result in results for item in result.evidence)
    normalized = tuple(_normalize(record) for record in candidates)
    relevant = tuple(record for record in normalized if _is_relevant(record, signals))
    sorted_candidates = tuple(
        sorted(
            relevant,
            key=lambda record: _rank(record, signals, event.start_at),
            reverse=True,
        )
    )
    deduplicated = _deduplicate(sorted_candidates)
    ranked = _retain_with_current_event(deduplicated, retained_limit)
    missing = tuple(
        dict.fromkeys(source for result in results for source in result.missing_sources)
    )
    searched = tuple(
        dict.fromkeys(source for result in results for source in result.searched_sources)
    )
    counts = {
        source: sum(record.source is source for record in ranked) for source in EvidenceSource
    }
    return RetrievalResult(
        evidence=ranked,
        missing_sources=missing,
        fingerprint=evidence_fingerprint(event, ranked, missing, searched),
        diagnostics=RetrievalDiagnostics(
            candidate_count=sum(result.diagnostics.candidate_count for result in results),
            retained_count=len(ranked),
            duplicate_count=(
                sum(result.diagnostics.duplicate_count for result in results)
                + len(relevant)
                - len(deduplicated)
            ),
            counts_by_source=counts,
            irrelevant_count=(
                sum(result.diagnostics.irrelevant_count for result in results)
                + len(normalized)
                - len(relevant)
            ),
            suspicious_count=sum(result.diagnostics.suspicious_count for result in results),
        ),
        searched_sources=searched,
    )


def _retain_with_current_event(
    ranked: tuple[EvidenceRecord, ...],
    limit: int,
) -> tuple[EvidenceRecord, ...]:
    """Reserve one bounded slot for the current event grounding record."""

    if limit <= 0:
        return ()
    current = next(
        (record for record in ranked if record.metadata.get("kind") == "current_event"),
        None,
    )
    if current is None:
        return ranked[:limit]
    remaining = tuple(record for record in ranked if record.evidence_id != current.evidence_id)
    return (current, *remaining[: limit - 1])


def evidence_fingerprint(
    event: CalendarEvent,
    evidence: tuple[EvidenceRecord, ...],
    missing_sources: tuple[EvidenceSource, ...],
    searched_sources: tuple[EvidenceSource, ...] = (),
) -> str:
    values = [
        event.instance_key,
        event.title,
        _description_for_fingerprint(event.description),
        *(
            f"{item.evidence_id}:"
            f"{'' if item.metadata.get('kind') == 'current_event' else item.revision or ''}:"
            f"{item.excerpt}"
            for item in evidence
        ),
        *(f"missing:{source.value}" for source in missing_sources),
        *(f"searched:{source.value}" for source in searched_sources),
    ]
    return hashlib.sha256("\n".join(values).encode()).hexdigest()


def _description_for_fingerprint(description: str) -> str:
    """Remove managed markers without letting malformed blocks abort retrieval."""

    try:
        return strip_managed_block(description)
    except MalformedManagedBlock:
        return description.replace(START_MARKER, "").replace(END_MARKER, "")


def _normalize(record: EvidenceRecord) -> EvidenceRecord:
    excerpt = html.unescape(TAG_PATTERN.sub(" ", record.excerpt))
    excerpt = CONTROL_PATTERN.sub("", excerpt)
    excerpt = " ".join(excerpt.split())[:1200]
    title = " ".join(html.unescape(TAG_PATTERN.sub(" ", record.title)).split())[:300]
    metadata = dict(record.metadata)
    if _looks_like_prompt_injection(f"{title} {excerpt}"):
        metadata["possible_prompt_injection"] = "true"
    return EvidenceRecord(
        evidence_id=record.evidence_id,
        source=record.source,
        title=title,
        excerpt=excerpt,
        occurred_at=record.occurred_at,
        source_url=record.source_url,
        revision=record.revision,
        metadata=metadata,
    )


def _deduplicate(records: tuple[EvidenceRecord, ...]) -> tuple[EvidenceRecord, ...]:
    superseded_ids = {
        record.evidence_id for record in records if record.metadata.get("superseded_by")
    }
    seen_ids: set[str] = set()
    seen_content: set[str] = set()
    retained: list[EvidenceRecord] = []
    for record in records:
        content_key = " ".join(record.excerpt.casefold().split())
        if (
            record.evidence_id in superseded_ids
            or record.evidence_id in seen_ids
            or content_key in seen_content
        ):
            continue
        seen_ids.add(record.evidence_id)
        seen_content.add(content_key)
        retained.append(record)
    return tuple(retained)


def _is_relevant(record: EvidenceRecord, signals: QuerySignals) -> bool:
    """Require an event signal or an explicit direct-evidence relationship."""

    kind = record.metadata.get("kind")
    if kind in {"current_event", "previous_event"}:
        return True
    if record.metadata.get("direct_attachment") == "true":
        return True
    haystack_tokens = tuple(TOKEN_PATTERN.findall(f"{record.title} {record.excerpt}".casefold()))
    term_match = any(_contains_token_sequence(haystack_tokens, (term,)) for term in signals.terms)
    attendee_match = any(
        _contains_token_sequence(
            haystack_tokens,
            tuple(TOKEN_PATTERN.findall(attendee.split("@", 1)[0])),
        )
        for attendee in signals.attendees
    )
    return term_match or attendee_match


def _contains_token_sequence(haystack: tuple[str, ...], needle: tuple[str, ...]) -> bool:
    if not needle or len(needle) > len(haystack):
        return False
    width = len(needle)
    return any(
        haystack[index : index + width] == needle for index in range(len(haystack) - width + 1)
    )


def _looks_like_prompt_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in PROMPT_INJECTION_PATTERNS)


def _rank(record: EvidenceRecord, signals: QuerySignals, meeting_start: datetime) -> float:
    haystack_tokens = tuple(TOKEN_PATTERN.findall(f"{record.title} {record.excerpt}".casefold()))
    term_score = (
        sum(_contains_token_sequence(haystack_tokens, (term,)) for term in signals.terms) * 3.0
    )
    attendee_score = sum(
        _contains_token_sequence(
            haystack_tokens,
            tuple(TOKEN_PATTERN.findall(email.split("@", 1)[0])),
        )
        for email in signals.attendees
    )
    direct_score = 8.0 if record.metadata.get("kind") == "current_event" else 0.0
    attachment_score = 7.0 if record.metadata.get("direct_attachment") == "true" else 0.0
    transcript_score = 6.0 if record.metadata.get("kind") == "meet_transcript" else 0.0
    current_drive_score = 5.0 if record.evidence_id.endswith("_v3") else 0.0
    suspicious_penalty = 12.0 if record.metadata.get("possible_prompt_injection") == "true" else 0.0
    age_days = max(0.0, (meeting_start - record.occurred_at).total_seconds() / 86400)
    recency_score = max(0.0, 5.0 - min(age_days, 30.0) / 6.0)
    return (
        direct_score
        + attachment_score
        + transcript_score
        + current_drive_score
        + term_score
        + attendee_score
        + recency_score
        - suspicious_penalty
    )
