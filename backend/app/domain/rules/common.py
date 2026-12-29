"""Small helpers used by several rule modules."""

from __future__ import annotations

from ..balance import balance
from ..content import ACTIONS, ITEMS
from ..errors import need
from ..tx import Tx
from ..world import place_open, project_done


def remember(tx: Tx, aid: str, text: str, *, topic: str = "life", about: list[str] | None = None,
             importance: int = 1) -> None:
    w = tx.state
    tx.push(["agents", aid, "memories"], {
        "tick": w["tick"], "text": text, "topic": topic, "about": sorted(about or []),
        "importance": importance,
    })
    tx.trim(["agents", aid, "memories"], balance.social.memory_limit)


def bubble(tx: Tx, aid: str, text: str, ticks: int = 3) -> None:
    tx.agent_set(aid, "bubble", {"text": text[:40], "until": tx.state["tick"] + ticks})


def activity(tx: Tx, aid: str, text: str) -> None:
    tx.agent_set(aid, "activity", text)


def change_relation(tx: Tx, a: str, b: str, delta: int) -> int:
    if not delta or a == b:
        return 0
    rel = tx.state["agents"][a]["relations"]
    current = rel.get(b, balance.social.default_relation)
    target = max(0, min(100, current + delta))
    tx.set(["agents", a, "relations", b], target)
    return target - current


def change_reputation(tx: Tx, aid: str, delta: int, reason: str) -> int:
    a = tx.state["agents"][aid]
    if delta > 0:
        delta = min(delta, max(0, balance.reputation.daily_limit - a["rep_today"]))
        if not delta:
            return 0
        tx.agent_inc(aid, "rep_today", delta)
    target = max(0, a["reputation"] + delta)
    tx.agent_inc(aid, "reputation", target - a["reputation"])
    return target - a["reputation"]


def energy_cost(w: dict, a: dict, kind: str) -> int:
    base = ACTIONS[kind]["energy"]
    if not base:
        return 0
    extra = 0
    if w["weather"] == "rain" and kind in balance.weather.rain_actions:
        extra += balance.weather.rain_energy_extra
    if a["fatigue"]:
        extra += balance.sleep.fatigue_energy_extra
    if a["mood"] < balance.needs.low_mood:
        extra += balance.needs.low_mood_energy_extra
    return base + extra


def energy_cap(a: dict) -> int:
    return balance.sleep.fatigue_energy_cap if a["fatigue"] else 100


def require_available(w: dict, kind: str) -> None:
    spec = ACTIONS[kind]
    need(not (w["season"] == "winter" and kind in balance.season.winter_blocked_actions),
         "冬季休耕，请安排其他工作", "season")
    if spec.get("requires"):
        need(project_done(w, spec["requires"]), "这项消遣要等公共工程建成后才开放", "locked")
    if spec["place"] and spec["place"] not in ("home",):
        need(place_open(w, spec["place"]), "那里暂时关闭了", "closed")


def item_name(item: str) -> str:
    return ITEMS[item]["name"] if item != "cash" else "镇币"


def goods_text(goods: dict[str, int]) -> str:
    return "、".join(f"{n}份{item_name(k)}" for k, n in goods.items() if n)
