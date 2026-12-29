"""Process settings from TOWN_* environment variables or the repository .env file."""

from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]
LOCAL = ROOT / ".local"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="TOWN_", extra="ignore", env_ignore_empty=True)

    database_url: str = Field(default="sqlite:///.local/test.db", repr=False)
    secrets_dir: Path | None = None
    redis_url: str = Field(default="", repr=False)
    amqp_url: str = Field(default="", repr=False)
    report_cache_seconds: int = Field(default=300, ge=1, le=3600)

    def model_post_init(self, __context) -> None:
        if self.secrets_dir:
            def read(name):
                value = (self.secrets_dir / name).read_text().strip()
                if not value:
                    raise RuntimeError(f"Empty Docker secret: {name}")
                return value

            self.database_url = f"postgresql+psycopg://town:{read('postgres')}@postgres:5432/town"
            self.redis_url = f"redis://:{read('redis')}@redis:6379/0"
            self.amqp_url = f"amqp://town:{read('amqp')}@rabbitmq:5672/"
            self.encryption_key = read("encryption")

    seed: int = 20261130
    day_minutes: float = Field(default=30.0, ge=1, le=240)
    # Legacy explicit override, also used by accelerated tests. Normal play uses day_minutes.
    tick_seconds: float | None = Field(default=None, ge=0.02, le=3600)
    stride_seconds: float = Field(default=0.5, ge=0.1, le=2)

    @property
    def effective_tick_seconds(self) -> float:
        from ..domain.balance import balance
        return self.tick_seconds if self.tick_seconds is not None else self.day_minutes * 60 / balance.time.ticks_per_day

    worker_mode: str = Field(
        default="embedded", pattern="^(embedded|external|off)$",
        validation_alias=AliasChoices("TOWN_WORKER_MODE", "TOWN_SIM_MODE", "worker_mode")
    )
    snapshot_every_ticks: int = Field(default=144, ge=6)
    fast_forward_max_days: int = Field(default=366, ge=1, le=3660)
    cookie_secure: bool = False
    session_hours: int = Field(default=168, ge=1, le=720)
    encryption_key: str = Field(default="", repr=False)
    heartbeat_timeout: float = Field(default=20, ge=2, le=300)
    command_timeout: float = Field(default=6, ge=0.5, le=60)
    # Per-player model calls.
    model_daily_calls: int = Field(default=30, ge=0, le=1000)
    model_min_interval: float = Field(default=10, ge=0, le=600)
    # Optional "town model" for system residents and the newspaper (same OpenAI-compatible form).
    town_model_base_url: str = ""
    town_model_key: str = Field(default="", repr=False)
    town_model_name: str = ""
    town_model_daily_calls: int = Field(default=40, ge=0, le=2000)
    allow_private_model_hosts: bool = False  # tests only; production keeps public HTTPS


settings = Settings()


def database_url() -> str:
    url = settings.database_url
    if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
        path = ROOT / url.removeprefix("sqlite:///")
        path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{path}"
    return url
