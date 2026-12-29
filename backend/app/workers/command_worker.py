"""CommandWorker: the single writer.  Drains the command inbox, advances the clock, persists.

Embedded mode runs it as a task inside the API process; external mode runs it
alone with `python -m app.workers`.  Both use the same inbox and event log, so API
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
from ..domain import RuleError, copy_world, execute
from ..domain import clock
from ..domain.balance import balance
from ..repositories import event_store

log = logging.getLogger("town.command_worker")
Listener = Callable[[list[dict]], Awaitable[None]]


class CommandWorker:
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
        await blocking(event_store.ensure_world, settings.seed)
        for _ in range(30):
            if await blocking(event_store.acquire_lease, self.owner):
                break
            log.warning("another worker holds the lease; waiting")
            await asyncio.sleep(1)
        else:
            raise RuntimeError("已有业务 Worker 持有写入租约")
        try:
            await self.restore()
        except BaseException:
            await blocking(event_store.release_lease, self.owner)
            raise
        self.last_tick_at = self.last_stride_at = time.monotonic()
        self.running = True
        log.info("Command worker ready at tick %s (seq %s)", self.world["tick"], self.seq)

    async def stop(self) -> None:
        self.running = False
        self.wake.set()
        await blocking(event_store.release_lease, self.owner)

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
                log.exception("Worker step failed; reloading world from the event log")
                await asyncio.sleep(1)

    async def restore(self):
        self.world, self.seq = await blocking(event_store.load_world)
        self.fast_forward_ticks, self.fast_forward_days = await blocking(event_store.progress)

    async def consume(self, cid: int):
        # An ID is a wake-up for the ordered prefix. Redelivery after commit is a no-op.
        while self.running:
            row = await blocking(event_store.command, cid)
            if not row or row.status != "pending":
                return
            await self.step(through=cid)
        raise RuntimeError("Worker 已停止")

    async def step(self, *, force_tick: bool = False, through: int | None = None) -> int:
        async with self.lock:
            try:
                await self._renew()
                if not self.running:
                    raise RuntimeError("后台处理器未持有写入租约")
                if self.world is None:
                    await self.restore()
                return await self._step(force_tick, through)
            except Exception:
                # A DB error can leave changes on the private working copy. Never reuse it.
                self.world = None
                raise

    async def _step(self, force_tick: bool, through: int | None) -> int:
        batches: list[event_store.Batch] = []
        results: list[tuple[int, str, dict | None, str | None]] = []
        pending = []
        if through is not None or not settings.amqp_url:
            pending = await blocking(event_store.pending, 50, through)
        if pending and pending[0][1].get("type") == "reset":
            self.world, self.seq = await blocking(event_store.reset_world, settings.seed, pending[0][0], self.owner)
            self.fast_forward_ticks = self.fast_forward_days = 0
            return self.seq
        for cid, payload in pending:
            if payload.get("type") == "reset":
                break
            if payload.get("type") == "fast_forward":
                days = payload.get("days")
                if type(days) is int and 1 <= days <= settings.fast_forward_max_days:
                    self.fast_forward_ticks += days * balance.time.ticks_per_day
                    self.fast_forward_days += days
                    self.wake.set()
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
            batches.append(event_store.Batch(result.events, cid))
            results.append((cid, "applied", _jsonable(result.value), None))
        # A snapshot belongs to the final event of its own tick, not the batch tail.
        def append_tick(*, walk):
            result = execute(self.world, {"type": "tick", "walk": walk})
            self.ticks += 1
            tick = self.world["tick"]
            snapshot = None
            if tick % settings.snapshot_every_ticks == 0 or clock.is_midnight(tick):
                snapshot = copy_world(self.world)
            batches.append(event_store.Batch(result.events, snapshot=snapshot))

        now = time.monotonic()
        if force_tick or (not self.fast_forward_ticks and not self.paused and
                          now - self.last_tick_at >= self.tick_seconds):
            self.last_tick_at = now
            append_tick(walk=False)
        # Movement is authoritative and logged, but never advances needs, sleep or the day.
        # No catch-up burst after suspension/restart. Commands still drain every <=250 ms.
        if not self.fast_forward_ticks and not self.paused and now - self.last_stride_at >= settings.stride_seconds:
            self.last_stride_at = now
            if any(a["path"] for a in self.world["agents"].values()):
                result = execute(self.world, {"type": "stride"})
                batches.append(event_store.Batch(result.events))
        # During fast-forward only the batched clock advances business time and movement.
        if self.fast_forward_ticks and through is None:
            per_step = 24 if settings.amqp_url else 4 * balance.time.ticks_per_day
            for _ in range(min(per_step, self.fast_forward_ticks)):
                self.fast_forward_ticks -= 1
                append_tick(walk=True)
            if not self.fast_forward_ticks:
                self.last_tick_at = self.last_stride_at = time.monotonic()
                days = self.fast_forward_days
                self.fast_forward_days = 0
                batches.append(event_store.Batch([{
                    "type": "fast_forward.done", "tick": self.world["tick"], "actor": None,
                    "text": f"时间快进完成，小镇已推进约{days}天",
                    "data": {"days": days}, "ops": [],
                }]))
        if not batches and not results:
            return self.seq
        self.seq = await blocking(event_store.commit, batches, results, self.owner,
                                  (self.fast_forward_ticks, self.fast_forward_days))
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
            if not await blocking(event_store.acquire_lease, self.owner):
                log.error("lost the worker lease; stopping")
                self.running = False


def _jsonable(value: object) -> dict | None:
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    if isinstance(value, (list, tuple)):
        return {"items": list(value)}
    return {"value": value if isinstance(value, (str, int, float, bool)) else str(value)}
