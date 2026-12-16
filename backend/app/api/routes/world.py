"""World reads, the catalogue, player commands, history and reports."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from ...infra.aio import blocking
from ...infra.config import settings
from ...infra.models import User
from ...infra.security import current_user
from ...kernel import clock
from ...kernel.balance import balance
from ...kernel.content import (
    ACTIONS, BADGES, DELIVERY_DAILY_LIMIT, ITEMS, NPCS, PERSONALITIES, PLACES, PROJECTS, REQUESTS, ROOT,
)
from ...kernel.rules.hall import PARAM_NAMES, PARAM_UNITS
from ...minds.habits import FOCUS_NAMES
from ...runtime import rt
from ...sim import store
from .. import commands
from ..projection import private_agent, public_world

router = APIRouter(tags=["world"])


def _world() -> dict:
    if rt.mirror is None or rt.mirror.world is None:
        raise HTTPException(503, "小镇正在启动")
    return rt.mirror.world


@router.get("/api/catalog")
def catalog() -> dict:
    return {
        "items": ITEMS,
        "actions": ACTIONS,
        "places": PLACES,
        "projects": PROJECTS,
        "requests": REQUESTS,
        "delivery_daily_limit": DELIVERY_DAILY_LIMIT,
        "badges": BADGES,
        "personalities": PERSONALITIES,
        "params": {k: {"name": PARAM_NAMES[k], "unit": PARAM_UNITS[k], "min": v[0], "max": v[1], "default": v[2]}
                   for k, v in balance.governance.params.items()},
        "weather": clock.WEATHER_NAMES,
        "seasons": clock.SEASON_NAMES,
        "focus": FOCUS_NAMES,
        "npcs": NPCS,
        "time": {**balance.time.model_dump(), "tick_seconds": settings.effective_tick_seconds,
                 "day_minutes": settings.effective_tick_seconds * balance.time.ticks_per_day / 60,
                 "stride_seconds": settings.stride_seconds},
        "book": balance.book.model_dump(),
        "movement": balance.movement.model_dump(),
        "level_divisor": balance.progression.level_divisor,
    }


@router.get("/api/map")
def world_map() -> FileResponse:
    return FileResponse(ROOT / "shared" / "world-map.json", media_type="application/json")


@router.get("/api/world")
async def world(user: User = Depends(current_user)) -> dict:
    w = _world()
    me = w["agents"].get(user.id)
    out = public_world(w)
    out["tick_progress"] = rt.mirror.tick_progress()
    return {"seq": rt.mirror.seq, "world": out, "me": private_agent(w, me) if me else None}


@router.post("/api/command")
async def command(body: dict = Body(...), user: User = Depends(current_user)) -> dict:
    return await commands.player_command(user.id, body)


@router.get("/api/events")
async def events(before: int | None = None, limit: int = Query(40, ge=1, le=200), mine: bool = False,
                 actor: str | None = None, types: str | None = None, user: User = Depends(current_user)) -> dict:
    kinds = [t for t in (types or "").split(",") if t] or None
    rows = await blocking(store.feed, before=before, limit=limit, actor=actor, types=kinds,
                          involving=user.id if mine else None, viewer=user.id)
    return {"events": rows}


@router.get("/api/chronicle")
async def chronicle(limit: int = Query(400, ge=10, le=2000), user: User = Depends(current_user)) -> dict:
    """The town chronicle: notable events only (disasters, famines, passed
    proposals, completed projects, festivals, season turns, time skips)."""
    return {"events": await blocking(store.chronicle, limit)}


@router.get("/api/history/range")
async def history_range(user: User = Depends(current_user)) -> dict:
    return await blocking(store.tick_range)


@router.get("/api/history/state")
async def history_state(tick: int = Query(ge=0), user: User = Depends(current_user)) -> dict:
    world, seq = await blocking(store.state_at_tick, tick)
    out = public_world(world)
    out["agents"] = {aid: {k: a[k] for k in ("id", "name", "kind", "color", "x", "z", "activity", "sleeping",
                                              "bubble", "task", "home", "level")}
                     for aid, a in out["agents"].items()}
    return {"seq": seq, "world": out}


@router.get("/api/report")
async def report(user: User = Depends(current_user)) -> dict:  # mirror read stays on the loop
    w = _world()
    rng = await blocking(store.tick_range)
    days = await blocking(_daily_series, rng)
    rel = []
    for a in w["agents"].values():
        for b, v in a["relations"].items():
            if a["id"] < b and b in w["agents"]:
                rel.append({"a": a["id"], "b": b, "value": round((v + w["agents"][b]["relations"].get(a["id"], v)) / 2)})
    return {
        "town": w["town"], "treasury": w["treasury"], "days": days, "relations": rel,
        "leaders": sorted(({"id": a["id"], "name": a["name"], "xp": a["progress"]["xp"], "cash": a["cash"],
                            "reputation": a["reputation"]} for a in w["agents"].values()),
                          key=lambda x: -x["xp"])[:10],
    }


def _daily_series(rng: dict) -> list[dict]:
    """One point per day from the stored midnight snapshots (cheap: no replay)."""
    from sqlalchemy import select

    from ...infra.db import Session
    from ...infra.models import Snapshot

    out = []
    with Session() as db:
        for snap in db.scalars(select(Snapshot).order_by(Snapshot.seq.desc()).limit(30)):
            s = snap.state
            agents = s["agents"].values()
            out.append({
                "day": clock.day(s["tick"]), "tick": s["tick"], "treasury": s["treasury"],
                "cash": sum(a["cash"] for a in agents), "mood": round(sum(a["mood"] for a in agents) / max(1, len(s["agents"]))),
                "trades": s["town"]["trades"], "residents": len(s["agents"]),
            })
    return list(reversed(out))
