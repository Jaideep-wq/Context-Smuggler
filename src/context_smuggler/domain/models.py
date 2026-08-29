"""Provider-neutral values used by the meeting briefing workflow."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class EventStatus(StrEnum):
    CONFIRMED = "confirmed"
    TENTATIVE = "tentative"
    CANCELLED = "cancelled"


class EventType(StrEnum):
    DEFAULT = "default"
    BIRTHDAY = "birthday"
    FOCUS_TIME = "focusTime"
    FROM_GMAIL = "fromGmail"
    OUT_OF_OFFICE = "outOfOffice"
    WORKING_LOCATION = "workingLocation"


class ResponseStatus(StrEnum):
    ACCEPTED = "accepted"
    DECLINED = "declined"
    TENTATIVE = "tentative"
    NEEDS_ACTION = "needsAction"


class EvidenceSource(StrEnum):
    CALENDAR = "calendar"
    GMAIL = "gmail"
    DRIVE = "drive"
    COLLABORATION = "collaboration"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True, slots=True)
class Attendee:
    email: str
    display_name: str | None = None
    response_status: ResponseStatus = ResponseStatus.NEEDS_ACTION
    is_self: bool = False


@dataclass(frozen=True, slots=True)
class CalendarEvent:
    event_id: str
    calendar_id: str
    title: str
    start_at: datetime
    end_at: datetime
    organizer_email: str
    source_url: str
    description: str = ""
    attendees: tuple[Attendee, ...] = ()
    status: EventStatus = EventStatus.CONFIRMED
    event_type: EventType = EventType.DEFAULT
    self_response_status: ResponseStatus = ResponseStatus.ACCEPTED
    is_all_day: bool = False
    visibility: str = "default"
    recurring_event_id: str | None = None
    original_start_at: datetime | None = None
    etag: str | None = None
    attachments: tuple[str, ...] = ()

    @property
    def instance_key(self) -> str:
        """Return a stable key for one occurrence of a recurring event."""

        occurrence = self.original_start_at or self.start_at
        return f"{self.calendar_id}:{self.event_id}:{occurrence.isoformat()}"


@dataclass(frozen=True, slots=True)
class EvidenceRecord:
    evidence_id: str
    source: EvidenceSource
    title: str
    excerpt: str
    occurred_at: datetime
    source_url: str
    revision: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class BriefingClaim:
    text: str
    evidence_ids: tuple[str, ...]
    confidence: Confidence


@dataclass(frozen=True, slots=True)
class MeetingBrief:
    event_id: str
    purpose: tuple[BriefingClaim, ...]
    history: tuple[BriefingClaim, ...]
    decisions: tuple[BriefingClaim, ...]
    open_questions: tuple[BriefingClaim, ...]
    commitments: tuple[BriefingClaim, ...]
    talking_points: tuple[BriefingClaim, ...]
    source_coverage: tuple[EvidenceSource, ...]
