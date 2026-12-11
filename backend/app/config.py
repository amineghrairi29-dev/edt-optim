"""Settings read from the environment, or from the repository's .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://edt:edt@localhost:5434/edt_optim"
    database_url_test: str = "postgresql+psycopg://edt:edt@localhost:5434/edt_optim_test"


@lru_cache
def get_settings() -> Settings:
    return Settings()
