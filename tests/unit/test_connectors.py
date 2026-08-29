import asyncio

import pytest

from context_smuggler.composition import build_providers
from context_smuggler.config import Settings
from context_smuggler.domain.connectors import (
    ConnectorConfigurationError,
    ConnectorRegistry,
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


def test_synthetic_registry_contains_core_sources_and_one_slack_connector() -> None:
    registry = build_synthetic_connector_registry(workspace())

    assert registry.sources == tuple(EvidenceSource)
    collaboration = [connector for connector in registry if connector.provider.is_collaboration]
    assert len(collaboration) == 1
    assert collaboration[0].provider is SourceProvider.SLACK


def test_registry_rejects_a_second_collaboration_connector() -> None:
    registry = build_synthetic_connector_registry(workspace())
    with pytest.raises(ConnectorConfigurationError, match="Only one collaboration"):
        ConnectorRegistry(
            (
                *registry.connectors,
                SyntheticEvidenceConnector(
                    workspace(),
                    EvidenceSource.COLLABORATION,
                    SourceProvider.NOTION,
                ),
            )
        )


def test_slack_connector_returns_bounded_provider_labeled_evidence() -> None:
    registry = build_synthetic_connector_registry(workspace())
    slack = next(connector for connector in registry if connector.provider is SourceProvider.SLACK)

    evidence = asyncio.run(slack.search(query="Apollo launch", limit=1))

    assert len(evidence) == 1
    assert evidence[0].source is EvidenceSource.COLLABORATION
    assert evidence[0].metadata["provider"] == "slack"
    assert evidence[0].source_url.startswith("https://synthetic-workspace.slack.com/")
