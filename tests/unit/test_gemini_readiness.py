from google.auth.exceptions import DefaultCredentialsError

from context_smuggler.agent.readiness import check_gemini_readiness
from context_smuggler.config import Settings


def test_readiness_reports_missing_model_configuration_and_adc() -> None:
    def missing_credentials(*, scopes: list[str]) -> tuple[object, str | None]:
        del scopes
        raise DefaultCredentialsError("not configured")  # type: ignore[no-untyped-call]

    readiness = check_gemini_readiness(
        Settings.model_validate({}),
        credentials_lookup=missing_credentials,
    )

    assert readiness.ready is False
    assert readiness.project_configured is False
    assert readiness.adc_available is False
    assert "MODEL_MODE must be set to adk" in readiness.issues
    assert "GOOGLE_CLOUD_PROJECT must be set" in readiness.issues
    assert "Application Default Credentials were not found" in readiness.issues


def test_readiness_accepts_vertex_configuration_with_adc() -> None:
    requested_scopes: list[str] = []

    def credentials(*, scopes: list[str]) -> tuple[object, str | None]:
        requested_scopes.extend(scopes)
        return object(), "adc-project"

    readiness = check_gemini_readiness(
        Settings.model_validate(
            {
                "MODEL_MODE": "adk",
                "GOOGLE_CLOUD_PROJECT": "synthetic-project",
            }
        ),
        credentials_lookup=credentials,
    )

    assert readiness.ready is True
    assert readiness.adc_available is True
    assert requested_scopes == ["https://www.googleapis.com/auth/cloud-platform"]
