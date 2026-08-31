from typing import Any

import pytest
from pydantic import ValidationError

from context_smuggler.config import Settings


def settings_from(values: dict[str, Any]) -> Settings:
    return Settings.model_validate(values)


def test_safe_local_defaults_select_mock_mode() -> None:
    settings = settings_from({})

    assert settings.app_env == "local"
    assert settings.mock_mode is True
    assert settings.mock_scenario == "apollo_launch_review"
    assert settings.briefing_lead_minutes == 45
    assert settings.freshness_lead_minutes == 10


def test_rejects_unknown_environment() -> None:
    with pytest.raises(ValidationError):
        settings_from({"APP_ENV": "demo"})


def test_rejects_freshness_check_before_generation() -> None:
    with pytest.raises(ValidationError, match="FRESHNESS_LEAD_MINUTES"):
        settings_from(
            {
                "BRIEFING_LEAD_MINUTES": 10,
                "FRESHNESS_LEAD_MINUTES": 45,
            }
        )


def test_live_mode_requires_all_auth_secrets() -> None:
    with pytest.raises(ValidationError, match="GOOGLE_OAUTH_CLIENT_ID"):
        settings_from({"MOCK_MODE": False})


def test_live_mode_requires_a_256_bit_urlsafe_token_key() -> None:
    with pytest.raises(ValidationError, match="exactly 32 bytes"):
        settings_from(
            {
                "MOCK_MODE": False,
                "GOOGLE_OAUTH_CLIENT_ID": "client",
                "GOOGLE_OAUTH_CLIENT_SECRET": "secret",
                "SESSION_SECRET": "session",
                "TOKEN_ENCRYPTION_KEY": "dG9vLXNob3J0",
            }
        )


def test_production_requires_secure_session_cookie() -> None:
    with pytest.raises(ValidationError, match="SESSION_COOKIE_SECURE"):
        settings_from(
            {
                "APP_ENV": "production",
                "MOCK_MODE": True,
                "SESSION_COOKIE_SECURE": False,
            }
        )


def test_oauth_redirect_defaults_to_the_application_callback() -> None:
    settings = settings_from({"BASE_URL": "http://localhost:8080"})

    assert settings.oauth_redirect_uri == "http://localhost:8080/auth/google/callback"


def test_slack_credentials_must_be_configured_as_a_pair() -> None:
    with pytest.raises(ValidationError, match="SLACK_CLIENT_ID and SLACK_CLIENT_SECRET"):
        settings_from({"SLACK_CLIENT_ID": "client-only"})


def test_slack_redirect_defaults_to_the_application_callback() -> None:
    settings = settings_from(
        {
            "BASE_URL": "https://context.example",
            "SLACK_CLIENT_ID": "slack-client",
            "SLACK_CLIENT_SECRET": "slack-secret",
        }
    )

    assert settings.slack_configured is True
    assert settings.slack_redirect_uri == "https://context.example/auth/slack/callback"
