"""The player's model connection and AI planning."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ...ai import provider
from ...ai.planner import get_planner
from ...infra.aio import blocking
from ...infra.config import settings
from ...infra.db import Session
from ...infra.models import Command, EventRow, ModelCall, ModelConfig, User
from ...infra.security import current_user, encrypt
from ...kernel.content import PLAYERS
from ...kernel.errors import RuleError
from ...runtime import rt
from .. import commands

router = APIRouter(tags=["agent"])


class ModelBody(BaseModel):
    base_url: str = Field(min_length=8, max_length=300)
    model: str = Field(min_length=1, max_length=120)
    api_key: str = Field(default="", max_length=400)  # empty keeps the stored key


class PlanBody(BaseModel):
    instruction: str = Field(default="", max_length=500)


class TeamPreviewBody(BaseModel):
    instruction: str = Field(min_length=1, max_length=500)
    members: list[str] = Field(default_factory=list, max_length=6)
    messages: list[str] = Field(default_factory=list, max_length=18)
    retry_id: int | None = None
    agent_ids: list[str] = Field(min_length=1, max_length=6)


class TeamPlan(BaseModel):
    agent: str = Field(min_length=1, max_length=40)
    summary: str = Field(default="", max_length=600)
    steps: list[dict] = Field(max_length=8)


class TeamConfirmBody(BaseModel):
    goal: str = Field(default="", max_length=500)
    plans: list[TeamPlan] = Field(min_length=1, max_length=6)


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


@router.get("/api/agent/team")
def team_roles(user: User = Depends(current_user)) -> dict:
    """List the six player roles without exposing provider credentials."""
    with Session() as db:
        roles = []
        for uid, name in PLAYERS:
            cfg = db.get(ModelConfig, uid)
            roles.append({"id": uid, "name": name, "configured": cfg is not None,
                          "model": cfg.model if cfg else ""})
    return {"roles": roles}


@router.post("/api/agent/team/preview")
async def preview_team(body: TeamPreviewBody, user: User = Depends(current_user)) -> dict:
    player_ids = {uid for uid, _ in PLAYERS}
    if len(set(body.agent_ids)) != len(body.agent_ids) or any(aid not in player_ids for aid in body.agent_ids):
        raise HTTPException(400, "只能选择六位玩家角色，且不能重复")

    members = body.members or body.agent_ids
    if not set(body.agent_ids) <= set(members) <= player_ids or any(len(m) > 1200 for m in body.messages):
        raise HTTPException(400, "参会人员或消息不正确")
    world = rt.mirror.world
    roster = [{k: world["agents"][uid][k] for k in ("name", "energy", "hunger", "inventory")}
              for uid in members]
    history = list(body.messages)
    report = await blocking(_report, body.retry_id, user.id) if body.retry_id else None
    plans = []
    for aid in body.agent_ids:
        name = dict(PLAYERS)[aid]
        issue = None
        if report:
            issue = next((r for r in report["rows"] if r["id"] == aid and r["status"] == "暂停"), None)
            if not issue:
                raise HTTPException(409, "原计划状态已变化，请刷新")
        prompt = {"目标": body.instruction.strip(), "成员": roster, "发言": history,
                  "主持人": not history and not issue, "受阻记录": issue}
        try:
            result = await get_planner().run(aid, json.dumps(prompt, ensure_ascii=False), "team_preview")
            plans.append({"agent_id": aid, "name": name, **result})
            history.append(name + "：" + result["summary"])
        except (RuleError, provider.ModelError) as error:
            plans.append({"agent_id": aid, "name": name, "error": str(error), "steps": []})
    return {"plans": plans}


@router.post("/api/agent/team/confirm")
async def confirm_team(body: TeamConfirmBody, user: User = Depends(current_user)) -> dict:
    player_ids = {uid for uid, _ in PLAYERS}
    ids = [plan.agent for plan in body.plans]
    if len(set(ids)) != len(ids) or any(aid not in player_ids for aid in ids):
        raise HTTPException(400, "只能提交六位玩家角色的计划，且不能重复")
    return await commands.player_command(user.id, {
        "type": "team.plan", "goal": body.goal, "plans": [plan.model_dump() for plan in body.plans],
    })


def _report(cid: int, owner: str) -> dict:
    """Count only settled plan actions until each role leaves this assignment."""
    with Session() as db:
        cmd = db.get(Command, cid)
        if (not cmd or cmd.user_id != owner or cmd.status != "applied"
                or cmd.payload.get("type") != "team.plan" or not cmd.seq):
            raise HTTPException(404, "找不到这次调度")
        previous = {a["agent"] for a in (cmd.result or {}).get("agents", []) if a.get("in_flight")}
        rows = {}
        for plan in cmd.payload["plans"]:
            uid = plan["agent"]
            rows[uid] = {"id": uid, "name": dict(PLAYERS)[uid], "status": "执行中",
                         "done": [], "remaining": list(plan["steps"]), "reason": ""}
        types = ("plan", "control", "plan.finished", "plan.paused", "action.cancelled", "action.done")
        query = select(EventRow).where(EventRow.seq > cmd.seq, EventRow.actor.in_(list(rows)),
                                       EventRow.type.in_(types)).order_by(EventRow.seq)
        for e in db.scalars(query.execution_options(yield_per=100)):
            row = rows[e.actor]
            if row["status"] == "暂停" and e.type in ("plan", "control"):
                row["status"] = "已改派"
            if row["status"] != "执行中":
                continue
            if e.type == "action.done":
                if e.data.get("source") == "plan" and row["remaining"]:
                    if e.actor in previous:
                        previous.remove(e.actor)
                        continue
                    row["done"].append(e.text)
                    row["remaining"].pop(0)
                    if not row["remaining"]:
                        row["status"] = "完成"
            elif e.type == "plan.paused":
                row.update(status="暂停", reason=e.text)
            else:
                row.update(status="已中止", reason=e.text)
            if all(r["status"] not in ("执行中", "暂停") for r in rows.values()):
                break
        return {"id": cid, "goal": cmd.payload.get("goal", ""), "rows": list(rows.values())}


@router.get("/api/agent/team/report/{cid}")
def team_report(cid: int, user: User = Depends(current_user)) -> dict:
    return _report(cid, user.id)


@router.post("/api/agent/team/report/{cid}/review")
async def review_team(cid: int, user: User = Depends(current_user)) -> dict:
    report = await blocking(_report, cid, user.id)
    return await _run(user, json.dumps(report, ensure_ascii=False), "review")


@router.get("/api/agent/autonomy")
async def autonomy_status(user: User = Depends(current_user)) -> dict:
    from ...kernel import clock
    from ...kernel.content import ACTIONS, PERSONALITIES
    from ...kernel.rules.autonomy import JOBS

    w = rt.mirror.world
    team = w.get("autonomy", {})
    rows = []
    for i, (uid, name) in enumerate(PLAYERS):
        p = team.get(uid, {})
        rows.append({"id": uid, "name": name, "personality": w["agents"][uid]["personality"], "enabled": p.get("enabled", False),
                     "goal": p.get("goal", ""), "preference": p.get("preference", JOBS[i]),
                     "model": p.get("model", False), "mode": "协商中" if p.get("pending") else p.get("mode", "规则"),
                     "activity": w["agents"][uid]["activity"], "messages": p.get("messages", []),
                     "done": sum(p.get("counts", {}).values()), "last": p.get("activity", ""),
                     "memory": p.get("memory", {}).get("work", "")})
    return {"day": clock.day(w["tick"]), "rows": rows, "traits": {k:v["name"] for k,v in PERSONALITIES.items()}, "jobs": {k: ACTIONS[k]["name"] for k in JOBS}}


@router.get("/api/agent/autonomy/reports")
def autonomy_reports(user: User = Depends(current_user)) -> dict:
    with Session() as db:
        q = select(EventRow.data).where(EventRow.type == "autonomy.daily").order_by(EventRow.seq.desc()).limit(30)
        return {"reports": list(db.scalars(q))}
