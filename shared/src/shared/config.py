"""Application settings, read from environment variables (and from `.env` locally).

WHY one typed Settings class:
- every component reads config the same way (12-factor: config lives in the environment);
- values are validated when the app starts, so a typo or missing variable fails
  immediately with a clear error instead of breaking the first request that needs it.

Fields are added here only when a component actually uses them.
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # `.env` is read relative to the folder you start the app from (the repo root).
    # Real environment variables override `.env` values; unknown variables are ignored.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["local", "ci", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # No defaults on purpose: if these are missing, the app refuses to start.
    database_url: str
    redis_url: str


@lru_cache
def get_settings() -> Settings:
    """Build the settings once per process and reuse them (no re-reading .env on every call)."""
    return Settings()
