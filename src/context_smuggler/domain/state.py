"""Workflow states and guarded transitions."""

from enum import StrEnum


class JobState(StrEnum):
    DISCOVERED = "discovered"
    SCHEDULED = "scheduled"
    RETRIEVING = "retrieving"
    SYNTHESIZING = "synthesizing"
    READY = "ready"
    REFRESHING = "refreshing"
    PARTIALLY_COMPLETE = "partially_complete"
    FAILED = "failed"
    STALE = "stale"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"


TERMINAL_STATES = {
    JobState.READY,
    JobState.PARTIALLY_COMPLETE,
    JobState.FAILED,
    JobState.CANCELLED,
    JobState.SKIPPED,
}


ALLOWED_TRANSITIONS: dict[JobState, set[JobState]] = {
    JobState.DISCOVERED: {
        JobState.SCHEDULED,
        JobState.REFRESHING,
        JobState.SKIPPED,
        JobState.CANCELLED,
    },
    JobState.SCHEDULED: {JobState.RETRIEVING, JobState.CANCELLED, JobState.STALE},
    JobState.RETRIEVING: {
        JobState.SYNTHESIZING,
        JobState.PARTIALLY_COMPLETE,
        JobState.FAILED,
        JobState.STALE,
        JobState.CANCELLED,
    },
    JobState.SYNTHESIZING: {
        JobState.READY,
        JobState.PARTIALLY_COMPLETE,
        JobState.FAILED,
        JobState.STALE,
        JobState.CANCELLED,
    },
    JobState.READY: {JobState.REFRESHING, JobState.STALE, JobState.CANCELLED},
    JobState.REFRESHING: {
        JobState.RETRIEVING,
        JobState.READY,
        JobState.PARTIALLY_COMPLETE,
        JobState.FAILED,
        JobState.STALE,
        JobState.CANCELLED,
    },
    JobState.PARTIALLY_COMPLETE: {JobState.REFRESHING, JobState.STALE, JobState.CANCELLED},
    JobState.FAILED: {JobState.REFRESHING, JobState.CANCELLED},
    JobState.STALE: {JobState.REFRESHING, JobState.CANCELLED},
    JobState.CANCELLED: set(),
    JobState.SKIPPED: set(),
}


class InvalidTransition(ValueError):
    """Raised when deterministic workflow code attempts an invalid transition."""


def require_transition(current: JobState, target: JobState) -> None:
    """Validate one explicit state transition."""

    if target not in ALLOWED_TRANSITIONS[current]:
        raise InvalidTransition(f"Cannot transition from {current.value} to {target.value}")
