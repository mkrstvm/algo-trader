"""Settings, read from ALGO_TRADER_* environment variables (see infra/.env.example)."""

from functools import lru_cache
from typing import Literal

from pydantic import PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ALGO_TRADER_")

    database_url: PostgresDsn
    env: Literal["dev", "test", "prod"] = "dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
