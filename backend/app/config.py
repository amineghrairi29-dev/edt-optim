"""Settings read from the environment, or from the repository's .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://edt:edt@localhost:5434/edt_optim"
    database_url_test: str = "postgresql+psycopg://edt:edt@localhost:5434/edt_optim_test"
    redis_url: str = "redis://localhost:6379/0"
    redis_url_test: str = "redis://localhost:6379/15"

    solver_num_workers: int = 8  # CP-SAT threads per solve
    worker_concurrency: int = 1  # parallel solves (prefork pool only)
    solve_max_time_limit_s: int = 600
    snapshot_interval_s: float = 0.5  # at most 2 progress events with assignments per second
    # A run still "running" after time_limit + this margin is marked failed (reaper); the
    # Celery hard time limit is time_limit + this margin too (prefork pool only).
    stale_margin_s: int = 120


@lru_cache
def get_settings() -> Settings:
    return Settings()
