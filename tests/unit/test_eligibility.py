from dataclasses import replace
from datetime import timedelta

import pytest

from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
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
        (replace(event(), title="Team lunch"), EligibilityReason.ROUTINE_EVENT),
        (replace(event(), title="Daily commute"), EligibilityReason.ROUTINE_EVENT),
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


def test_last_minute_meeting_remains_eligible() -> None:
    candidate = replace(
        event(),
        start_at=event().start_at - timedelta(minutes=40),
        end_at=event().end_at - timedelta(minutes=40),
    )

    assert classify_event(candidate).eligible
