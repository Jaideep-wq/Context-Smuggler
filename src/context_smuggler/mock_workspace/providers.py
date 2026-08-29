"""Composition metadata for the synthetic workspace.

The provider-shaped workspace stays local and credential-free for demonstrations and tests.
"""

from dataclasses import dataclass
from pathlib import Path

from context_smuggler.config import Settings


@dataclass(frozen=True, slots=True)
class MockProviderSet:
    scenario_name: str
    manifest_path: Path
    calendar_provider: str = "synthetic-calendar"
    gmail_provider: str = "synthetic-gmail"
    drive_provider: str = "synthetic-drive"
    collaboration_provider: str = "synthetic-slack"


def build_mock_providers(settings: Settings) -> MockProviderSet:
    """Locate the selected checked-in synthetic scenario."""

    repository_root = Path(__file__).resolve().parents[3]
    manifest_path = (
        repository_root / "mock_workspace" / "scenarios" / settings.mock_scenario / "manifest.json"
    )
    if not manifest_path.is_file():
        raise ValueError(f"Unknown mock scenario: {settings.mock_scenario}")

    return MockProviderSet(
        scenario_name=settings.mock_scenario,
        manifest_path=manifest_path,
    )
