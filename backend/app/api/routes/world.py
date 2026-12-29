"""World reads, the catalogue, player commands, history and reports."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Response
from fastapi.responses import FileResponse

from ...infra import report_cache
from ...infra.aio import blocking
from ...infra.config import settings
from ...infra.models import User
from ...infra.security import current_user
from ...domain import clock
from ...domain.balance import balance
from ...domain.content import (
    ACTIONS, BADGES, DELIVERY_DAILY_LIMIT, ITEMS, NPCS, PERSONALITIES, PLACES, PROJECTS, REQUESTS, ROOT,
)
from ...domain.rules.hall import PARAM_NAMES, PARAM_UNITS
from ...services.decisions.habits import FOCUS_NAMES
from ...runtime import rt
from ...repositories import event_store
from ...services import command_service
from ..projection import private_agent, public_world

router = APIRouter(tags=["world"])


def _world() -> dict:
    if rt.read_model is None or rt.read_model.world is None:
        raise HTTPException(503, "小镇正在启动")
    return rt.read_model.world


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
    out["tick_progress"] = rt.read_model.tick_progress()
    return {"seq": rt.read_model.seq, "world": out, "me": private_agent(w, me) if me else None}


@router.post("/api/command")
async def command(body: dict = Body(...), user: User = Depends(current_user),
                  key: str | None = Header(None, alias="Idempotency-Key")) -> dict:
    return await command_service.player_command(user.id, body, key)


@router.get("/api/commands/{cid}")
def command_status(cid: int, user: User = Depends(current_user)) -> dict:
    row = event_store.command(cid)
    if not row or row.user_id != user.id:
        raise HTTPException(404, "未找到命令")
    return {"id": row.id, "status": row.status, "seq": row.seq, "result": row.result,
            "error": row.error, "duplicates": row.duplicates}


@router.get("/api/events")
async def events(before: int | None = None, limit: int = Query(40, ge=1, le=200), mine: bool = False,
                 actor: str | None = None, types: str | None = None, user: User = Depends(current_user)) -> dict:
    kinds = [t for t in (types or "").split(",") if t] or None
    rows = await blocking(event_store.feed, before=before, limit=limit, actor=actor, types=kinds,
                          involving=user.id if mine else None, viewer=user.id)
    return {"events": rows}


@router.get("/api/chronicle")
async def chronicle(limit: int = Query(400, ge=10, le=2000), user: User = Depends(current_user)) -> dict:
    """The town chronicle: notable events only (disasters, famines, passed
    proposals, completed projects, festivals, season turns, time skips)."""
    return {"events": await blocking(event_store.chronicle, limit)}


@router.get("/api/history/range")
async def history_range(user: User = Depends(current_user)) -> dict:
    return await blocking(event_store.tick_range)


@router.get("/api/history/state")
async def history_state(tick: int = Query(ge=0), user: User = Depends(current_user)) -> dict:
    world, seq = await blocking(event_store.state_at_tick, tick)
    out = public_world(world)
    out["agents"] = {aid: {k: a[k] for k in ("id", "name", "kind", "color", "x", "z", "activity", "sleeping",
                                              "bubble", "task", "home", "level")}
                     for aid, a in out["agents"].items()}
    return {"seq": seq, "world": out}


@router.get("/api/report")
async def report(response: Response, user: User = Depends(current_user)) -> dict:
    days, source, _ = await blocking(report_cache.report_days)
    response.headers["X-History-Cache"] = source
    w = _world()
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
