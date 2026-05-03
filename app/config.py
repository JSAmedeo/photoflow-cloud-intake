"""Application configuration.

This module intentionally keeps configuration small and environment-driven.
The upload directory and database URL are centralized here so local SQLite/file
storage can later be replaced with PostgreSQL and object storage cleanly.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "PhotoFlow Cloud Intake"
    environment: str = "local"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    default_venue_id: int = 1
    database_url: str = "sqlite:///./photoflow.db"
    upload_dir: Path = Path("uploads")
    lan_ip: str = ""
    api_key: str = Field(
        default="",
        validation_alias=AliasChoices("PHOTOFLOW_API_KEY", "API_KEY"),
        description="Optional shared staging key required by protected API routes when set.",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
