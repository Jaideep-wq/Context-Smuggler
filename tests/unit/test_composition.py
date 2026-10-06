from pathlib import Path

import pytest

from context_smuggler.agent.readiness import GeminiReadiness
from context_smuggler.agent.synthesis import AdkGeminiSynthesizer, UnavailableSynthesizer
from context_smuggler.composition import build_live_runtime, build_providers
from context_smuggler.config import Settings
from context_smuggler.services.live_runtime import LiveRuntime


def test_mock_mode_resolves_checked_in_scenario() -> None:
    providers = build_providers(Settings.model_validate({"MOCK_MODE": True}))

    assert providers.scenario_name == "apollo_launch_review"
    assert providers.manifest_path.is_file()
    assert providers.manifest_path.name == "manifest.json"


def test_unknown_mock_scenario_fails_at_composition() -> None:
    settings = Settings.model_validate({"MOCK_MODE": True, "MOCK_SCENARIO": "missing_scenario"})

    with pytest.raises(ValueError, match="Unknown mock scenario"):
        build_providers(settings)


def test_live_mode_builds_without_contacting_google() -> None:
    settings = Settings.model_validate(
        {
            "MOCK_MODE": False,
            "GOOGLE_OAUTH_CLIENT_ID": "test-client",
            "GOOGLE_OAUTH_CLIENT_SECRET": "test-secret",
            "SESSION_SECRET": "test-session-secret",
            "TOKEN_ENCRYPTION_KEY": "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
        }
    )

    runtime = build_live_runtime(settings)

    assert isinstance(runtime, LiveRuntime)


def test_live_adk_mode_uses_fast_fallback_when_adc_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings.model_validate(
        {
            "MOCK_MODE": False,
            "MODEL_MODE": "adk",
            "GOOGLE_CLOUD_PROJECT": "synthetic-project",
            "GOOGLE_OAUTH_CLIENT_ID": "test-client",
            "GOOGLE_OAUTH_CLIENT_SECRET": "test-secret",
            "SESSION_SECRET": "test-session-secret",
            "TOKEN_ENCRYPTION_KEY": "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
        }
    )
    monkeypatch.setattr(
        "context_smuggler.composition.check_gemini_readiness",
        lambda configured: GeminiReadiness(
            ready=False,
            model_mode=configured.model_mode,
            model=configured.gemini_model,
            location=configured.google_cloud_location,
            project_configured=True,
            adc_available=False,
            issues=("Application Default Credentials were not found",),
        ),
    )

    runtime = build_live_runtime(settings)

    assert isinstance(runtime.synthesizer, UnavailableSynthesizer)


def test_live_adk_mode_builds_gemini_when_adc_is_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings.model_validate(
        {
            "MOCK_MODE": False,
            "MODEL_MODE": "adk",
            "GOOGLE_CLOUD_PROJECT": "synthetic-project",
            "GOOGLE_OAUTH_CLIENT_ID": "test-client",
            "GOOGLE_OAUTH_CLIENT_SECRET": "test-secret",
            "SESSION_SECRET": "test-session-secret",
            "TOKEN_ENCRYPTION_KEY": "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
        }
    )
    monkeypatch.setattr(
        "context_smuggler.composition.check_gemini_readiness",
        lambda configured: GeminiReadiness(
            ready=True,
            model_mode=configured.model_mode,
            model=configured.gemini_model,
            location=configured.google_cloud_location,
            project_configured=True,
            adc_available=True,
            issues=(),
        ),
    )

    runtime = build_live_runtime(settings)

    assert isinstance(runtime.synthesizer, AdkGeminiSynthesizer)


def test_manifest_stays_inside_repository() -> None:
    providers = build_providers(Settings.model_validate({"MOCK_MODE": True}))
    repository_root = Path(__file__).resolve().parents[2]

    assert providers.manifest_path.is_relative_to(repository_root)
