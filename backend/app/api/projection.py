"""What each viewer may see: public world, a player's private extras, readable events."""

from __future__ import annotations

from ..kernel import clock
from ..kernel.content import ITEMS
from ..kernel.rules import book, hall
from ..kernel.rules.market import liquidity, quote
from ..kernel.world import capacity, level, owned_home
from ..minds import habits
from ..sim.store import FEED_HIDDEN, OWNER_ONLY

SECTIONS = ("weather", "season", "treasury", "market", "book", "projects", "proposals", "params",
            "director", "market_day", "homes", "town")


def _work(task: dict | None) -> dict | None:
    """The on-the-spot phase of the current action, so clients can animate it."""
    if not task or "work_from" not in task:
        return None
    return {"kind": task["type"], "start": task["work_from"], "until": task["stay_until"],
            "target": task.get("target")}


def public_agent(w: dict, a: dict) -> dict:
    out = {
        "id": a["id"], "name": a["name"], "birth_tick": a.get("birth_tick", 0),
        "spouse": a.get("spouse"), "kind": a["kind"], "personality": a["personality"], "bio": a["bio"],
        "color": a["color"], "job": a["job"], "x": a["x"], "z": a["z"], "path": a["path"],
        "dest": a["dest"], "task": a["task"]["type"] if a["task"] else None, "work": _work(a["task"]), "activity": a["activity"],
        "bubble": a["bubble"], "cash": a["cash"], "energy": a["energy"], "hunger": a["hunger"], "mood": a["mood"],
        "inventory": a["inventory"], "capacity": capacity(w, a), "home": owned_home(w, a),
        "sleeping": a["sleeping"]["phase"] if a["sleeping"] else None, "fatigue": a["fatigue"],
        "control": a["control"], "away": a["away"], "relations": a["relations"], "family": a["family"],
        "reputation": a["reputation"], "xp": a["progress"]["xp"], "level": level(a["progress"]["xp"]),
        "badges": a["progress"]["badges"],
    }
    if a["kind"] == "npc":
        out["memories"] = a["memories"][-8:]
        out["intent"] = {"focus": a["intent"]["focus"], "note": a["intent"]["note"]} if a.get("intent") else None
        out["schedule"] = habits.schedule(a, clock.day(w["tick"]))
    return out


def private_agent(w: dict, a: dict) -> dict:
    return {
        "id": a["id"], "plan": a["plan"], "contract": a["contract"], "pending": a["pending"],
        "twin_log": a["twin_log"][-20:], "style": a["style"], "memories": a["memories"][-20:],
        "spent_today": a["spent_today"], "deliveries": a["deliveries"], "metrics": a["progress"]["metrics"],
        "away_since": a.get("away_since"), "schedule": habits.schedule(a, clock.day(w["tick"])),
        "orders": [o["id"] for o in book.open_orders(w, a["id"])],
    }


def section(w: dict, name: str) -> object:
    if name == "market":
        m = w["market"]
        quotes = {item: {"buy": quote(w, item, "buy"), "sell": quote(w, item, "sell")}
                  for item in ITEMS if item != "spoiled"}
        return {"stock": m["stock"], "quotes": quotes, "today": m["today"], "yesterday": m["yesterday"],
                "mods": m["mods"] if w["tick"] < m["mods_until"] else {}, "liquidity": round(liquidity(w), 2),
                "depth": book.summary(w)}
    if name == "proposals":
        return {"items": w["proposals"]["items"], "available": hall.available(w), "eligible": len(hall.eligible(w))}
    return w[name]


def public_world(w: dict) -> dict:
    t = w["tick"]
    return {
        "tick": t, "clock": clock.label(t), "day": clock.day(t), "minute": clock.minute_of_day(t),
        "agents": {aid: public_agent(w, a) for aid, a in sorted(w["agents"].items())
                   if a.get("alive", True)},
        **{name: section(w, name) for name in SECTIONS},
    }


def feed_event(e: dict, viewer: str | None = None) -> dict | None:
    if e["type"] in FEED_HIDDEN or not e.get("text"):
        return None
    if viewer is not None and e["type"] in OWNER_ONLY and e.get("actor") != viewer:
        return None
    return {k: e.get(k) for k in ("seq", "tick", "type", "actor", "text", "data")}
