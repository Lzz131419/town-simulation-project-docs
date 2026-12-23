"""Submitting commands to the simulation and waiting for their outcome."""

from __future__ import annotations

import asyncio
import time

from fastapi import HTTPException

from ..infra.aio import blocking
from ..infra.config import settings
from ..runtime import rt
from ..sim import store

# Commands a logged-in player may send for themselves.
PLAYER_COMMANDS = {
    "act", "cancel", "wake", "control", "plan", "contract", "book.post", "book.cancel",
    "propose", "vote", "twin.approve", "twin.reject", "twin.undo", "say", "fast_forward",
    "god.disaster", "god.drought", "god.climate", "god.weather", "god.newcomer",
    "god.clear_disaster", "god.end_famine", "reset", "team.plan", "autonomy",
}


async def submit(payload: dict, user_id: str | None, *, wait: bool = True) -> dict:
    cid = await blocking(store.submit, payload, user_id)
    if rt.host is not None:
        rt.host.poke()
    if not wait:
        return {"id": cid, "status": "pending"}
    end = time.monotonic() + settings.command_timeout
    cap = time.monotonic() + max(300.0, settings.command_timeout)  # hard cap even during fast-forward
    delay = 0.02
    while time.monotonic() < end:
        row = await blocking(store.command, cid)
        if row and row.status != "pending":
            if row.status == "applied" and rt.mirror is not None and row.seq:
                if payload.get("type") == "reset":
                    await rt.mirror.reload()  # a fresh world, not an event extension
                else:
                    await rt.mirror.wait_for(row.seq, 2.0)
                if rt.hub is not None:
                    pass  # frames are pushed by the poller
            return {"id": cid, "status": row.status, "result": row.result, "error": row.error, "seq": row.seq}
        await asyncio.sleep(delay)
        delay = min(0.2, delay * 1.5)
        # A fast-forward step chews up to 4 game days (~seconds) and commands
        # queue behind it; keep the window open so the player never gets a
        # timeout just because the town is busy skipping time.
        if rt.host is not None and rt.host.fast_forward_ticks:
            end = max(end, min(cap, time.monotonic() + settings.command_timeout))
    raise HTTPException(504, "小镇暂时没有响应，请稍后再试")


async def player_command(user_id: str, body: dict) -> dict:
    if not isinstance(body, dict) or body.get("type") not in PLAYER_COMMANDS:
        raise HTTPException(400, "不支持的操作")
    payload = {k: v for k, v in body.items() if k not in ("agent", "source")}
    payload["agent"] = user_id
    out = await submit(payload, user_id)
    if out["status"] == "rejected":
        raise HTTPException(409, out["error"] or "操作未被接受")
    return out
