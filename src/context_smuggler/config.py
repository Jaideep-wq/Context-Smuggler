"""Validated application settings."""

from base64 import urlsafe_b64decode
from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, HttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration shared by local, test, and future deployed environments."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_env: Literal["local", "test", "staging", "production"] = Field(
        default="local", alias="APP_ENV"
    )
    mock_mode: bool = Field(default=True, alias="MOCK_MODE")
    model_mode: Literal["fake", "adk"] = Field(default="fake", alias="MODEL_MODE")
    base_url: HttpUrl = Field(
        default_factory=lambda: HttpUrl("http://127.0.0.1:8000"), alias="BASE_URL"
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO", alias="LOG_LEVEL"
    )
    mock_scenario: str = Field(default="apollo_launch_review", alias="MOCK_SCENARIO")
    calendar_lookahead_hours: int = Field(
        default=24, ge=1, le=168, alias="CALENDAR_LOOKAHEAD_HOURS"
    )
    briefing_lead_minutes: int = Field(default=45, ge=5, le=24 * 60, alias="BRIEFING_LEAD_MINUTES")
    freshness_lead_minutes: int = Field(default=10, ge=1, le=60, alias="FRESHNESS_LEAD_MINUTES")
    google_cloud_project: str | None = Field(default=None, alias="GOOGLE_CLOUD_PROJECT")
    firestore_briefings_enabled: bool = Field(default=False, alias="FIRESTORE_BRIEFINGS_ENABLED")
    scheduler_service_account_email: str | None = Field(
        default=None,
        pattern=r"^[^@\s]+@[^@\s]+\.gserviceaccount\.com$",
        alias="SCHEDULER_SERVICE_ACCOUNT_EMAIL",
    )
    scheduler_oidc_audience: str | None = Field(
        default=None, min_length=1, alias="SCHEDULER_OIDC_AUDIENCE"
    )
    google_cloud_location: str = Field(default="global", alias="GOOGLE_CLOUD_LOCATION")
    google_genai_use_vertexai: bool = Field(default=True, alias="GOOGLE_GENAI_USE_VERTEXAI")
    gemini_model: str = Field(default="gemini-3.5-flash", alias="GEMINI_MODEL")
    model_timeout_seconds: float = Field(
        default=90.0,
        ge=5.0,
        le=300.0,
        alias="MODEL_TIMEOUT_SECONDS",
    )
    google_oauth_client_id: SecretStr | None = Field(default=None, alias="GOOGLE_OAUTH_CLIENT_ID")
    google_oauth_client_secret: SecretStr | None = Field(
        default=None, alias="GOOGLE_OAUTH_CLIENT_SECRET"
    )
    google_oauth_redirect_uri: HttpUrl | None = Field(
        default=None, alias="GOOGLE_OAUTH_REDIRECT_URI"
    )
    slack_client_id: SecretStr | None = Field(default=None, alias="SLACK_CLIENT_ID")
    slack_client_secret: SecretStr | None = Field(default=None, alias="SLACK_CLIENT_SECRET")
    slack_oauth_redirect_uri: HttpUrl | None = Field(default=None, alias="SLACK_OAUTH_REDIRECT_URI")
    session_secret: SecretStr | None = Field(default=None, alias="SESSION_SECRET")
    session_cookie_secure: bool = Field(default=False, alias="SESSION_COOKIE_SECURE")
    token_encryption_key: SecretStr | None = Field(default=None, alias="TOKEN_ENCRYPTION_KEY")
    token_encryption_key_version: int = Field(default=1, ge=1, alias="TOKEN_ENCRYPTION_KEY_VERSION")

    @model_validator(mode="after")
    def validate_meeting_timing(self) -> Self:
        """Ensure the freshness check happens after initial generation."""

        if self.freshness_lead_minutes >= self.briefing_lead_minutes:
            raise ValueError("FRESHNESS_LEAD_MINUTES must be less than BRIEFING_LEAD_MINUTES")
        if self.model_mode == "adk" and not self.google_cloud_project:
            raise ValueError("GOOGLE_CLOUD_PROJECT is required when MODEL_MODE=adk")
        if self.model_mode == "adk" and not self.google_genai_use_vertexai:
            raise ValueError("MODEL_MODE=adk requires GOOGLE_GENAI_USE_VERTEXAI=true")
        if self.firestore_briefings_enabled and (self.mock_mode or not self.google_cloud_project):
            raise ValueError("Firestore briefings require live mode and GOOGLE_CLOUD_PROJECT")
        if (self.scheduler_service_account_email is None) != (self.scheduler_oidc_audience is None):
            raise ValueError("Set both scheduler identity settings together")
        if self.scheduler_service_account_email and not self.firestore_briefings_enabled:
            raise ValueError("Scheduled discovery requires FIRESTORE_BRIEFINGS_ENABLED=true")
        if not self.mock_mode:
            missing = [
                name
                for name, value in (
                    ("GOOGLE_OAUTH_CLIENT_ID", self.google_oauth_client_id),
                    ("GOOGLE_OAUTH_CLIENT_SECRET", self.google_oauth_client_secret),
                    ("SESSION_SECRET", self.session_secret),
                    ("TOKEN_ENCRYPTION_KEY", self.token_encryption_key),
                )
                if value is None or not value.get_secret_value()
            ]
            if missing:
                raise ValueError(f"Live mode requires: {', '.join(missing)}")
            assert self.token_encryption_key is not None
            try:
                key = urlsafe_b64decode(self.token_encryption_key.get_secret_value())
            except ValueError as error:
                raise ValueError("TOKEN_ENCRYPTION_KEY must be URL-safe base64") from error
            if len(key) != 32:
                raise ValueError("TOKEN_ENCRYPTION_KEY must decode to exactly 32 bytes")
        slack_client = bool(self.slack_client_id and self.slack_client_id.get_secret_value())
        slack_secret = bool(
            self.slack_client_secret and self.slack_client_secret.get_secret_value()
        )
        if slack_client != slack_secret:
            raise ValueError("SLACK_CLIENT_ID and SLACK_CLIENT_SECRET must be set together")
        if self.app_env in {"staging", "production"} and not self.session_cookie_secure:
            raise ValueError("SESSION_COOKIE_SECURE must be true outside local/test environments")
        return self

    @property
    def oauth_redirect_uri(self) -> str:
        if self.google_oauth_redirect_uri is not None:
            return str(self.google_oauth_redirect_uri)
        return f"{str(self.base_url).rstrip('/')}/auth/google/callback"

    @property
    def slack_redirect_uri(self) -> str:
        if self.slack_oauth_redirect_uri is not None:
            return str(self.slack_oauth_redirect_uri)
        return f"{str(self.base_url).rstrip('/')}/auth/slack/callback"

    @property
    def slack_configured(self) -> bool:
        return bool(
            self.slack_client_id
            and self.slack_client_id.get_secret_value()
            and self.slack_client_secret
            and self.slack_client_secret.get_secret_value()
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and validate settings once per application process."""

    return Settings()
