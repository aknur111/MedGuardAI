from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings, read from environment variables or a local .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MedGuard API"
    # Browser origins that may call the API, separated by commas (the web frontend).
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    # No default on purpose: credentials never live in the source code.
    database_url: str = ""
    jwt_secret: str = ""
    session_minutes: int = 30
    max_failed_logins: int = 5
    lock_minutes: int = 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
