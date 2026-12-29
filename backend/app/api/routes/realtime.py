"""WebSocket: hello, frames, heartbeat; plus liveness/readiness probes."""

from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ...infra.aio import blocking
from ...infra.config import settings
from ...infra.security import socket_user
from ...runtime import rt
from ...repositories import event_store
from ..realtime_service import Conn

router = APIRouter(tags=["realtime"])


@router.websocket("/api/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    user = await blocking(socket_user, ws)
    if user is None:
        await ws.close(code=4401)
        return
    if rt.hub is None or rt.read_model is None or rt.read_model.world is None:
        await ws.close(code=4503)
        return
    await ws.accept()
    conn = Conn(ws=ws, user_id=user.id)
    sender = asyncio.create_task(_sender(conn))
    try:
        await rt.hub.join(conn)
        while True:
            raw = await ws.receive_text()
            conn.last_seen = time.monotonic()
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            kind = msg.get("type") if isinstance(msg, dict) else None
            if kind == "ping":
                try:
                    conn.queue.put_nowait({"type": "pong", "seq": rt.read_model.seq})
                except asyncio.QueueFull:
                    pass
            elif kind == "resync":
                await rt.hub.send_hello(conn)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        sender.cancel()
        await rt.hub.leave(conn)


async def _sender(conn: Conn) -> None:
    try:
        while True:
            msg = await conn.queue.get()
            if msg.get("type") == "resync":
                await rt.hub.send_hello(conn)
                continue
            await conn.ws.send_text(json.dumps(msg, ensure_ascii=False, separators=(",", ":")))
    except asyncio.CancelledError:
        pass
    except Exception:  # client went away mid-send; close so the receive loop ends too
        try:
            await conn.ws.close()
        except Exception:
            pass


@router.get("/api/health/live")
def live() -> dict:
    return {"ok": True}


@router.get("/api/health/ready")
async def ready() -> dict:
    head = await blocking(event_store.head_seq)
    worker = rt.command_worker
    if worker:
        worker_status = {"mode": "embedded", "running": worker.running, "errors": worker.errors}
    else:
        worker_status = {"mode": settings.worker_mode, "running": await blocking(event_store.writer_active)}
    return {
        "ok": rt.read_model is not None and rt.read_model.world is not None and (settings.worker_mode == "off" or worker_status["running"]),
        "seq": head,
        "read_model_seq": rt.read_model.seq if rt.read_model else None,
        "tick": rt.read_model.world["tick"] if rt.read_model and rt.read_model.world else None,
        "worker": worker_status,
        "connections": len(rt.hub.conns) if rt.hub else 0,
    }
