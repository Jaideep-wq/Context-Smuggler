"""Conflict-safe synthetic publisher for the managed Calendar block."""

from dataclasses import dataclass
from datetime import datetime

from context_smuggler.agent.schemas import MeetingBriefOutput
from context_smuggler.domain.calendar_block import (
    END_MARKER,
    START_MARKER,
    extract_managed_block,
    replace_managed_block,
)
from context_smuggler.domain.models import CalendarEvent
from context_smuggler.domain.records import PublicationStatus
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace


class PublicationConflict(RuntimeError):
    """Raised rather than overwriting a missing, malformed, or edited block."""


@dataclass(frozen=True, slots=True)
class PublicationResult:
    status: PublicationStatus
    description: str
    block: str


class ManagedBlockPublisher:
    def __init__(self, workspace: SyntheticWorkspace) -> None:
        self.workspace = workspace

    def publish(
        self,
        *,
        event: CalendarEvent,
        output: MeetingBriefOutput,
        briefing_url: str,
        generated_at: datetime,
        expected_previous_description: str | None,
    ) -> PublicationResult:
        current_block = extract_managed_block(event.description)
        if expected_previous_description is None and current_block is not None:
            raise PublicationConflict("An unmanaged Context Smuggler block already exists")
        if expected_previous_description is not None:
            expected_block = extract_managed_block(expected_previous_description)
            if current_block != expected_block:
                raise PublicationConflict("The managed Calendar block was changed outside the app")

        block = "\n".join(
            (
                START_MARKER,
                "Context Smuggler — meeting prep",
                output.short_summary,
                f"Private briefing: {briefing_url}",
                f"Updated: {generated_at.isoformat()}",
                END_MARKER,
            )
        )
        next_description = replace_managed_block(event.description, block)
        if next_description == event.description:
            return PublicationResult(PublicationStatus.UNCHANGED, event.description, block)
        updated = self.workspace.update_event_description(next_description)
        return PublicationResult(PublicationStatus.PUBLISHED, updated.description, block)
