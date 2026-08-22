"""Validated application settings."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, HttpUrl, model_validator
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
    google_cloud_location: str = Field(default="global", alias="GOOGLE_CLOUD_LOCATION")
    google_genai_use_vertexai: bool = Field(default=True, alias="GOOGLE_GENAI_USE_VERTEXAI")
    gemini_model: str = Field(default="gemini-3.5-flash", alias="GEMINI_MODEL")

    @model_validator(mode="after")
    def validate_meeting_timing(self) -> Self:
        """Ensure the freshness check happens after initial generation."""

        if self.freshness_lead_minutes >= self.briefing_lead_minutes:
            raise ValueError("FRESHNESS_LEAD_MINUTES must be less than BRIEFING_LEAD_MINUTES")
        if self.model_mode == "adk" and not self.google_cloud_project:
            raise ValueError("GOOGLE_CLOUD_PROJECT is required when MODEL_MODE=adk")
        if self.model_mode == "adk" and not self.google_genai_use_vertexai:
            raise ValueError("MODEL_MODE=adk requires GOOGLE_GENAI_USE_VERTEXAI=true")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and validate settings once per application process."""

    return Settings()
