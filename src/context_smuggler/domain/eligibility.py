"""Deterministic meeting eligibility policy."""

from dataclasses import dataclass
from enum import StrEnum

from context_smuggler.domain.models import (
    CalendarEvent,
    EventStatus,
    EventType,
    ResponseStatus,
)


class EligibilityReason(StrEnum):
    ELIGIBLE_MEETING = "eligible_meeting"
    CANCELLED = "cancelled"
    DECLINED = "declined"
    EXPLICITLY_SKIPPED = "explicitly_skipped"
    SYSTEM_EVENT = "system_event"
    ALL_DAY = "all_day"
    NO_ATTENDEES = "no_attendees"
    NO_CONTEXT = "no_context"


@dataclass(frozen=True, slots=True)
class EligibilityDecision:
    eligible: bool
    reason: EligibilityReason


SYSTEM_EVENT_TYPES = {
    EventType.BIRTHDAY,
    EventType.FOCUS_TIME,
    EventType.OUT_OF_OFFICE,
    EventType.WORKING_LOCATION,
}


def classify_event(event: CalendarEvent) -> EligibilityDecision:
    """Classify a Calendar event without model input or provider side effects."""

    if event.status is EventStatus.CANCELLED:
        return EligibilityDecision(False, EligibilityReason.CANCELLED)
    if event.self_response_status is ResponseStatus.DECLINED:
        return EligibilityDecision(False, EligibilityReason.DECLINED)
    if "#nobrief" in f"{event.title}\n{event.description}".casefold():
        return EligibilityDecision(False, EligibilityReason.EXPLICITLY_SKIPPED)
    if event.event_type in SYSTEM_EVENT_TYPES:
        return EligibilityDecision(False, EligibilityReason.SYSTEM_EVENT)
    if event.is_all_day:
        return EligibilityDecision(False, EligibilityReason.ALL_DAY)
    if not event.attendees:
        return EligibilityDecision(False, EligibilityReason.NO_ATTENDEES)
    if not event.title.strip() and not event.description.strip():
        return EligibilityDecision(False, EligibilityReason.NO_CONTEXT)
    return EligibilityDecision(True, EligibilityReason.ELIGIBLE_MEETING)
