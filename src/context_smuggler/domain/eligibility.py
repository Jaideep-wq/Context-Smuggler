"""Deterministic meeting eligibility policy."""

import re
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
    ROUTINE_EVENT = "routine_event"


@dataclass(frozen=True, slots=True)
class EligibilityDecision:
    eligible: bool
    reason: EligibilityReason

    @property
    def calendar_publishable(self) -> bool:
        """Return whether a generated summary may be written to this event."""

        return self.eligible and self.reason not in {
            EligibilityReason.CANCELLED,
            EligibilityReason.DECLINED,
        }


SYSTEM_EVENT_TYPES = {
    EventType.BIRTHDAY,
    EventType.FOCUS_TIME,
    EventType.OUT_OF_OFFICE,
    EventType.WORKING_LOCATION,
}

ROUTINE_TITLE_PATTERN = re.compile(
    r"^(?:(?:team\s+)?lunch(?:\s+with\b.*)?|(?:daily\s+)?commute|"
    r"coffee(?:\s+break)?|gym|workout|school\s+run)$",
    flags=re.IGNORECASE,
)


def classify_event(event: CalendarEvent) -> EligibilityDecision:
    """Classify a Calendar event without model input or provider side effects."""

    if "#nobrief" in f"{event.title}\n{event.description}".casefold():
        return EligibilityDecision(False, EligibilityReason.EXPLICITLY_SKIPPED)
    if event.event_type in SYSTEM_EVENT_TYPES:
        return EligibilityDecision(False, EligibilityReason.SYSTEM_EVENT)
    if event.status is EventStatus.CANCELLED:
        return EligibilityDecision(True, EligibilityReason.CANCELLED)
    if event.self_response_status is ResponseStatus.DECLINED:
        return EligibilityDecision(True, EligibilityReason.DECLINED)
    if event.is_all_day:
        return EligibilityDecision(False, EligibilityReason.ALL_DAY)
    normalized_title = " ".join(event.title.split())
    if ROUTINE_TITLE_PATTERN.fullmatch(normalized_title):
        return EligibilityDecision(False, EligibilityReason.ROUTINE_EVENT)
    return EligibilityDecision(True, EligibilityReason.ELIGIBLE_MEETING)
