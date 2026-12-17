"""Settings, read from ALGO_TRADER_* environment variables (see infra/.env.example)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ALGO_TRADER_")

    database_url: PostgresDsn
    env: Literal["dev", "test", "prod"] = "dev"
    # The 16:30 IST market refresh job. Tests turn it off.
    scheduler_enabled: bool = True
    # Day trader (M5): the vendored India Day Trader pack, and the workspace its scripts write
    # (trader-in/). Both relative to the api's working directory unless absolute.
    daytrader_pack_dir: Path = Path("vendor/india_day_trader")
    daytrader_dir: Path = Path(".daytrader")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
