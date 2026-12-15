"""Process settings from TOWN_* environment variables or the repository .env file."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]
LOCAL = ROOT / ".local"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="TOWN_", extra="ignore")

    database_url: str = "sqlite:///.local/town-v3.db"  # v2 used town.db; keep it untouched
    seed: int = 20261130
    day_minutes: float = Field(default=30.0, ge=1, le=240)
    # Legacy explicit override, also used by accelerated tests. Normal play uses day_minutes.
    tick_seconds: float | None = Field(default=None, ge=0.02, le=3600)
    stride_seconds: float = Field(default=0.5, ge=0.1, le=2)

    @property
    def effective_tick_seconds(self) -> float:
        from ..kernel.balance import balance
        return self.tick_seconds if self.tick_seconds is not None else self.day_minutes * 60 / balance.time.ticks_per_day

    sim_mode: str = Field(default="embedded", pattern="^(embedded|external|off)$")
    snapshot_every_ticks: int = Field(default=144, ge=6)
    fast_forward_max_days: int = Field(default=366, ge=1, le=3660)
    cookie_secure: bool = False
    session_hours: int = Field(default=168, ge=1, le=720)
    encryption_key: str = ""
    heartbeat_timeout: float = Field(default=20, ge=2, le=300)
    command_timeout: float = Field(default=6, ge=0.5, le=60)
    # Per-player model calls.
    model_daily_calls: int = Field(default=30, ge=0, le=1000)
    model_min_interval: float = Field(default=10, ge=0, le=600)
    # Optional "town model" for system residents and the newspaper (same OpenAI-compatible form).
    town_model_base_url: str = ""
    town_model_key: str = ""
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
