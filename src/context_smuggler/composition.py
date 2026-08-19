"""Application composition root."""

from context_smuggler.config import Settings
from context_smuggler.mock_workspace.providers import MockProviderSet, build_mock_providers


class LiveProvidersNotConfigured(RuntimeError):
    """Raised when live mode is selected before its milestone is implemented."""


def build_providers(settings: Settings) -> MockProviderSet:
    """Choose providers once, outside domain and route code."""

    if settings.mock_mode:
        return build_mock_providers(settings)

    raise LiveProvidersNotConfigured(
        "Live providers are introduced in Milestones 3 and 4. Set MOCK_MODE=true."
    )
