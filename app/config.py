"""Application configuration.

This module intentionally keeps configuration small and environment-driven.
The upload directory and database URL are centralized here so local SQLite/file
storage can later be replaced with PostgreSQL and object storage cleanly.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "PhotoFlow Cloud Intake"
    database_url: str = "sqlite:///./photoflow.db"
    upload_dir: Path = Path("uploads")


@lru_cache
def get_settings() -> Settings:
    return Settings()
