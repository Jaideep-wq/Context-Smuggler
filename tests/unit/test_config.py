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
