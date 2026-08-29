"""Deterministic meeting eligibility policy."""

import re
from dataclasses import dataclass
from enum import StrEnum

from context_smuggler.domain.calendar_block import MalformedManagedBlock, strip_managed_block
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

EXACT_ROUTINE_TITLE_PATTERN = re.compile(
    r"^(?:(?:team\s+)?lunch(?:\s+with\b.*)?|(?:daily\s+)?commute|"
    r"coffee(?:\s+break)?|gym|workout|school\s+run)$",
    flags=re.IGNORECASE,
)

CADENCE_PREFIX_PATTERN = re.compile(
    r"^(?:daily|weekly|monthly|weekdays?|morning|evening|nightly)\b",
    flags=re.IGNORECASE,
)

ROUTINE_ACTIVITY_PATTERN = re.compile(
    r"\b(?:breakfast|coffee|commute|dinner|exercise|gym|journal(?:ing)?|lunch|"
    r"meditation|personal\s+(?:sesh|session)|reading|routine|school\s+run|"
    r"goon\s+sesh|walk|workout)\b",
    flags=re.IGNORECASE,
)

MEETING_LANGUAGE_PATTERN = re.compile(
    r"(?:\b(?:briefing|call|check[ -]?in|demo|discussion|interview|kick[ -]?off|"
    r"meeting|planning|presentation|retro(?:spective)?|review|stand[ -]?up|sync|"
    r"workshop)\b|\b1:1\b|\bone[ -]on[ -]one\b)",
    flags=re.IGNORECASE,
)

CONFERENCE_LINK_PATTERN = re.compile(
    r"https?://(?:meet\.google\.com|(?:[\w.-]+\.)?zoom\.us|teams\.microsoft\.com)/",
    flags=re.IGNORECASE,
)


def _user_authored_description(description: str) -> str:
    try:
        return strip_managed_block(description)
    except MalformedManagedBlock:
        return description


def _has_other_attendee(event: CalendarEvent) -> bool:
    return any(not attendee.is_self for attendee in event.attendees)


def _has_strong_meeting_signals(
    event: CalendarEvent,
    normalized_title: str,
    user_description: str,
) -> bool:
    searchable_text = f"{normalized_title}\n{user_description}"
    return (
        _has_other_attendee(event)
        or bool(event.attachments)
        or bool(MEETING_LANGUAGE_PATTERN.search(searchable_text))
        or bool(CONFERENCE_LINK_PATTERN.search(user_description))
    )


def _has_strong_routine_signals(normalized_title: str) -> bool:
    return bool(EXACT_ROUTINE_TITLE_PATTERN.fullmatch(normalized_title)) or bool(
        CADENCE_PREFIX_PATTERN.search(normalized_title)
        and ROUTINE_ACTIVITY_PATTERN.search(normalized_title)
    )


def classify_event(event: CalendarEvent) -> EligibilityDecision:
    """Classify a Calendar event without model input or provider side effects."""

    user_description = _user_authored_description(event.description)
    if "#nobrief" in f"{event.title}\n{user_description}".casefold():
        return EligibilityDecision(False, EligibilityReason.EXPLICITLY_SKIPPED)
    if event.event_type in SYSTEM_EVENT_TYPES:
        return EligibilityDecision(False, EligibilityReason.SYSTEM_EVENT)
    if event.is_all_day:
        return EligibilityDecision(False, EligibilityReason.ALL_DAY)
    if event.status is EventStatus.CANCELLED:
        return EligibilityDecision(True, EligibilityReason.CANCELLED)
    if event.self_response_status is ResponseStatus.DECLINED:
        return EligibilityDecision(True, EligibilityReason.DECLINED)

    normalized_title = " ".join(event.title.split())
    if _has_strong_meeting_signals(event, normalized_title, user_description):
        return EligibilityDecision(True, EligibilityReason.ELIGIBLE_MEETING)
    if _has_strong_routine_signals(normalized_title):
        return EligibilityDecision(False, EligibilityReason.ROUTINE_EVENT)
    return EligibilityDecision(True, EligibilityReason.ELIGIBLE_MEETING)
