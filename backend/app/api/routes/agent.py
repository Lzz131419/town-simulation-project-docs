"""The player's model connection and AI planning."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ...ai import provider
from ...ai.planner import get_planner
from ...infra.aio import blocking
from ...infra.config import settings
from ...infra.db import Session
from ...infra.models import ModelCall, ModelConfig, User
from ...infra.security import current_user, encrypt
from ...kernel.errors import RuleError
from ...runtime import rt

router = APIRouter(tags=["agent"])


class ModelBody(BaseModel):
    base_url: str = Field(min_length=8, max_length=300)
    model: str = Field(min_length=1, max_length=120)
    api_key: str = Field(default="", max_length=400)  # empty keeps the stored key


class PlanBody(BaseModel):
    instruction: str = Field(default="", max_length=500)


def _usage(uid: str) -> dict:
    with Session() as db:
        rows = list(db.scalars(select(ModelCall).where(ModelCall.user_id == uid).order_by(ModelCall.id.desc()).limit(10)))
    return {
        "today": provider.calls_today(uid), "limit": settings.model_daily_calls,
        "recent": [{"purpose": r.purpose, "status": r.status, "started": r.started,
                    "tokens": r.prompt_tokens + r.completion_tokens, "error": r.error} for r in rows],
    }


@router.get("/api/model")
def get_model(user: User = Depends(current_user)) -> dict:
    with Session() as db:
        cfg = db.get(ModelConfig, user.id)
        out = {"configured": bool(cfg), "base_url": cfg.base_url if cfg else "", "model": cfg.model if cfg else "",
               "has_key": bool(cfg)}
    return {**out, "usage": _usage(user.id), "running": user.id in rt.model_calls,
            "town_model": provider.town_endpoint() is not None}


@router.put("/api/model")
async def put_model(body: ModelBody, user: User = Depends(current_user)) -> dict:
    try:
        base = await provider.validate_base_url(body.base_url)
    except RuleError as error:
        raise HTTPException(400, str(error)) from None

    def save() -> None:
        with Session() as db:
            cfg = db.get(ModelConfig, user.id)
            if cfg is None:
                if not body.api_key.strip():
                    raise HTTPException(400, "请填写 API Key")
                db.add(ModelConfig(user_id=user.id, base_url=base, model=body.model.strip(),
                                   key_encrypted=encrypt(body.api_key.strip())))
            else:
                cfg.base_url, cfg.model = base, body.model.strip()
                if body.api_key.strip():
                    cfg.key_encrypted = encrypt(body.api_key.strip())
            db.commit()

    await blocking(save)
    return {"ok": True}


@router.delete("/api/model")
def delete_model(user: User = Depends(current_user)) -> dict:
    with Session() as db:
        cfg = db.get(ModelConfig, user.id)
        if cfg:
            db.delete(cfg)
            db.commit()
    return {"ok": True}


async def _run(user: User, instruction: str, purpose: str) -> dict:
    try:
        return await get_planner().run(user.id, instruction, purpose)
    except RuleError as error:
        raise HTTPException(409, str(error)) from None
    except provider.ModelError as error:
        raise HTTPException(502, f"{error}；原计划保持不变") from None


@router.post("/api/agent/plan")
async def plan(body: PlanBody, user: User = Depends(current_user)) -> dict:
    return await _run(user, body.instruction.strip(), "plan")


@router.post("/api/agent/test")
async def test(user: User = Depends(current_user)) -> dict:
    return await _run(user, "连接测试", "test")


@router.post("/api/agent/cancel")
def cancel(user: User = Depends(current_user)) -> dict:
    task = rt.model_calls.get(user.id)
    if task:
        task.cancel()
    return {"cancelled": bool(task)}
