"""Experience, metrics, badges and levels.  Only successful results feed in."""

from __future__ import annotations

from ..balance import balance
from ..content import BADGES
from ..tx import Tx
from ..world import is_market_day, level

# action kind -> (metric, amount per action)
METRICS = {
    "farm": ("harvested", 3),
    "bake": ("baked", 3),
    "buy": ("trades", 1),
    "sell": ("trades", 1),
    "talk": ("talks", 1),
    "contribute": ("contributed", 1),
    "fish": ("fished", 1),
    "assemble": ("furniture", 1),
    "deliver": ("deliveries", 1),
    "vote": ("votes", 1),
    "festival": ("festivals", 1),
    "book_trade": ("book_trades", 1),
}


def record(tx: Tx, aid: str, kind: str, xp: int = 0) -> None:
    w = tx.state
    a = w["agents"][aid]
    mult = balance.market_day.progress_multiplier if is_market_day(w) else 1
    metric, amount = METRICS.get(kind, (kind, 1))
    path = ["agents", aid, "progress"]
    tx.set([*path, "metrics", metric], a["progress"]["metrics"].get(metric, 0) + amount * mult)
    gained = xp * mult
    _gain_xp(tx, aid, gained)
    check_badges(tx, aid)


def set_metric(tx: Tx, aid: str, metric: str, value: int) -> None:
    a = tx.state["agents"][aid]
    if a["progress"]["metrics"].get(metric) != value:
        tx.set(["agents", aid, "progress", "metrics", metric], value)
        check_badges(tx, aid)


def check_badges(tx: Tx, aid: str) -> None:
    a = tx.state["agents"][aid]
    metrics = a["progress"]["metrics"]
    for badge in BADGES:
        if badge["id"] in a["progress"]["badges"] or metrics.get(badge["metric"], 0) < badge["target"]:
            continue
        tx.push(["agents", aid, "progress", "badges"], badge["id"])
        tx.emit("badge", aid, f"{a['name']}获得徽章「{badge['name']}」", badge=badge["id"])
        _gain_xp(tx, aid, balance.progression.badge_xp)


def _gain_xp(tx: Tx, aid: str, xp: int) -> None:
    if not xp:
        return
    a = tx.state["agents"][aid]
    before = level(a["progress"]["xp"])
    tx.inc(["agents", aid, "progress", "xp"], xp)
    after = level(a["progress"]["xp"])
    if after > before:
        tx.emit("level_up", aid, f"{a['name']}升到了{after}级", level=after)
