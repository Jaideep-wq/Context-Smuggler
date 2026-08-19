"""Deterministic clock used by the autonomous synthetic workflow."""

from datetime import UTC, datetime, timedelta


class FakeClock:
    def __init__(self, now: datetime) -> None:
        if now.tzinfo is None:
            raise ValueError("FakeClock requires an aware datetime")
        self._now = now.astimezone(UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> datetime:
        if delta.total_seconds() < 0:
            raise ValueError("FakeClock cannot move backwards")
        self._now += delta
        return self._now

    def advance_to(self, target: datetime) -> datetime:
        target_utc = target.astimezone(UTC)
        if target_utc < self._now:
            return self._now
        self._now = target_utc
        return self._now
