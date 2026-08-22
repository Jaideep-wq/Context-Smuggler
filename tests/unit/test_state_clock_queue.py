from datetime import UTC, datetime, timedelta

import pytest

from context_smuggler.domain.state import InvalidTransition, JobState, require_transition
from context_smuggler.mock_workspace.clock import FakeClock
from context_smuggler.mock_workspace.queue import FakeTaskQueue, ScheduledTask


def test_state_machine_allows_expected_path_and_rejects_invalid_jump() -> None:
    require_transition(JobState.DISCOVERED, JobState.SCHEDULED)
    require_transition(JobState.SCHEDULED, JobState.RETRIEVING)
    require_transition(JobState.RETRIEVING, JobState.SYNTHESIZING)
    require_transition(JobState.SYNTHESIZING, JobState.READY)

    with pytest.raises(InvalidTransition):
        require_transition(JobState.DISCOVERED, JobState.READY)


def test_fake_queue_is_idempotent_and_runs_only_due_tasks() -> None:
    now = datetime(2026, 8, 19, 8, tzinfo=UTC)
    clock = FakeClock(now)
    queue = FakeTaskQueue()
    task = ScheduledTask(task_id="stable-key", job_id="job-1", due_at=now + timedelta(minutes=5))

    assert queue.enqueue(task)
    assert not queue.enqueue(task)
    assert queue.pop_due(clock.now()) == ()
    clock.advance(timedelta(minutes=5))
    assert queue.pop_due(clock.now()) == (task,)
    assert len(queue) == 0
