"""Privacy-safe local readiness checks for the Vertex AI Gemini path."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import google.auth
from google.auth.exceptions import DefaultCredentialsError

from context_smuggler.config import Settings

CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"


class CredentialsLookup(Protocol):
    def __call__(self, *, scopes: list[str]) -> tuple[object, str | None]: ...


@dataclass(frozen=True, slots=True)
class GeminiReadiness:
    ready: bool
    model_mode: str
    model: str
    location: str
    project_configured: bool
    adc_available: bool
    issues: tuple[str, ...]


def check_gemini_readiness(
    settings: Settings,
    *,
    credentials_lookup: CredentialsLookup | None = None,
) -> GeminiReadiness:
    """Check configuration and discover ADC without making a network request."""

    issues: list[str] = []
    if settings.model_mode != "adk":
        issues.append("MODEL_MODE must be set to adk")
    if not settings.google_cloud_project:
        issues.append("GOOGLE_CLOUD_PROJECT must be set")
    if not settings.google_genai_use_vertexai:
        issues.append("GOOGLE_GENAI_USE_VERTEXAI must be true")

    lookup = credentials_lookup or google.auth.default
    adc_available = False
    try:
        credentials, _ = lookup(scopes=[CLOUD_PLATFORM_SCOPE])
        adc_available = credentials is not None
    except DefaultCredentialsError:
        issues.append("Application Default Credentials were not found")

    return GeminiReadiness(
        ready=not issues and adc_available,
        model_mode=settings.model_mode,
        model=settings.gemini_model,
        location=settings.google_cloud_location,
        project_configured=bool(settings.google_cloud_project),
        adc_available=adc_available,
        issues=tuple(issues),
    )
