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
    # Local language model (MED-28). The API keeps working without it (FR-18 fallback).
    # Only local hosts are called (NFR-08); this adds others, comma-separated.
    ollama_allowed_hosts: str = ""
    ollama_url: str = "http://127.0.0.1:11434"
    llm_model: str = "qwen3.5:4b"
    llm_timeout_seconds: float = 120.0
    embed_model: str = "bge-m3"
    # Explanations of alerts written by the model (MED-33). Off by default: in the team
    # review 17 of 88 shown sentences were unsupported (FR-32 target 5 %), so the doctor
    # sees the rule text unless GENERATED_EXPLANATIONS=true.
    generated_explanations: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
