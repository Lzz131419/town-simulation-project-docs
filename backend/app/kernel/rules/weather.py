"""Climate: daily weather, seasons and production modifiers."""

from __future__ import annotations

from math import ceil

from .. import clock
from ..balance import balance
from ..rand import Rand
from ..tx import Tx
from . import disaster, famine

WEATHER = clock.WEATHER_NAMES


def climate_year(w: dict) -> str:
    """Runtime year-tendency override (god hand) or the configured default."""
    return w["director"].get("climate_year", balance.climate.year)


def advance_climate(tx: Tx, rand: Rand) -> None:
    """Called at midnight: draw tomorrow's weather, rotate the season."""
    w = tx.state
    previous = w["weather"] if w["weather"] in balance.weather.transitions else "cloudy"
    nxt = rand.weighted("weather", balance.weather.transitions[previous])
    if nxt != w["weather"]:
        tx.set(["weather"], nxt)
    tx.emit("weather", None, f"今日天气：{WEATHER[nxt]}", weather=nxt, previous=w["weather"])
    season = clock.season_for_day(clock.day(w["tick"]))
    if season != w["season"]:
        tx.set(["season"], season)
        tx.emit("season", None, f"季节更替：{clock.SEASON_NAMES[season]}季到了", season=season)


def clear_fog(tx: Tx) -> None:
    """Daily fog cards start at midnight; clear them once their short window ends.

    Deriving expiry from the game clock also clears pre-existing all-day fog
    saves without adding fields or rewriting recorded events.
    """
    w = tx.state
    if clock.minute_of_day(w["tick"]) < balance.director.fog_end_hour * 60:
        return
    if w["director"]["fog"]:
        tx.set(["director", "fog"], False)
    if w["weather"] == "fog":
        tx.set(["weather"], "cloudy")
        tx.emit("weather", None, "河雾散去，转为多云", weather="cloudy", previous="fog")


def production(w: dict, kind: str, outputs: dict[str, int]) -> tuple[dict[str, int], list[str]]:
    """Apply weather, season, drought and daily-event multipliers, rounding up each time."""
    outputs = dict(outputs)
    mods: list[tuple[float, str]] = []
    weather = w["weather"]
    if weather == "rain" and kind in balance.weather.rain_actions:
        mods.append((balance.weather.rain_yield_multiplier, "雨天丰收"))
    elif weather == "storm" and kind == "fish":
        mods.append((balance.weather.storm_fish_multiplier, "暴雨渔获多"))
    elif weather == "fog" and kind == "fish":
        mods.append((balance.weather.fog_fish_multiplier, "雾里鱼儿浮头"))
    if w["season"] == "summer" and kind in balance.season.farm_actions:
        mods.append((balance.season.summer_yield_multiplier, "夏季丰收"))
    elif w["season"] == "autumn" and kind == "gather":
        mods.append((balance.season.autumn_fruit_multiplier, "秋果满枝"))
    d = w["director"]
    if w["tick"] < d["mods_until"] and kind in d["action_mods"]:
        mods.append((d["action_mods"][kind], "今日事件增产"))
    if d["drought"] and kind in balance.season.farm_actions and weather not in ("rain", "storm"):
        mods.append((famine.yield_multiplier(w), famine.yield_hint(w)))
    climate_factor = balance.climate.yield_multipliers.get(climate_year(w))
    if climate_factor and climate_factor != 1.0:
        mods.append((climate_factor, "风调雨顺" if climate_factor > 1 else "年景不佳"))
    disaster_factor = disaster.yield_multiplier(w, kind)
    if disaster_factor:
        mods.append((disaster_factor, f"{disaster.NAMES[disaster.disaster(w)['kind']]}冲击"))
    hints = []
    for factor, hint in mods:
        outputs = {item: max(1, ceil(n * factor)) if factor >= 1 else max(1, int(n * factor))
                   for item, n in outputs.items()}
        hints.append(hint)
    return outputs, hints
