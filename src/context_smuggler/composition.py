"""Application composition root."""

import logging

from google.cloud import firestore

from context_smuggler.adapters.briefings_firestore import FirestoreBriefingRepository
from context_smuggler.adapters.calendar_google import GoogleCalendarAdapter
from context_smuggler.adapters.google_evidence import (
    GoogleDriveConnector,
    GoogleGmailConnector,
)
from context_smuggler.agent.readiness import check_gemini_readiness
from context_smuggler.agent.synthesis import (
    AdkGeminiSynthesizer,
    Synthesizer,
    UnavailableSynthesizer,
)
from context_smuggler.auth.oauth import GoogleOAuthClient
from context_smuggler.config import Settings
from context_smuggler.mock_workspace.providers import MockProviderSet, build_mock_providers
from context_smuggler.services.live_briefing import CalendarOnlySynthesizer
from context_smuggler.services.live_runtime import LiveRuntime

LOGGER = logging.getLogger(__name__)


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
    """Build the live Google Workspace runtime."""

    if settings.mock_mode:
        raise ValueError("Live runtime requires MOCK_MODE=false")
    assert settings.google_oauth_client_id is not None
    assert settings.google_oauth_client_secret is not None
    oauth = GoogleOAuthClient(
        client_id=settings.google_oauth_client_id.get_secret_value(),
        client_secret=settings.google_oauth_client_secret.get_secret_value(),
    )
    synthesizer: Synthesizer
    if settings.model_mode == "adk":
        readiness = check_gemini_readiness(settings)
        if readiness.ready:
            synthesizer = AdkGeminiSynthesizer(settings)
        else:
            LOGGER.warning(
                "gemini_readiness_failed issues=%s",
                ",".join(readiness.issues),
            )
            synthesizer = UnavailableSynthesizer()
    else:
        synthesizer = CalendarOnlySynthesizer()
    saved_briefings = (
        FirestoreBriefingRepository(firestore.AsyncClient(project=settings.google_cloud_project))
        if settings.firestore_briefings_enabled
        else None
    )
    return LiveRuntime(
        settings,
        oauth=oauth,
        calendar_factory=lambda access_token: GoogleCalendarAdapter(access_token),
        gmail_factory=lambda access_token: GoogleGmailConnector(access_token),
        drive_factory=lambda access_token: GoogleDriveConnector(access_token),
        synthesizer=synthesizer,
        saved_briefings=saved_briefings,
    )
