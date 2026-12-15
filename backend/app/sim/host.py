"""SimHost: the single writer.  Drains the command inbox, advances the clock, persists.

Embedded mode runs it as a task inside the API process; external mode runs it
alone with `python -m app.sim`.  Both use the same inbox and event log, so API
workers never need to share memory with the simulation.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Awaitable, Callable

from ..infra.aio import blocking
from ..infra.config import settings
from ..kernel import RuleError, copy_world, execute
from ..kernel import clock
from ..kernel.balance import balance
from . import store

log = logging.getLogger("town.sim")
Listener = Callable[[list[dict]], Awaitable[None]]


class SimHost:
    def __init__(self, *, tick_seconds: float | None = None) -> None:
        self.owner = uuid.uuid4().hex
        self.tick_seconds = tick_seconds if tick_seconds is not None else settings.effective_tick_seconds
        self.world: dict | None = None
        self.seq = 0
        self.wake = asyncio.Event()
        self.listeners: list[Listener] = []
        self.running = False
        self.paused = False
        self.last_tick_at = 0.0
        self.last_stride_at = 0.0
        self.last_lease = 0.0
        self.ticks = 0
        self.errors = 0
        self.lock = asyncio.Lock()
        self.fast_forward_ticks = 0
        self.fast_forward_days = 0

    async def start(self) -> None:
        await blocking(store.ensure_world, settings.seed)
        for _ in range(30):
            if await blocking(store.acquire_lease, self.owner):
                break
            log.warning("another simulation holds the lease; waiting")
            await asyncio.sleep(1)
        else:
            raise RuntimeError("另一个模拟进程正在运行")
        self.world, self.seq = await blocking(store.load_world)
        self.last_tick_at = self.last_stride_at = time.monotonic()
        self.running = True
        log.info("simulation ready at tick %s (seq %s)", self.world["tick"], self.seq)

    async def stop(self) -> None:
        self.running = False
        self.wake.set()
        await blocking(store.release_lease, self.owner)

    def poke(self) -> None:
        """Embedded API calls this after writing a command so it is handled at once."""
        self.wake.set()

    async def run(self) -> None:
        while self.running:
            due = 0.0 if self.fast_forward_ticks else (0.25 if self.paused else
                                                       self.last_tick_at + self.tick_seconds - time.monotonic())
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=max(0.0, min(due, 0.25)))
            except asyncio.TimeoutError:
                pass
            self.wake.clear()
            if not self.running:
                break
            try:
                await self.step()
            except Exception:  # pragma: no cover - logged and recovered from the log
                self.errors += 1
                log.exception("simulation step failed; reloading world from the event log")
                self.world, self.seq = await blocking(store.load_world)
                await asyncio.sleep(1)

    async def step(self, *, force_tick: bool = False) -> int:
        """Process pending commands and, if due, one tick.  Returns the new head seq."""
        async with self.lock:
            return await self._step(force_tick)

    async def _step(self, force_tick: bool) -> int:
        batches: list[store.Batch] = []
        results: list[tuple[int, str, dict | None, str | None]] = []
        pending = await blocking(store.pending)
        reset = next(((cid, p) for cid, p in pending if p.get("type") == "reset"), None)
        if reset is not None:
            cid, _payload = reset
            others = [c for c, _ in pending if c != cid]
            self.world, self.seq = await blocking(
                store.archive_and_reset, settings.seed, cid, others, self.owner)
            return self.seq
        for cid, payload in pending:
            if payload.get("type") == "fast_forward":
                days = payload.get("days")
                if type(days) is int and 1 <= days <= settings.fast_forward_max_days:
                    self.fast_forward_ticks += days * balance.time.ticks_per_day
                    self.fast_forward_days += days
                    results.append((cid, "applied", {"queued_ticks": days * balance.time.ticks_per_day}, None))
                else:
                    results.append((cid, "rejected", None, f"快进天数应为1至{settings.fast_forward_max_days}之间的整数"))
                continue
            try:
                result = execute(self.world, payload)
            except RuleError as error:
                results.append((cid, "rejected", None, str(error)))
                continue
            except Exception as error:  # malformed payloads must never stop the town
                log.exception("command %s crashed", cid)
                results.append((cid, "rejected", None, f"命令处理失败：{type(error).__name__}"))
                continue
            batches.append(store.Batch(result.events, cid))
            results.append((cid, "applied", _jsonable(result.value), None))
        snapshot = None
        now = time.monotonic()
        if force_tick or (not self.paused and now - self.last_tick_at >= self.tick_seconds):
            self.last_tick_at = now
            result = execute(self.world, {"type": "tick", "walk": False})
            batches.append(store.Batch(result.events))
            self.ticks += 1
            if self.world["tick"] % settings.snapshot_every_ticks == 0 or clock.is_midnight(self.world["tick"]):
                snapshot = copy_world(self.world)
        # Movement is authoritative and logged, but never advances needs, sleep or the day.
        # No catch-up burst after suspension/restart. Commands still drain every <=250 ms.
        if not self.paused and now - self.last_stride_at >= settings.stride_seconds:
            self.last_stride_at = now
            if any(a["path"] for a in self.world["agents"].values()):
                result = execute(self.world, {"type": "stride"})
                batches.append(store.Batch(result.events))
                if snapshot is not None:
                    snapshot = copy_world(self.world)
        # Fast-forward: run queued days through the ordinary tick command (full
        # simulation including movement), one game day per step, so commits and
        # frames stay bounded.  Deterministic: same events as live ticking.
        if self.fast_forward_ticks:
            per_step = 4 * balance.time.ticks_per_day
            for _ in range(min(per_step, self.fast_forward_ticks)):
                self.fast_forward_ticks -= 1
                result = execute(self.world, {"type": "tick"})
                batches.append(store.Batch(result.events))
                self.ticks += 1
                if self.world["tick"] % settings.snapshot_every_ticks == 0 or \
                        clock.is_midnight(self.world["tick"]):
                    snapshot = copy_world(self.world)
            if not self.fast_forward_ticks:
                days = self.fast_forward_days
                self.fast_forward_days = 0
                batches.append(store.Batch([{
                    "type": "fast_forward.done", "tick": self.world["tick"], "actor": None,
                    "text": f"时间快进完成，小镇已推进约{days}天",
                    "data": {"days": days}, "ops": [],
                }]))
        if not batches and not results:
            await self._renew()
            return self.seq
        self.seq = await blocking(store.commit, batches, results, snapshot, self.owner)
        await self._renew()
        events = [e for b in batches for e in b.events]
        for listener in self.listeners:
            try:
                await listener(events)
            except Exception:  # pragma: no cover
                log.exception("listener failed")
        return self.seq

    async def _renew(self) -> None:
        if time.monotonic() - self.last_lease > 5:
            self.last_lease = time.monotonic()
            if not await blocking(store.acquire_lease, self.owner):
                log.error("lost the simulation lease; stopping")
                self.running = False


def _jsonable(value: object) -> dict | None:
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    if isinstance(value, (list, tuple)):
        return {"items": list(value)}
    return {"value": value if isinstance(value, (str, int, float, bool)) else str(value)}
