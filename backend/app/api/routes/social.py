"""Letters between players, the daily newspaper and the twin's return summary."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from ...infra.aio import blocking
from ...infra.db import Session
from ...infra.models import Message, Newspaper, User
from ...infra.security import current_user
from ...domain import clock
from ...domain.content import ITEMS
from ...domain.rules.twin import describe
from ...runtime import rt
from ...repositories import event_store

router = APIRouter(tags=["social"])


class LetterBody(BaseModel):
    to: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=500)


@router.get("/api/messages")
def messages(peek: bool = False, user: User = Depends(current_user)) -> dict:
    with Session() as db:
        rows = db.scalars(select(Message).where(or_(Message.recipient_id == user.id, Message.sender_id == user.id))
                          .order_by(Message.id.desc()).limit(100))
        out = [{"id": m.id, "from": m.sender_id, "to": m.recipient_id, "text": m.text, "tick": m.tick,
                "created": m.created, "read": m.read} for m in rows]
        if not peek:
            for m in db.scalars(select(Message).where(Message.recipient_id == user.id, Message.read.is_(False))):
                m.read = True
            db.commit()
    return {"messages": out}


@router.post("/api/messages")
async def send(body: LetterBody, user: User = Depends(current_user)) -> dict:
    if body.to == user.id:
        raise HTTPException(400, "不能给自己写信")

    def write() -> dict:
        with Session() as db:
            if not db.get(User, body.to):
                raise HTTPException(404, "收信人不存在（只能写给其他玩家）")
            tick = rt.read_model.world["tick"] if rt.read_model and rt.read_model.world else 0
            m = Message(sender_id=user.id, recipient_id=body.to, text=body.text.strip(), tick=tick)
            db.add(m)
            db.commit()
            return {"id": m.id, "from": m.sender_id, "to": m.recipient_id, "text": m.text, "tick": m.tick,
                    "created": m.created, "read": False}

    letter = await blocking(write)
    if rt.hub:
        await rt.hub.notify(body.to, {"type": "letter", "letter": letter})
    return letter


@router.get("/api/newspapers")
def newspapers(limit: int = Query(14, ge=1, le=60), user: User = Depends(current_user)) -> dict:
    with Session() as db:
        rows = db.scalars(select(Newspaper).order_by(Newspaper.day.desc()).limit(limit))
        return {"issues": [{"day": n.day, "headline": n.payload.get("headline"), "source": n.source} for n in rows]}


@router.get("/api/newspapers/{day}")
def newspaper(day: int, user: User = Depends(current_user)) -> dict:
    with Session() as db:
        n = db.get(Newspaper, day) if day > 0 else db.scalars(select(Newspaper).order_by(Newspaper.day.desc())).first()
        if not n:
            raise HTTPException(404, "这一期日报还没出版")
        payload = {k: v for k, v in n.payload.items() if k != "facts"}
        return {"day": n.day, "source": n.source, **payload}


@router.get("/api/twin/digest")
async def digest(since: int | None = None, user: User = Depends(current_user)) -> dict:
    """What happened while the player was away: narrative, numbers, approvals, undo."""
    w = rt.read_model.world
    a = w["agents"][user.id]
    start = since if since is not None else (a.get("away_since") or max(0, w["tick"] - 144))
    rows = await blocking(event_store.feed, limit=200, involving=user.id, since_tick=start, viewer=user.id)
    rows = list(reversed(rows))
    gains: dict[str, int] = {}
    cash = 0
    counts: dict[str, int] = {}
    for e in rows:
        d = e["data"] or {}
        if e["actor"] == user.id:
            cash += d.get("cash", 0) if isinstance(d.get("cash"), int) else 0
            for item, n in (d.get("gains") or {}).items():
                gains[item] = gains.get(item, 0) + n
            if e["type"] == "action.done":
                counts[d.get("kind", "")] = counts.get(d.get("kind", ""), 0) + 1
    hours = max(0, (w["tick"] - start) * clock.T.minutes_per_tick // 60)
    lines = []
    if counts:
        top = sorted(counts.items(), key=lambda kv: -kv[1])[:3]
        from ...domain.content import ACTIONS
        lines.append("分身主要在" + "、".join(f"{ACTIONS[k]['name']}（{n}次）" for k, n in top if k in ACTIONS))
    if gains:
        lines.append("收获了" + "、".join(f"{n}份{ITEMS[k]['name']}" for k, n in gains.items() if k in ITEMS))
    if cash:
        lines.append(f"现金{'增加' if cash > 0 else '减少'}了{abs(cash)}镇币")
    others = [e["text"] for e in rows if e["actor"] != user.id][-5:]
    log = [e for e in a["twin_log"] if e["tick"] >= start]
    return {
        "since": start, "hours": hours,
        "story": f"你离开的这{hours}小时里，" + ("；".join(lines) if lines else "分身大多在休息和闲逛") + "。",
        "events": rows[-40:],
        "about_you": others,
        "pending": a["pending"],
        "decisions": [{**e, "label": describe(e), "can_undo": e.get("reversible") and not e["undone"]
                       and e["day"] == clock.day(w["tick"])} for e in log],
    }
