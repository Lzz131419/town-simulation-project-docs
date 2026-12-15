"""API-side world mirror, realtime fan-out and presence.

The mirror follows the event log (`events.seq`) and applies each event's ops to
its own copy of the world, so any number of API workers can serve reads and
push frames without talking to the simulation process directly.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field

from fastapi import WebSocket

from ..infra.aio import blocking
from ..infra.config import settings
from ..kernel import replay
from ..sim import store
from . import commands
from ..sim.store import OWNER_ONLY
from .projection import SECTIONS, feed_event, private_agent, public_agent, public_world, section

log = logging.getLogger("town.api")


class WorldMirror:
    def __init__(self) -> None:
        self.world: dict | None = None
        self.seq = 0
        self.tick_at = time.monotonic()
        self.lock = asyncio.Lock()
        self.changed = asyncio.Condition()
        self.listeners: list = []

    async def load(self) -> None:
        self.world, self.seq = await blocking(store.load_world)

    async def reload(self) -> None:
        """Rebuild the mirrored world from the store (after a town reset)."""
        async with self.lock:
            self.world, self.seq = await blocking(store.load_world)
        async with self.changed:
            self.changed.notify_all()

    async def refresh(self) -> list[dict]:
        """Apply new events from the log; returns them (with ops)."""
        async with self.lock:
            events = await blocking(store.events_after, self.seq)
            if not events:
                return []
            for e in events:
                if e["seq"] != self.seq + 1:
                    log.warning("event gap %s -> %s; reloading", self.seq, e["seq"])
                    self.world, self.seq = await blocking(store.load_world)
                    return events
                if e["type"] == "tick":
                    self.tick_at = time.monotonic()
                try:
                    replay(self.world, [e])
                except Exception:
                    # A single bad event must not brick the mirror: fall back to
                    # the latest snapshot and resume from there.
                    log.exception("mirror replay failed at seq %s; reloading from latest snapshot", e["seq"])
                    try:
                        self.world, self.seq = await blocking(store.load_world)
                    except Exception:
                        log.exception("mirror reload failed; keeping last good state")
                    return events
                self.seq = e["seq"]
            for listener in self.listeners:
                await listener(events)
        async with self.changed:
            self.changed.notify_all()
        return events

    def tick_progress(self) -> float:
        return min(0.999, max(0.0, (time.monotonic() - self.tick_at) / settings.effective_tick_seconds))

    async def wait_for(self, seq: int, timeout: float) -> None:
        """Best-effort catch-up: never raises, so command acks cannot fail on it."""
        end = time.monotonic() + timeout
        while self.seq < seq and time.monotonic() < end:
            try:
                await self.refresh()
            except Exception:
                log.exception("mirror catch-up failed at seq %s", seq)
                return
            if self.seq >= seq:
                return
            await asyncio.sleep(0.03)


@dataclass(eq=False)
class Conn:
    ws: WebSocket
    user_id: str
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=64))
    last_seen: float = field(default_factory=time.monotonic)
    agents: dict[str, str] = field(default_factory=dict)  # last sent json per agent
    sections: dict[str, str] = field(default_factory=dict)
    me: str = ""
    dropped: bool = False


class Hub:
    """Tracks connections, builds per-viewer frames and drives presence."""

    def __init__(self, mirror: WorldMirror) -> None:
        self.mirror = mirror
        self.conns: set[Conn] = set()
        self.leaving: dict[str, asyncio.Task] = {}

    def online(self, user_id: str) -> bool:
        return any(c.user_id == user_id for c in self.conns)

    async def join(self, conn: Conn) -> None:
        first = not self.online(conn.user_id)
        self.conns.add(conn)
        task = self.leaving.pop(conn.user_id, None)
        if task:
            task.cancel()
        if first:
            await commands.submit({"type": "presence", "agent": conn.user_id, "away": False}, conn.user_id, wait=False)
        await self.send_hello(conn)

    async def leave(self, conn: Conn) -> None:
        self.conns.discard(conn)
        if not self.online(conn.user_id) and conn.user_id not in self.leaving:
            self.leaving[conn.user_id] = asyncio.create_task(self._away_later(conn.user_id))

    async def _away_later(self, user_id: str, grace: float = 3.0) -> None:
        try:
            await asyncio.sleep(grace)
            if not self.online(user_id):
                await commands.submit({"type": "presence", "agent": user_id, "away": True}, user_id, wait=False)
        except asyncio.CancelledError:
            pass
        finally:
            self.leaving.pop(user_id, None)

    async def send_hello(self, conn: Conn) -> None:
        w = self.mirror.world
        world = public_world(w)
        world["tick_progress"] = self.mirror.tick_progress()
        conn.agents = {aid: _key(a) for aid, a in world["agents"].items()}
        conn.sections = {name: _key(world[name]) for name in SECTIONS}
        me = w["agents"].get(conn.user_id)
        conn.me = _key(private_agent(w, me)) if me else ""
        await _put(conn, {"type": "hello", "seq": self.mirror.seq, "world": world,
                          "me": private_agent(w, me) if me else None})

    async def broadcast(self, events: list[dict]) -> None:
        if not events or not self.conns:
            return
        w = self.mirror.world
        agents = {aid: public_agent(w, a) for aid, a in w["agents"].items()}
        agent_keys = {aid: _key(a) for aid, a in agents.items()}
        sections = {name: section(w, name) for name in SECTIONS}
        section_keys = {name: _key(v) for name, v in sections.items()}
        public_feed = [f for f in (feed_event(e) for e in events) if f]
        private = [e for e in events if e["type"] in OWNER_ONLY and e.get("text")]
        last = events[-1]
        for conn in list(self.conns):
            changed_agents = {aid: agents[aid] for aid, k in agent_keys.items() if conn.agents.get(aid) != k}
            changed_sections = {n: sections[n] for n, k in section_keys.items() if conn.sections.get(n) != k}
            conn.agents.update({aid: agent_keys[aid] for aid in changed_agents})
            conn.sections.update({n: section_keys[n] for n in changed_sections})
            me = w["agents"].get(conn.user_id)
            mine = private_agent(w, me) if me else None
            mine_key = _key(mine) if mine else ""
            frame = {
                "type": "frame", "seq": self.mirror.seq, "tick": w["tick"], "clock": {**public_world_clock(w), "tick_progress": self.mirror.tick_progress()},
                "agents": changed_agents, "sections": changed_sections,
                "me": mine if mine_key != conn.me else None,
                "events": _events_for(conn.user_id, public_feed, private),
            }
            conn.me = mine_key
            if not await _put(conn, frame) and last:
                conn.dropped = True

    async def notify(self, user_id: str, message: dict) -> None:
        for conn in list(self.conns):
            if conn.user_id == user_id:
                await _put(conn, message)

    async def notify_all(self, message: dict) -> None:
        for conn in list(self.conns):
            await _put(conn, message)

    async def reap(self) -> None:
        """Close connections whose heartbeat stopped (network loss without a close frame)."""
        cutoff = time.monotonic() - settings.heartbeat_timeout
        for conn in list(self.conns):
            if conn.last_seen < cutoff:
                try:
                    await conn.ws.close(code=4000)
                except Exception:
                    pass
                await self.leave(conn)


def _events_for(viewer: str, public_feed: list[dict], private: list[dict]) -> list[dict]:
    mine = [f for f in (feed_event(e, viewer) for e in private) if f and f["actor"] == viewer]
    if not mine:
        return [f for f in public_feed if f["type"] not in OWNER_ONLY]
    merged = [f for f in public_feed if f["type"] not in OWNER_ONLY] + mine
    return sorted(merged, key=lambda f: f["seq"] or 0)


def public_world_clock(w: dict) -> dict:
    from ..kernel import clock
    t = w["tick"]
    return {"label": clock.label(t), "day": clock.day(t), "minute": clock.minute_of_day(t)}


def _key(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


async def _put(conn: Conn, message: dict) -> bool:
    try:
        conn.queue.put_nowait(message)
        return True
    except asyncio.QueueFull:
        # A slow client gets a fresh hello instead of an ever-growing backlog.
        while not conn.queue.empty():
            conn.queue.get_nowait()
        conn.agents, conn.sections, conn.me = {}, {}, ""
        conn.queue.put_nowait({"type": "resync"})
        return False
