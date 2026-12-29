"""Personal archives: save and restore your own plan, contract and control mode.

Restoring never rolls back the shared world (assets, other residents, time).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ...infra.aio import blocking
from ...infra.db import Session
from ...infra.models import Archive, User
from ...infra.security import current_user
from ...domain import clock, inventory as inv
from ...runtime import rt
from ...services import command_service

router = APIRouter(tags=["archives"])


class ArchiveBody(BaseModel):
    name: str = Field(default="", max_length=60)


def _summary(row: Archive) -> dict:
    p = row.payload
    return {"id": row.id, "name": row.name, "tick": row.tick, "clock": clock.label(row.tick), "created": row.created,
            "cash": p["agent"]["cash"], "level": p["agent"].get("level"), "items": p["agent"].get("items")}


@router.get("/api/archives")
def list_archives(user: User = Depends(current_user)) -> dict:
    with Session() as db:
        rows = db.scalars(select(Archive).where(Archive.user_id == user.id).order_by(Archive.id.desc()))
        return {"archives": [_summary(r) for r in rows]}


@router.post("/api/archives")
async def create_archive(body: ArchiveBody, user: User = Depends(current_user)) -> dict:
    # Copy what we need on the event loop, where the mirror is updated, then write in a thread.
    from ...domain import copy_world
    from ...domain.world import level

    w = rt.read_model.world
    tick = w["tick"]
    a = copy_world(w["agents"][user.id])
    payload = {"agent": {"cash": a["cash"], "level": level(a["progress"]["xp"]), "items": inv.total(a["inventory"]),
                         "inventory": a["inventory"], "relations": a["relations"], "badges": a["progress"]["badges"]},
               "plan": a["plan"], "contract": a["contract"], "control": a["control"]}

    def save() -> dict:
        with Session() as db:
            if db.query(Archive).filter(Archive.user_id == user.id).count() >= 20:
                raise HTTPException(409, "最多保存20份归档，请先删除旧的")
            row = Archive(user_id=user.id, name=body.name.strip() or clock.label(tick), tick=tick, payload=payload)
            db.add(row)
            db.commit()
            return _summary(row)

    return await blocking(save)


@router.get("/api/archives/{aid}")
def get_archive(aid: int, user: User = Depends(current_user)) -> dict:
    with Session() as db:
        row = db.get(Archive, aid)
        if not row or row.user_id != user.id:
            raise HTTPException(404, "归档不存在")
        return {**_summary(row), "payload": row.payload}


@router.post("/api/archives/{aid}/restore")
async def restore(aid: int, user: User = Depends(current_user)) -> dict:
    with Session() as db:
        row = db.get(Archive, aid)
        if not row or row.user_id != user.id:
            raise HTTPException(404, "归档不存在")
        payload = row.payload
    await command_service.player_command(user.id, {"type": "plan", "steps": payload["plan"], "summary": "从归档恢复"})
    await command_service.player_command(user.id, {"type": "contract", "contract": payload["contract"]})
    await command_service.player_command(user.id, {"type": "control", "mode": "manual"})
    return {"ok": True, "restored": ["plan", "contract"]}


@router.delete("/api/archives/{aid}")
def delete_archive(aid: int, user: User = Depends(current_user)) -> dict:
    with Session() as db:
        row = db.get(Archive, aid)
        if not row or row.user_id != user.id:
            raise HTTPException(404, "归档不存在")
        db.delete(row)
        db.commit()
    return {"ok": True}
