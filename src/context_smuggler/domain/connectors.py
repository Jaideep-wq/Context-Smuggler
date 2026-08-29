"""Provider-neutral evidence connector contracts and registry rules."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from context_smuggler.domain.models import EvidenceRecord, EvidenceSource


class SourceProvider(StrEnum):
    CALENDAR = "calendar"
    GMAIL = "gmail"
    DRIVE = "drive"
    SLACK = "slack"
    NOTION = "notion"

    @property
    def is_collaboration(self) -> bool:
        return self in {SourceProvider.SLACK, SourceProvider.NOTION}


class SourceUnavailable(RuntimeError):
    def __init__(self, source: EvidenceSource, provider: SourceProvider) -> None:
        super().__init__(f"{provider.value} source is unavailable")
        self.source = source
        self.provider = provider


class EvidenceConnector(Protocol):
    @property
    def source(self) -> EvidenceSource:
        """Return the normalized evidence source owned by this connector."""

    @property
    def provider(self) -> SourceProvider:
        """Return the concrete provider used for this connector."""

    async def search(self, *, query: str, limit: int) -> Sequence[EvidenceRecord]:
        """Return a bounded set of evidence visible to the connected user."""


class ConnectorConfigurationError(ValueError):
    """Raised when an unsafe or ambiguous connector set is configured."""


@dataclass(frozen=True, slots=True)
class ConnectorRegistry:
    connectors: tuple[EvidenceConnector, ...]

    def __post_init__(self) -> None:
        collaboration = [
            connector for connector in self.connectors if connector.provider.is_collaboration
        ]
        if len(collaboration) > 1:
            raise ConnectorConfigurationError(
                "Only one collaboration connector may be enabled for the MVP"
            )
        sources = [connector.source for connector in self.connectors]
        if len(sources) != len(set(sources)):
            raise ConnectorConfigurationError("Each evidence source may have one connector")
        providers = [connector.provider for connector in self.connectors]
        if len(providers) != len(set(providers)):
            raise ConnectorConfigurationError("Each provider may be configured once")

    @property
    def sources(self) -> tuple[EvidenceSource, ...]:
        return tuple(connector.source for connector in self.connectors)

    def __iter__(self) -> Iterator[EvidenceConnector]:
        return iter(self.connectors)
