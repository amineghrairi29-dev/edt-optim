"""Settings read from the environment, or from the repository's .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://edt:edt@127.0.0.1:5434/edt_optim"
    database_url_test: str = "postgresql+psycopg://edt:edt@127.0.0.1:5434/edt_optim_test"
    redis_url: str = "redis://127.0.0.1:6379/0"
    redis_url_test: str = "redis://127.0.0.1:6379/15"

    solver_num_workers: int = 8  # CP-SAT threads per solve
    worker_concurrency: int = 1  # parallel solves (prefork pool only)
    solve_max_time_limit_s: int = 600
    # Durations offered by the "Générer" screen (seconds), by instance size: from
    # solve_large_sessions sessions a week on, the large ones (docs/decisions.md).
    solve_large_sessions: int = 500
    solve_durations_small: tuple[int, int, int] = (30, 60, 120)
    solve_default_small: int = 60
    solve_durations_large: tuple[int, int, int] = (60, 300, 600)
    solve_default_large: int = 300
    snapshot_interval_s: float = 0.5  # at most 2 progress events with assignments per second
    # A run still "running" after time_limit + this margin is marked failed (reaper); the
    # Celery hard time limit is time_limit + this margin too (prefork pool only).
    stale_margin_s: int = 120
    # Scenarios: a relative difference with the control below it is "not significant" (two
    # identical runs differ by 2 to 3 %; docs/decisions.md, phase D).
    scenario_noise_threshold: float = Field(default=0.03, ge=0, le=1)
    # Natural-language constraints (phase D, item 2; docs/decisions.md). A local Ollama when
    # its URL is set; Groq when its key is set and an establishment allows it. Journal rows
    # older than nlp_journal_days are purged.
    nlp_ollama_url: str = ""
    nlp_ollama_model: str = "qwen3.5:4b"
    groq_api_key: SecretStr = SecretStr("")
    nlp_groq_model: str = "openai/gpt-oss-20b"
    nlp_journal_days: int = Field(default=180, ge=1)
    # Interactive API documentation (/docs, /redoc, /openapi.json). Off in production: the
    # schema maps every route for whoever looks.
    api_docs: bool = True

    # --- authentication (step 9) ---
    # Secure cookies need HTTPS; browsers also accept them on http://localhost and
    # http://127.0.0.1 (development, end-to-end tests). Off only for a plain-HTTP host.
    cookie_secure: bool = True
    session_idle_days: int = 7  # sliding: a session unused this long expires
    session_max_days: int = 30  # absolute cap, however active the session
    invite_valid_days: int = 7
    reset_valid_hours: int = 24
    allow_signup: bool = False  # public sign-up (no establishment until invited)
    # Failed logins per (email, IP) and per IP within the window, then 429.
    login_max_failures: int = 5
    login_max_failures_per_ip: int = 30
    login_window_s: int = 900
    # Argon2id parameters (argon2-cffi defaults, RFC 9106 low-memory profile). Tests lower
    # them: hashing then takes a millisecond instead of ~50 ms.
    argon2_time_cost: int = 3
    argon2_memory_kib: int = 65536
    argon2_parallelism: int = 4
    # Where the web app is served: the public links and their QR codes point there.
    public_base_url: str = "http://localhost:3000"
    # Public timetable pages, per IP and per minute (pages, calendars and 304s alike). Wide
    # on purpose: a whole campus may come out of one IP (Wi-Fi, NAT), hundreds of students
    # in the minute after a publication. It stops a looping robot, not a class.
    public_requests_per_ip: int = 3000
    public_window_s: int = 60
    # Origins allowed on state-changing requests from browsers that send no Sec-Fetch-Site
    # header (modern browsers send it, and only same-origin requests are accepted then).
    trusted_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3100",
    ]

    @model_validator(mode="after")
    def _check_durations(self) -> Settings:
        for durations, default in (
            (self.solve_durations_small, self.solve_default_small),
            (self.solve_durations_large, self.solve_default_large),
        ):
            if default not in durations:
                raise ValueError(f"default duration {default} not in {durations}")
            if not 1 <= min(durations) <= max(durations) <= self.solve_max_time_limit_s:
                raise ValueError(f"durations {durations} outside 1..solve_max_time_limit_s")
        return self

    def solve_durations(self, sessions: int) -> tuple[tuple[int, int, int], int]:
        """The durations offered for an instance of ``sessions`` sessions, and the default."""
        if sessions >= self.solve_large_sessions:
            return self.solve_durations_large, self.solve_default_large
        return self.solve_durations_small, self.solve_default_small


@lru_cache
def get_settings() -> Settings:
    return Settings()
