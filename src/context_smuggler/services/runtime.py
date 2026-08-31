"""Composition and demo controls for the complete synthetic flow."""

from __future__ import annotations

import secrets

from context_smuggler.agent.synthesis import AdkGeminiSynthesizer, FakeSynthesizer
from context_smuggler.config import Settings
from context_smuggler.domain.models import EvidenceSource
from context_smuggler.domain.records import BriefingRecord, JobTrigger
from context_smuggler.mock_workspace.clock import FakeClock
from context_smuggler.mock_workspace.connectors import build_synthetic_connector_registry
from context_smuggler.mock_workspace.providers import MockProviderSet
from context_smuggler.mock_workspace.queue import FakeTaskQueue
from context_smuggler.mock_workspace.repository import InMemoryRepository
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace
from context_smuggler.services.workflow import BriefingWorkflow


class DemoRuntime:
    owner_id = "synthetic-user"

    def __init__(self, settings: Settings, providers: MockProviderSet) -> None:
        self.settings = settings
        self.providers = providers
        self.csrf_token = secrets.token_urlsafe(24)
        self._reset_components()

    def _reset_components(self) -> None:
        self.workspace = SyntheticWorkspace.load(self.providers.manifest_path)
        self.connectors = build_synthetic_connector_registry(self.workspace)
        self.clock = FakeClock(self.workspace.now)
        self.queue = FakeTaskQueue()
        self.repository = InMemoryRepository()
        synthesizer = (
            AdkGeminiSynthesizer(self.settings)
            if self.settings.model_mode == "adk"
            else FakeSynthesizer()
        )
        self.workflow = BriefingWorkflow(
            owner_id=self.owner_id,
            base_url=str(self.settings.base_url),
            briefing_lead_minutes=self.settings.briefing_lead_minutes,
            lookahead_hours=self.settings.calendar_lookahead_hours,
            workspace=self.workspace,
            connectors=self.connectors,
            clock=self.clock,
            queue=self.queue,
            repository=self.repository,
            synthesizer=synthesizer,
        )

    def reset(self) -> None:
        self._reset_components()

    async def run_autonomous_cycle(self) -> BriefingRecord | None:
        await self.workflow.reconcile()
        next_due = self.queue.next_due_at()
        if next_due is not None:
            self.clock.advance_to(next_due)
            self.workspace.now = self.clock.now()
        results = await self.workflow.run_due()
        return results[-1] if results else self.current_briefing()

    async def manual_refresh(self) -> BriefingRecord | None:
        self.workspace.now = self.clock.now()
        return await self.workflow.refresh(
            event=self.workspace.event,
            trigger=JobTrigger.MANUAL_REFRESH,
        )

    async def simulate_source_change(self) -> BriefingRecord | None:
        self.workspace.now = self.clock.now()
        self.workspace.simulate_drive_revision()
        return await self.workflow.refresh(
            event=self.workspace.event,
            trigger=JobTrigger.SOURCE_CHANGE,
        )

    async def simulate_gmail_outage(self) -> BriefingRecord | None:
        self.workspace.set_source_failure(EvidenceSource.GMAIL, True)
        return await self.workflow.refresh(
            event=self.workspace.event,
            trigger=JobTrigger.SOURCE_CHANGE,
        )

    def current_briefing(self) -> BriefingRecord | None:
        return self.repository.current_briefing(self.workspace.event.instance_key)
