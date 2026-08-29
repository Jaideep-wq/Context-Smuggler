"""Provider-neutral connector wrappers for the synthetic workspace."""

from dataclasses import dataclass

from context_smuggler.domain.connectors import (
    ConnectorRegistry,
    EvidenceConnector,
    SourceProvider,
)
from context_smuggler.domain.models import EvidenceRecord, EvidenceSource
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace


@dataclass(frozen=True, slots=True)
class SyntheticEvidenceConnector:
    workspace: SyntheticWorkspace
    source: EvidenceSource
    provider: SourceProvider

    async def search(self, *, query: str, limit: int) -> tuple[EvidenceRecord, ...]:
        return await self.workspace.search_source(
            source=self.source,
            provider=self.provider,
            query=query,
            limit=limit,
        )


def build_synthetic_connector_registry(workspace: SyntheticWorkspace) -> ConnectorRegistry:
    """Build all core connectors plus the scenario's one collaboration connector."""

    connectors: tuple[EvidenceConnector, ...] = (
        SyntheticEvidenceConnector(workspace, EvidenceSource.CALENDAR, SourceProvider.CALENDAR),
        SyntheticEvidenceConnector(workspace, EvidenceSource.GMAIL, SourceProvider.GMAIL),
        SyntheticEvidenceConnector(workspace, EvidenceSource.DRIVE, SourceProvider.DRIVE),
        SyntheticEvidenceConnector(
            workspace,
            EvidenceSource.COLLABORATION,
            workspace.collaboration_provider,
        ),
    )
    return ConnectorRegistry(connectors)
