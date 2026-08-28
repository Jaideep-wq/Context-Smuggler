"""Ports implemented by synthetic and future Google adapters."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from context_smuggler.domain.models import CalendarEvent, EvidenceRecord


class CalendarReader(Protocol):
    async def list_events(
        self, *, starts_after: datetime, starts_before: datetime
    ) -> Sequence[CalendarEvent]:
        """Return events visible to the connected user in the requested window."""


class CalendarGateway(CalendarReader, Protocol):
    async def get_event(self, event_id: str) -> CalendarEvent:
        """Return one event visible to the connected user."""

    async def list_history(
        self,
        event: CalendarEvent,
        *,
        limit: int,
    ) -> Sequence[CalendarEvent]:
        """Return prior visible instances or closely matching events."""


class EvidenceSearcher(Protocol):
    async def search(self, *, query: str, limit: int) -> Sequence[EvidenceRecord]:
        """Return a bounded set of provider-authorized evidence candidates."""


class Clock(Protocol):
    def now(self) -> datetime:
        """Return an aware UTC timestamp."""
