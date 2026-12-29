"""Submitting commands to the simulation and waiting for their outcome."""

from __future__ import annotations

import asyncio
import time

from fastapi import HTTPException

from ..infra.aio import blocking
from ..infra.config import settings
from ..runtime import rt
from ..repositories import event_store

# Commands a logged-in player may send for themselves.
PLAYER_COMMANDS = {
    "act", "cancel", "wake", "control", "plan", "contract", "book.post", "book.cancel",
    "propose", "vote", "twin.approve", "twin.reject", "twin.undo", "say", "fast_forward",
    "god.disaster", "god.drought", "god.climate", "god.weather", "god.newcomer",
    "god.clear_disaster", "god.end_famine", "reset",
}


async def submit(payload: dict, user_id: str | None, *, wait: bool = True, key: str | None = None) -> dict:
    cid = await blocking(event_store.submit, payload, user_id, key)
    if rt.command_worker is not None:
        rt.command_worker.poke()
    if not wait:
        return {"id": cid, "status": "pending"}
    end = time.monotonic() + settings.command_timeout
    cap = time.monotonic() + max(300.0, settings.command_timeout)  # hard cap even during fast-forward
    delay = 0.02
    while time.monotonic() < end:
        row = await blocking(event_store.command, cid)
        if row and row.status != "pending":
            if row.status == "applied" and rt.read_model is not None and row.seq:
                if payload.get("type") == "reset":
                    await rt.read_model.reload()
                    if rt.hub:
                        for conn in list(rt.hub.conns):
                            await rt.hub.send_hello(conn)
                else:
                    await rt.read_model.wait_for(row.seq, 2.0)
            return {"id": cid, "status": row.status, "result": row.result, "error": row.error, "seq": row.seq}
        await asyncio.sleep(delay)
        delay = min(0.2, delay * 1.5)
        # A fast-forward step chews up to 4 game days (~seconds) and commands
        # queue behind it; keep the window open so the player never gets a
        # timeout just because the town is busy skipping time.
        if rt.command_worker is not None and rt.command_worker.fast_forward_ticks:
            end = max(end, min(cap, time.monotonic() + settings.command_timeout))
    raise HTTPException(504, "命令仍在处理，请用原请求编号查询或重试",
                        headers={"X-Command-Id": str(cid)})


async def player_command(user_id: str, body: dict, key: str | None = None) -> dict:
    if not isinstance(body, dict) or not isinstance(body.get("type"), str) or body["type"] not in PLAYER_COMMANDS:
        raise HTTPException(400, "不支持的操作")
    payload = {k: v for k, v in body.items() if k not in ("agent", "source") and not k.startswith("_")}
    payload["agent"] = user_id
    out = await submit(payload, user_id, key=key)
    if out["status"] == "rejected":
        raise HTTPException(409, out["error"] or "操作未被接受")
    return out
