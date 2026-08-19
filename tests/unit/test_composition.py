from pathlib import Path

import pytest

from context_smuggler.composition import LiveProvidersNotConfigured, build_providers
from context_smuggler.config import Settings


def test_mock_mode_resolves_checked_in_scenario() -> None:
    providers = build_providers(Settings.model_validate({"MOCK_MODE": True}))

    assert providers.scenario_name == "apollo_launch_review"
    assert providers.manifest_path.is_file()
    assert providers.manifest_path.name == "manifest.json"


def test_unknown_mock_scenario_fails_at_composition() -> None:
    settings = Settings.model_validate({"MOCK_MODE": True, "MOCK_SCENARIO": "missing_scenario"})

    with pytest.raises(ValueError, match="Unknown mock scenario"):
        build_providers(settings)


def test_live_mode_is_an_explicit_future_boundary() -> None:
    settings = Settings.model_validate({"MOCK_MODE": False})

    with pytest.raises(LiveProvidersNotConfigured, match="Milestones 3 and 4"):
        build_providers(settings)


def test_manifest_stays_inside_repository() -> None:
    providers = build_providers(Settings.model_validate({"MOCK_MODE": True}))
    repository_root = Path(__file__).resolve().parents[2]

    assert providers.manifest_path.is_relative_to(repository_root)
