"""Idempotent in-process queue with deterministic due-task ordering."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class ScheduledTask:
    task_id: str
    job_id: str
    due_at: datetime


class FakeTaskQueue:
    def __init__(self) -> None:
        self._tasks: dict[str, ScheduledTask] = {}

    def enqueue(self, task: ScheduledTask) -> bool:
        if task.task_id in self._tasks:
            return False
        self._tasks[task.task_id] = task
        return True

    def reschedule(self, task: ScheduledTask) -> bool:
        """Replace an existing pending task while preserving its stable identity."""

        if task.task_id not in self._tasks:
            return False
        self._tasks[task.task_id] = task
        return True

    def pop_due(self, now: datetime) -> tuple[ScheduledTask, ...]:
        due = sorted(
            (task for task in self._tasks.values() if task.due_at <= now),
            key=lambda task: (task.due_at, task.task_id),
        )
        for task in due:
            self._tasks.pop(task.task_id, None)
        return tuple(due)

    def next_due_at(self) -> datetime | None:
        if not self._tasks:
            return None
        return min(task.due_at for task in self._tasks.values())

    def __len__(self) -> int:
        return len(self._tasks)
