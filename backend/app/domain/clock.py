"""Game clock derived only from the tick counter."""

from __future__ import annotations

from .balance import balance

SEASONS = ("spring", "summer", "autumn", "winter")
SEASON_NAMES = {"spring": "春", "summer": "夏", "autumn": "秋", "winter": "冬"}
WEATHER_NAMES = {"sunny": "晴", "cloudy": "多云", "rain": "小雨", "storm": "暴雨", "fog": "大雾"}

T = balance.time


def minute_of_day(tick: int) -> int:
    return (T.start_minute + tick * T.minutes_per_tick) % 1440


def hour(tick: int) -> float:
    return minute_of_day(tick) / 60


def day(tick: int) -> int:
    """Day number starting at 1; a new day begins at midnight."""
    return (T.start_minute + tick * T.minutes_per_tick) // 1440 + 1


def is_midnight(tick: int) -> bool:
    return minute_of_day(tick) == 0


def at_hour(tick: int, h: int) -> bool:
    return minute_of_day(tick) == h * 60


def season_for_day(d: int) -> str:
    return SEASONS[((d - 1) // T.days_per_season) % len(SEASONS)]


def ticks_per_hour() -> int:
    return 60 // T.minutes_per_tick


def label(tick: int) -> str:
    m = minute_of_day(tick)
    d = day(tick)
    return f"{SEASON_NAMES[season_for_day(d)]}·第{d}日 {m // 60:02d}:{m % 60:02d}"
