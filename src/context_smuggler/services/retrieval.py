"""Bounded query construction, normalization, deduplication, and ranking."""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass
from datetime import datetime

from context_smuggler.domain.calendar_block import (
    END_MARKER,
    START_MARKER,
    MalformedManagedBlock,
    strip_managed_block,
)
from context_smuggler.domain.models import CalendarEvent, EvidenceRecord, EvidenceSource
from context_smuggler.mock_workspace.scenario import SourceUnavailable, SyntheticWorkspace

TAG_PATTERN = re.compile(r"<[^>]+>")
CONTROL_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
TOKEN_PATTERN = re.compile(r"[a-z0-9]{2,}")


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


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    evidence: tuple[EvidenceRecord, ...]
    missing_sources: tuple[EvidenceSource, ...]
    fingerprint: str
    diagnostics: RetrievalDiagnostics


def build_query_signals(event: CalendarEvent) -> QuerySignals:
    terms = tuple(dict.fromkeys(TOKEN_PATTERN.findall(event.title.casefold())))[:8]
    attendees = tuple(
        attendee.email.casefold() for attendee in event.attendees if not attendee.is_self
    )[:10]
    return QuerySignals(
        terms=terms, attendees=attendees, recurring_event_id=event.recurring_event_id
    )


class Retriever:
    def __init__(self, workspace: SyntheticWorkspace, *, per_source_limit: int = 20) -> None:
        self.workspace = workspace
        self.per_source_limit = per_source_limit

    async def retrieve(self, event: CalendarEvent) -> RetrievalResult:
        signals = build_query_signals(event)
        candidates: list[EvidenceRecord] = []
        missing: list[EvidenceSource] = []
        calls = (
            (EvidenceSource.CALENDAR, self.workspace.search_calendar),
            (EvidenceSource.GMAIL, self.workspace.search_gmail),
            (EvidenceSource.DRIVE, self.workspace.search_drive),
        )
        for source, search in calls:
            try:
                candidates.extend(await search(query=signals.query, limit=self.per_source_limit))
            except SourceUnavailable:
                missing.append(source)

        normalized = tuple(_normalize(record) for record in candidates)
        deduplicated = _deduplicate(normalized)
        ranked = tuple(
            sorted(
                deduplicated,
                key=lambda record: _rank(record, signals, event.start_at),
                reverse=True,
            )[:15]
        )
        counts = {
            source: sum(record.source is source for record in ranked) for source in EvidenceSource
        }
        diagnostics = RetrievalDiagnostics(
            candidate_count=len(candidates),
            retained_count=len(ranked),
            duplicate_count=len(normalized) - len(deduplicated),
            counts_by_source=counts,
        )
        return RetrievalResult(
            evidence=ranked,
            missing_sources=tuple(missing),
            fingerprint=evidence_fingerprint(event, ranked, tuple(missing)),
            diagnostics=diagnostics,
        )


def evidence_fingerprint(
    event: CalendarEvent,
    evidence: tuple[EvidenceRecord, ...],
    missing_sources: tuple[EvidenceSource, ...],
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
    return EvidenceRecord(
        evidence_id=record.evidence_id,
        source=record.source,
        title=title,
        excerpt=excerpt,
        occurred_at=record.occurred_at,
        source_url=record.source_url,
        revision=record.revision,
        metadata=dict(record.metadata),
    )


def _deduplicate(records: tuple[EvidenceRecord, ...]) -> tuple[EvidenceRecord, ...]:
    superseded_ids = {
        record.evidence_id for record in records if record.metadata.get("superseded_by")
    }
    seen_ids: set[str] = set()
    seen_content: set[tuple[EvidenceSource, str]] = set()
    retained: list[EvidenceRecord] = []
    for record in records:
        content_key = (record.source, record.excerpt.casefold())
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


def _rank(record: EvidenceRecord, signals: QuerySignals, meeting_start: datetime) -> float:
    haystack = f"{record.title} {record.excerpt}".casefold()
    term_score = sum(term in haystack for term in signals.terms) * 3.0
    attendee_score = sum(email.split("@", 1)[0] in haystack for email in signals.attendees)
    direct_score = 8.0 if record.metadata.get("kind") == "current_event" else 0.0
    current_drive_score = 5.0 if record.evidence_id.endswith("_v3") else 0.0
    age_days = max(0.0, (meeting_start - record.occurred_at).total_seconds() / 86400)
    recency_score = max(0.0, 5.0 - min(age_days, 30.0) / 6.0)
    return direct_score + current_drive_score + term_score + attendee_score + recency_score
