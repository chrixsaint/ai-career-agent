"""Application configuration using pydantic-settings."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings loaded from environment and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    project_name: str = "AI Career Agent"
    environment: str = "development"
    database_url: str

    jooble_api_key: SecretStr | None = None
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    groq_api_key: str | None = Field(default=None, alias="GROQ_API_KEY")
    title_translation_backend: str = Field(
        default="none",
        alias="TITLE_TRANSLATION_BACKEND",
    )
    jooble_api_url: str = "https://jooble.org/api/"
    collection_http_timeout_seconds: float = 20.0


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings for dependency-safe reuse."""
    return Settings()
