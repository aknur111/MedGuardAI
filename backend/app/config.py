from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings, read from environment variables or a local .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MedGuard API"
    # No default on purpose: credentials never live in the source code.
    database_url: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
