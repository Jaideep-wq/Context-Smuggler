import asyncio
from datetime import timedelta

import pytest

from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.connectors import (
    ConnectorConfigurationError,
    ConnectorRegistry,
    EvidenceSearchRequest,
    SourceProvider,
)
from context_smuggler.domain.models import EvidenceSource
from context_smuggler.mock_workspace.connectors import (
    SyntheticEvidenceConnector,
    build_synthetic_connector_registry,
)
from context_smuggler.mock_workspace.scenario import SyntheticWorkspace


def workspace() -> SyntheticWorkspace:
    providers = build_providers(Settings.model_validate({"MOCK_MODE": True}))
    return SyntheticWorkspace.load(providers.manifest_path)


def test_synthetic_registry_contains_the_three_mvp_sources() -> None:
    registry = build_synthetic_connector_registry(workspace())

    assert registry.sources == (
        EvidenceSource.CALENDAR,
        EvidenceSource.GMAIL,
        EvidenceSource.DRIVE,
    )
    assert all(not connector.provider.is_collaboration for connector in registry)


def test_registry_rejects_a_second_collaboration_connector() -> None:
    with pytest.raises(ConnectorConfigurationError, match="Only one collaboration"):
        ConnectorRegistry(
            (
                SyntheticEvidenceConnector(
                    workspace(),
                    EvidenceSource.COLLABORATION,
                    SourceProvider.SLACK,
                ),
                SyntheticEvidenceConnector(
                    workspace(),
                    EvidenceSource.COLLABORATION,
                    SourceProvider.NOTION,
                ),
            )
        )


def test_slack_connector_returns_bounded_provider_labeled_evidence() -> None:
    slack = SyntheticEvidenceConnector(
        workspace(),
        EvidenceSource.COLLABORATION,
        SourceProvider.SLACK,
    )

    event = workspace().event
    evidence = asyncio.run(
        slack.search(
            request=EvidenceSearchRequest(
                terms=("apollo", "launch"),
                attendees=(),
                starts_after=event.start_at - timedelta(days=90),
                starts_before=event.start_at + timedelta(days=1),
            ),
            limit=1,
        )
    )

    assert len(evidence) == 1
    assert evidence[0].source is EvidenceSource.COLLABORATION
    assert evidence[0].metadata["provider"] == "slack"
    assert evidence[0].source_url.startswith("https://synthetic-workspace.slack.com/")
