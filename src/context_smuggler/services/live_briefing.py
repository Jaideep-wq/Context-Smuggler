"""Calendar-backed evidence and deterministic live briefing fallback."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from enum import StrEnum

from context_smuggler.agent.schemas import Claim, MeetingBriefOutput
from context_smuggler.agent.synthesis import Synthesizer
from context_smuggler.domain.calendar_block import MalformedManagedBlock, strip_managed_block
from context_smuggler.domain.models import (
    CalendarEvent,
    Confidence,
    EventStatus,
    EvidenceRecord,
    EvidenceSource,
    ResponseStatus,
)
from context_smuggler.services.retrieval import (
    RetrievalDiagnostics,
    RetrievalResult,
    evidence_fingerprint,
    merge_retrieval_results,
)

LOW_SIGNAL_TITLES = {"", "block", "busy", "calendar event", "hold", "meeting"}
CANCELLATION_REASON_PATTERNS = (
    re.compile(
        r"\b(?:cancelled|canceled|cancellation)\b.{0,120}\b(?:because|due to|reason)\b", re.I
    ),
    re.compile(
        r"\b(?:because|due to|reason)\b.{0,120}\b(?:cancelled|canceled|cancellation)\b", re.I
    ),
)
DECLINE_REASON_PATTERNS = (
    re.compile(r"\b(?:declined|decline)\b.{0,120}\b(?:because|due to|reason)\b", re.I),
    re.compile(r"\b(?:because|due to|reason)\b.{0,120}\b(?:declined|decline)\b", re.I),
    re.compile(r"\b(?:unable|cannot|can't) to attend\b.{0,120}\b(?:because|due to)\b", re.I),
)


class ContextOutcome(StrEnum):
    FOUND = "context_found"
    PARTIAL = "sources_unavailable"
    NO_CONTEXT = "no_context_found"


@dataclass(frozen=True, slots=True)
class CalendarRetrieval:
    result: RetrievalResult
    searched_sources: tuple[EvidenceSource, ...]
    outcome: ContextOutcome
    deterministic_uncertainties: tuple[str, ...]


def build_calendar_retrieval(
    event: CalendarEvent,
    history: tuple[CalendarEvent, ...],
    *,
    searched_sources: tuple[EvidenceSource, ...] = (EvidenceSource.CALENDAR,),
    unavailable_sources: tuple[EvidenceSource, ...] = (
        EvidenceSource.GMAIL,
        EvidenceSource.DRIVE,
        EvidenceSource.COLLABORATION,
    ),
) -> CalendarRetrieval:
    """Build trusted evidence and distinguish absent context from unavailable sources."""

    current = _current_event_evidence(event)
    previous = tuple(_history_evidence(item, index) for index, item in enumerate(history))
    evidence = (current, *previous)
    meaningful_context = _has_meaningful_context(event, history)
    if meaningful_context:
        outcome = ContextOutcome.FOUND
    elif unavailable_sources:
        outcome = ContextOutcome.PARTIAL
    elif set(searched_sources) == set(EvidenceSource):
        outcome = ContextOutcome.NO_CONTEXT
    else:
        outcome = ContextOutcome.PARTIAL
    counts = {source: sum(item.source is source for item in evidence) for source in EvidenceSource}
    result = RetrievalResult(
        evidence=evidence,
        missing_sources=unavailable_sources,
        fingerprint=evidence_fingerprint(
            event,
            evidence,
            unavailable_sources,
            searched_sources,
        ),
        diagnostics=RetrievalDiagnostics(
            candidate_count=len(evidence),
            retained_count=len(evidence),
            duplicate_count=0,
            counts_by_source=counts,
        ),
        searched_sources=searched_sources,
    )
    return CalendarRetrieval(
        result=result,
        searched_sources=searched_sources,
        outcome=outcome,
        deterministic_uncertainties=_status_uncertainties(event, outcome, evidence),
    )


def build_connected_retrieval(
    event: CalendarEvent,
    history: tuple[CalendarEvent, ...],
    external: RetrievalResult,
) -> CalendarRetrieval:
    """Combine Calendar history with independently bounded connected sources."""

    calendar = build_calendar_retrieval(
        event,
        history,
        searched_sources=(EvidenceSource.CALENDAR,),
        unavailable_sources=(),
    )
    result = merge_retrieval_results(event, calendar.result, external)
    external_context = bool(external.evidence)
    if calendar.outcome is ContextOutcome.FOUND or external_context:
        outcome = ContextOutcome.FOUND
    elif result.missing_sources:
        outcome = ContextOutcome.PARTIAL
    else:
        outcome = ContextOutcome.NO_CONTEXT
    searched_sources = result.searched_sources
    return CalendarRetrieval(
        result=result,
        searched_sources=searched_sources,
        outcome=outcome,
        deterministic_uncertainties=_status_uncertainties(event, outcome, result.evidence),
    )


class CalendarOnlySynthesizer(Synthesizer):
    """Generate a grounded briefing when Calendar is the only connected source."""

    async def synthesize(
        self,
        *,
        event: CalendarEvent,
        retrieval: RetrievalResult,
        job_id: str,
    ) -> MeetingBriefOutput:
        del job_id
        current = next(
            item for item in retrieval.evidence if item.metadata.get("kind") == "current_event"
        )
        title = _event_title(event)
        why = [_claim(_status_claim(event, title), current)]
        description = _user_description(event)
        if description:
            why.append(_claim(f"Calendar notes for {title}: {description[:300]}", current))
        attendees = tuple(
            _claim(
                f"{attendee.display_name or attendee.email} is listed for {title}.",
                current,
            )
            for attendee in event.attendees
        )
        history = tuple(
            _claim(
                f"{item.title} records an earlier Calendar instance of {title}.",
                item,
            )
            for item in retrieval.evidence
            if item.metadata.get("kind") == "previous_event"
        )
        materials = (
            (
                _claim(
                    f"Calendar lists {len(event.attachments)} attachment reference(s) for {title}.",
                    current,
                ),
            )
            if event.attachments
            else ()
        )
        return MeetingBriefOutput(
            title=title,
            why=tuple(why),
            attendees=attendees,
            history=history,
            decisions=(),
            open_questions=(),
            commitments=(),
            relevant_materials=materials,
            talking_points=(
                _claim(f"Review the available Calendar details for {title}.", current),
            ),
            uncertainties=(),
            source_coverage=(EvidenceSource.CALENDAR,),
            short_summary=_short_summary(event, title),
            short_summary_evidence_ids=(current.evidence_id,),
        )


def _current_event_evidence(event: CalendarEvent) -> EvidenceRecord:
    title = _event_title(event)
    attendee_names = ", ".join(
        attendee.display_name or attendee.email for attendee in event.attendees
    )
    description = _user_description(event)
    excerpt_parts = [
        f"Calendar event details for {title}.",
        f"Status: {event.status.value}.",
        f"Your RSVP: {event.self_response_status.value}.",
        f"Starts: {event.start_at.isoformat()}.",
        f"Ends: {event.end_at.isoformat()}.",
        f"Organizer: {event.organizer_email or 'not provided'}.",
        f"Attendees: {attendee_names or 'none'}.",
        f"Attachment count: {len(event.attachments)}.",
    ]
    if description:
        excerpt_parts.append(f"Calendar note: {description[:600]}")
    return EvidenceRecord(
        evidence_id="cal_current_event",
        source=EvidenceSource.CALENDAR,
        title=title,
        excerpt=" ".join(excerpt_parts),
        occurred_at=event.start_at,
        source_url=event.source_url,
        revision=event.etag,
        metadata={"kind": "current_event"},
    )


def _history_evidence(event: CalendarEvent, index: int) -> EvidenceRecord:
    title = _event_title(event)
    digest = hashlib.sha256(event.instance_key.encode()).hexdigest()[:12]
    description = _user_description(event)
    excerpt = (
        f"Previous Calendar event details for {title}. "
        f"Status: {event.status.value}. Started: {event.start_at.isoformat()}."
    )
    if description:
        excerpt = f"{excerpt} Calendar note: {description[:500]}"
    return EvidenceRecord(
        evidence_id=f"cal_previous_{index}_{digest}",
        source=EvidenceSource.CALENDAR,
        title=title,
        excerpt=excerpt,
        occurred_at=event.start_at,
        source_url=event.source_url,
        revision=event.etag,
        metadata={"kind": "previous_event"},
    )


def _has_meaningful_context(
    event: CalendarEvent,
    history: tuple[CalendarEvent, ...],
) -> bool:
    title = " ".join(event.title.casefold().split())
    return bool(
        title not in LOW_SIGNAL_TITLES or _user_description(event) or event.attachments or history
    )


def _status_uncertainties(
    event: CalendarEvent,
    outcome: ContextOutcome,
    evidence: tuple[EvidenceRecord, ...],
) -> tuple[str, ...]:
    notices: list[str] = []
    reason_found = _has_status_reason(event, evidence)
    if event.status is EventStatus.CANCELLED and not reason_found:
        notices.append(
            "No evidence-backed cancellation reason was found in connected Calendar context."
        )
    if event.self_response_status is ResponseStatus.DECLINED and not reason_found:
        notices.append("No evidence-backed decline reason was found in connected Calendar context.")
    if outcome is ContextOutcome.NO_CONTEXT:
        notices.append(
            "All enabled sources were searched successfully, but no useful context was found."
        )
    return tuple(notices)


def _has_status_reason(
    event: CalendarEvent,
    evidence: tuple[EvidenceRecord, ...],
) -> bool:
    description = _user_description(event)
    if re.search(r"\breason\s*:", description, re.I):
        return True
    external_texts = (
        f"{item.title} {item.excerpt}"
        for item in evidence
        if item.source is not EvidenceSource.CALENDAR
    )
    texts = (description, *external_texts)
    patterns: tuple[re.Pattern[str], ...] = ()
    if event.status is EventStatus.CANCELLED:
        patterns = CANCELLATION_REASON_PATTERNS
    elif event.self_response_status is ResponseStatus.DECLINED:
        patterns = DECLINE_REASON_PATTERNS
    return any(pattern.search(text) for text in texts for pattern in patterns)


def _status_claim(event: CalendarEvent, title: str) -> str:
    if event.status is EventStatus.CANCELLED:
        return f"Calendar marks {title} as cancelled."
    if event.self_response_status is ResponseStatus.DECLINED:
        return f"Your Calendar RSVP for {title} is declined."
    return f"Calendar schedules {title}."


def _short_summary(event: CalendarEvent, title: str) -> str:
    if event.status is EventStatus.CANCELLED:
        return f"Calendar marks {title} as cancelled."
    if event.self_response_status is ResponseStatus.DECLINED:
        return f"Your Calendar RSVP for {title} is declined."
    return f"Prepare for {title} using the available Calendar details."


def _event_title(event: CalendarEvent) -> str:
    return " ".join(event.title.split()) or "Untitled Calendar event"


def _user_description(event: CalendarEvent) -> str:
    try:
        description = strip_managed_block(event.description)
    except MalformedManagedBlock:
        description = event.description
    return " ".join(description.split())


def _claim(text: str, evidence: EvidenceRecord) -> Claim:
    return Claim(
        text=text,
        evidence_ids=(evidence.evidence_id,),
        confidence=Confidence.HIGH,
    )
