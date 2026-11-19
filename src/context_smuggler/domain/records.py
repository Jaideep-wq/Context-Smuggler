"""Provider-neutral workflow records."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from context_smuggler.agent.schemas import MeetingBriefOutput
from context_smuggler.domain.eligibility import EligibilityReason
from context_smuggler.domain.models import EvidenceRecord, EvidenceSource
from context_smuggler.domain.state import JobState, require_transition


class JobTrigger(StrEnum):
    INITIAL = "initial"
    MANUAL_REFRESH = "manual_refresh"
    SOURCE_CHANGE = "source_change"


class PublicationStatus(StrEnum):
    NOT_ATTEMPTED = "not_attempted"
    PUBLISHED = "published"
    UNCHANGED = "unchanged"
    FAILED = "failed"


class ContextOutcome(StrEnum):
    FOUND = "context_found"
    PARTIAL = "sources_unavailable"
    NO_CONTEXT = "no_context_found"


@dataclass(slots=True)
class BriefingJob:
    job_id: str
    idempotency_key: str
    owner_id: str
    event_instance_key: str
    event_id: str
    trigger: JobTrigger
    source_fingerprint: str
    due_at: datetime
    event_revision: str
    state: JobState = JobState.DISCOVERED
    attempt_count: int = 0
    eligibility_reason: EligibilityReason = EligibilityReason.ELIGIBLE_MEETING
    missing_sources: tuple[EvidenceSource, ...] = ()
    error_code: str | None = None

    def transition(self, target: JobState) -> None:
        require_transition(self.state, target)
        self.state = target


@dataclass(frozen=True, slots=True)
class Citation:
    evidence_id: str
    source: EvidenceSource
    provider: str
    title: str
    source_url: str
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class BriefingRecord:
    briefing_id: str
    owner_id: str
    event_instance_key: str
    event_id: str
    version: int
    generated_at: datetime
    source_fingerprint: str
    output: MeetingBriefOutput
    evidence: tuple[EvidenceRecord, ...]
    citations: tuple[Citation, ...]
    missing_sources: tuple[EvidenceSource, ...]
    publication_status: PublicationStatus
    calendar_description: str
    model_fallback: bool = False
    context_outcome: ContextOutcome | None = None

    @property
    def is_partially_complete(self) -> bool:
        return bool(self.missing_sources) or self.publication_status is PublicationStatus.FAILED


@dataclass(frozen=True, slots=True)
class AuditEntry:
    occurred_at: datetime
    action: str
    job_id: str | None = None
    event_id: str | None = None
    reason_code: str | None = None
    counts: dict[str, int] = field(default_factory=dict)
