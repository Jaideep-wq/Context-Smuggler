"""Application composition root."""

from context_smuggler.adapters.calendar_google import GoogleCalendarAdapter
from context_smuggler.auth.oauth import GoogleOAuthClient
from context_smuggler.config import Settings
from context_smuggler.mock_workspace.providers import MockProviderSet, build_mock_providers
from context_smuggler.services.live_runtime import LiveRuntime


class LiveProvidersNotConfigured(RuntimeError):
    """Raised when live mode is selected before its milestone is implemented."""


def build_providers(settings: Settings) -> MockProviderSet:
    """Choose providers once, outside domain and route code."""

    if settings.mock_mode:
        return build_mock_providers(settings)

    raise LiveProvidersNotConfigured(
        "Live providers are introduced in Milestones 3 and 4. Set MOCK_MODE=true."
    )


def build_live_runtime(settings: Settings) -> LiveRuntime:
    """Build the live Calendar-only runtime from validated secret settings."""

    if settings.mock_mode:
        raise ValueError("Live runtime requires MOCK_MODE=false")
    assert settings.google_oauth_client_id is not None
    assert settings.google_oauth_client_secret is not None
    oauth = GoogleOAuthClient(
        client_id=settings.google_oauth_client_id.get_secret_value(),
        client_secret=settings.google_oauth_client_secret.get_secret_value(),
    )
    return LiveRuntime(
        settings,
        oauth=oauth,
        calendar_factory=lambda access_token: GoogleCalendarAdapter(access_token),
    )
