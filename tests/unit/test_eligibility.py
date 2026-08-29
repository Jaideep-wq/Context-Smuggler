from dataclasses import replace
from datetime import timedelta

import pytest

from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.calendar_block import (
    END_MARKER,
    START_MARKER,
    replace_managed_block,
)
from context_smuggler.domain.eligibility import EligibilityReason, classify_event
from context_smuggler.domain.models import CalendarEvent, EventStatus, EventType, ResponseStatus
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace


def event() -> CalendarEvent:
    providers = build_providers(Settings.model_validate({"MOCK_MODE": True}))
    return SyntheticWorkspace.load(providers.manifest_path).event


def test_normal_meeting_is_eligible() -> None:
    assert classify_event(event()).reason is EligibilityReason.ELIGIBLE_MEETING


def test_contextual_lunch_and_learn_remains_eligible() -> None:
    candidate = replace(event(), title="Lunch and learn: Apollo rollout")

    assert classify_event(candidate).eligible


def test_daily_personal_session_is_a_strong_routine_skip() -> None:
    candidate = replace(
        event(),
        title="Daily goon sesh",
        description="",
        attendees=(),
        attachments=(),
        recurring_event_id="daily-personal-session",
    )

    decision = classify_event(candidate)

    assert not decision.eligible
    assert decision.reason is EligibilityReason.ROUTINE_EVENT


def _managed_description(user_text: str = "") -> str:
    block = "\n".join(
        (
            START_MARKER,
            "Context Smuggler — meeting prep",
            "Prepare for this meeting.",
            "Private briefing: https://example.test/briefing",
            END_MARKER,
        )
    )
    return replace_managed_block(user_text, block)


def test_managed_block_does_not_turn_renamed_routine_into_meeting() -> None:
    candidate = replace(
        event(),
        title="Daily workout",
        description=_managed_description(),
        attendees=(),
        attachments=(),
    )

    decision = classify_event(candidate)

    assert not decision.eligible
    assert decision.reason is EligibilityReason.ROUTINE_EVENT


def test_user_authored_meeting_signal_survives_managed_block_stripping() -> None:
    candidate = replace(
        event(),
        title="Daily workout",
        description=_managed_description("Client meeting agenda"),
        attendees=(),
        attachments=(),
    )

    assert classify_event(candidate).reason is EligibilityReason.ELIGIBLE_MEETING


@pytest.mark.parametrize(
    "title",
    ["Weekly coaching session", "Monthly customer session", "Daily team sesh"],
)
def test_generic_cadence_prefixed_sessions_brief_conservatively(title: str) -> None:
    candidate = replace(event(), title=title, description="", attendees=(), attachments=())

    decision = classify_event(candidate)

    assert decision.eligible
    assert decision.reason is EligibilityReason.ELIGIBLE_MEETING


@pytest.mark.parametrize("title", ["Daily goon sesh", "Weekly personal session"])
def test_explicit_personal_sessions_are_routine_skips(title: str) -> None:
    candidate = replace(event(), title=title, description="", attendees=(), attachments=())

    decision = classify_event(candidate)

    assert not decision.eligible
    assert decision.reason is EligibilityReason.ROUTINE_EVENT


def test_attendee_less_event_with_meeting_language_is_eligible() -> None:
    candidate = replace(
        event(),
        title="Baseframe meeting",
        description="",
        attendees=(),
        attachments=(),
    )

    decision = classify_event(candidate)

    assert decision.eligible
    assert decision.reason is EligibilityReason.ELIGIBLE_MEETING


@pytest.mark.parametrize("title", ["Daily Baseframe meeting", "Daily standup"])
def test_meeting_language_overrides_cadence(title: str) -> None:
    candidate = replace(event(), title=title, description="", attendees=(), attachments=())

    assert classify_event(candidate).reason is EligibilityReason.ELIGIBLE_MEETING


def test_other_attendee_overrides_routine_wording() -> None:
    candidate = replace(event(), title="Daily goon sesh", description="", attachments=())

    assert classify_event(candidate).reason is EligibilityReason.ELIGIBLE_MEETING


def test_ambiguous_attendee_less_event_briefs_conservatively() -> None:
    candidate = replace(event(), title="Baseframe", description="", attendees=(), attachments=())

    assert classify_event(candidate).reason is EligibilityReason.ELIGIBLE_MEETING


@pytest.mark.parametrize(
    ("candidate", "reason"),
    [
        (
            replace(event(), description="Do not prepare #nobrief"),
            EligibilityReason.EXPLICITLY_SKIPPED,
        ),
        (replace(event(), event_type=EventType.FOCUS_TIME), EligibilityReason.SYSTEM_EVENT),
        (replace(event(), is_all_day=True), EligibilityReason.ALL_DAY),
        (
            replace(event(), is_all_day=True, status=EventStatus.CANCELLED),
            EligibilityReason.ALL_DAY,
        ),
        (
            replace(
                event(),
                is_all_day=True,
                self_response_status=ResponseStatus.DECLINED,
            ),
            EligibilityReason.ALL_DAY,
        ),
        (
            replace(
                event(),
                title="Team lunch",
                description="",
                attendees=(),
                attachments=(),
            ),
            EligibilityReason.ROUTINE_EVENT,
        ),
        (
            replace(
                event(),
                title="Daily commute",
                description="",
                attendees=(),
                attachments=(),
            ),
            EligibilityReason.ROUTINE_EVENT,
        ),
    ],
)
def test_ineligible_events_are_skipped_deterministically(
    candidate: CalendarEvent, reason: EligibilityReason
) -> None:
    decision = classify_event(candidate)

    assert not decision.eligible
    assert decision.reason is reason


@pytest.mark.parametrize(
    ("candidate", "reason"),
    [
        (replace(event(), status=EventStatus.CANCELLED), EligibilityReason.CANCELLED),
        (
            replace(event(), self_response_status=ResponseStatus.DECLINED),
            EligibilityReason.DECLINED,
        ),
    ],
)
def test_cancelled_and_declined_events_get_private_briefings_without_publication(
    candidate: CalendarEvent, reason: EligibilityReason
) -> None:
    decision = classify_event(candidate)

    assert decision.eligible
    assert decision.reason is reason
    assert not decision.calendar_publishable


@pytest.mark.parametrize(
    "candidate",
    [
        replace(event(), attendees=()),
        replace(event(), title="Meeting", description=""),
    ],
)
def test_attendee_and_context_absence_do_not_skip_retrieval(candidate: CalendarEvent) -> None:
    decision = classify_event(candidate)

    assert decision.eligible
    assert decision.calendar_publishable


@pytest.mark.parametrize(
    ("status", "response", "reason"),
    [
        (EventStatus.CANCELLED, ResponseStatus.ACCEPTED, EligibilityReason.CANCELLED),
        (EventStatus.CONFIRMED, ResponseStatus.DECLINED, EligibilityReason.DECLINED),
    ],
)
def test_cancelled_or_declined_status_wins_over_routine_classification(
    status: EventStatus,
    response: ResponseStatus,
    reason: EligibilityReason,
) -> None:
    candidate = replace(
        event(),
        title="Daily goon sesh",
        description="",
        attendees=(),
        attachments=(),
        status=status,
        self_response_status=response,
    )

    decision = classify_event(candidate)

    assert decision.eligible
    assert decision.reason is reason
    assert not decision.calendar_publishable


def test_last_minute_meeting_remains_eligible() -> None:
    candidate = replace(
        event(),
        start_at=event().start_at - timedelta(minutes=40),
        end_at=event().end_at - timedelta(minutes=40),
    )

    assert classify_event(candidate).eligible
