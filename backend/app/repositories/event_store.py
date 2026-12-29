"""Event log, snapshots and the command inbox (synchronous; call via `blocking`)."""

from __future__ import annotations

import time
from dataclasses import dataclass

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError

from ..infra import db_events, delivery
from ..infra.config import settings
from ..infra.db import Session
from ..infra.models import Archive, Command, EventRow, Job, WorkerLease, Newspaper, Snapshot
from ..domain import copy_world, new_world, replay

FEED_HIDDEN = frozenset({"tick", "tick.end", "sys", "sys.error", "think.request"})
# Events only their actor may read (plans, twin requests, contract and failure details).
OWNER_ONLY = frozenset({"plan", "plan.paused", "plan.finished", "contract", "twin.ask", "twin.approved",
                        "twin.rejected", "twin.undo", "action.blocked", "think"})
SHARED_TYPES = ("action.done", "book.trade", "family.dinner", "festival", "flood")


@dataclass
class Batch:
    events: list[dict]
    command_id: int | None = None
    snapshot: dict | None = None


def _head(db):
    return db.scalar(select(func.max(EventRow.seq))) or db.scalar(select(func.max(Snapshot.seq))) or 0


def head_seq() -> int:
    with Session() as db:
        return _head(db)


def writer_active() -> bool:
    with Session() as db:
        lease = db.get(WorkerLease, 1)
        return bool(lease and lease.expires > time.time())


def progress():
    with Session() as db:
        row = db.get(WorkerLease, 1)
        return (row.remaining, row.days) if row else (0, 0)


def _assert_writer(db, owner):
    row = db.get(WorkerLease, 1, with_for_update=True)
    if row is None or row.owner != owner or row.expires <= time.time():
        raise RuntimeError("模拟进程租约已失效，提交被拒绝")
    return row


def ensure_world(seed: int) -> None:
    """Create the genesis snapshot (seq 0) for an empty database."""
    with Session() as db:
        if db.scalar(select(func.count()).select_from(Snapshot)):
            return
        db.add(Snapshot(seq=0, tick=0, state=new_world(seed)))
        db.commit()


def load_world(at_seq: int | None = None) -> tuple[dict, int]:
    """Latest snapshot at or before `at_seq`, then replay the following events."""
    with Session() as db:
        q = select(Snapshot).order_by(Snapshot.seq.desc())
        if at_seq is not None:
            q = q.where(Snapshot.seq <= at_seq)
        snap = db.scalars(q.limit(1)).first()
        if snap is None:
            raise RuntimeError("世界尚未初始化")
        world = copy_world(snap.state)
        seq = snap.seq
        q = select(EventRow).where(EventRow.seq > seq).order_by(EventRow.seq)
        if at_seq is not None:
            q = q.where(EventRow.seq <= at_seq)
        for row in db.scalars(q).yield_per(2000):
            replay(world, [{"ops": row.ops}])
            seq = row.seq
    return world, seq


def state_at_tick(tick: int) -> tuple[dict, int]:
    """Rebuild the world as it was at the end of `tick` (for the history scrubber)."""
    with Session() as db:
        snap = db.scalars(select(Snapshot).where(Snapshot.tick <= tick).order_by(Snapshot.seq.desc()).limit(1)).first()
        if snap is None:
            snap = db.scalars(select(Snapshot).order_by(Snapshot.seq).limit(1)).first()
        world = copy_world(snap.state)
        seq = snap.seq
        q = select(EventRow).where(EventRow.seq > snap.seq, EventRow.tick <= tick).order_by(EventRow.seq)
        for row in db.scalars(q).yield_per(2000):
            replay(world, [{"ops": row.ops}])
            seq = row.seq
    return world, seq


def tick_range() -> dict:
    with Session() as db:
        first = db.scalar(select(func.min(Snapshot.tick))) or 0
        last = db.scalar(select(func.max(EventRow.tick))) or first
        snaps = list(db.scalars(select(Snapshot.tick).order_by(Snapshot.tick)))
    return {"first": first, "last": last, "snapshots": snaps}


def commit(batches: list[Batch], results: list[tuple[int, str, dict | None, str | None]],
           require_owner: str | None = None,
           progress_state: tuple[int, int] | None = None) -> int:
    """Persist events, command outcomes and tick-aligned snapshots in one transaction.

    With `require_owner`, the commit is refused unless the simulation lease is
    still held by that owner, so two hosts can never interleave events from
    divergent worlds into one log (single-writer guarantee).
    """
    with Session() as db:
        if require_owner is not None:
            lease = _assert_writer(db, require_owner)
            if progress_state is not None:
                lease.remaining, lease.days = progress_state
        last = _head(db)
        seq_by_command: dict[int, int] = {}
        new_tasks = False
        for batch in batches:
            for e in batch.events:
                last += 1
                if settings.amqp_url and e["type"] == "day":
                    new_tasks = True
                    db.add(Job(kind="paper", payload={"day": e["data"]["day"], "tick": e["tick"], "seq": last}))
                db.add(EventRow(seq=last, tick=e["tick"], type=e["type"], actor=e["actor"], text=e["text"],
                                data=e["data"], ops=e["ops"], command_id=batch.command_id))
            if batch.snapshot is not None:
                db.add(Snapshot(seq=last, tick=batch.snapshot["tick"], state=batch.snapshot))
            if batch.command_id is not None:
                seq_by_command[batch.command_id] = last
        for cid, status, result, error in results:
            row = db.get(Command, cid)
            if not row or row.status != "pending":
                raise RuntimeError("命令已处理，放弃本次重复提交")
            row.finished = time.time()
            row.status, row.result, row.error = status, result, error
            row.seq = seq_by_command.get(cid, last)
            if "_job" in row.payload:
                task = db.get(Job, row.payload["_job"], with_for_update=True)
                if task and task.status == "submitted":
                    task.finished, task.error = row.finished, error
                    task.status = "done" if status == "applied" else "rejected"
                    if error:
                        task.result = None
        if new_tasks:
            db_events.notify(db, db_events.OUTBOX)
        if batches:
            db_events.notify(db, db_events.EVENTS)
        db.commit()
        return last


def submit(payload: dict, user_id: str | None = None, request_key: str | None = None) -> int:
    return delivery.submit(Command, user_id, payload, request_key)


def pending(limit: int = 50, through: int | None = None) -> list[tuple[int, dict]]:
    with Session() as db:
        query = select(Command).where(Command.status == "pending")
        if through is not None:
            query = query.where(Command.id <= through)
        rows = db.scalars(query.order_by(Command.id).limit(limit))
        return [(r.id, r.payload) for r in rows]


def command(cid: int) -> Command | None:
    with Session() as db:
        return db.get(Command, cid)


def reset_world(seed: int, reset_cid: int, owner: str) -> tuple[dict, int]:
    """Start a fresh event stream. No rollback copies. Keep request keys as retry fences."""
    world = new_world(seed)
    with Session.begin() as db:
        lease = _assert_writer(db, owner)
        lease.remaining, lease.days = 0, 0
        head = _head(db) + 1
        db.execute(update(Command).where(Command.status == "pending", Command.id != reset_cid)
                   .values(status="rejected", finished=time.time(), error="小镇已重新开档", seq=head))
        db.execute(update(Job).where(Job.status.in_(("pending", "running", "submitted")))
                   .values(status="cancelled", token=None, finished=time.time(), error="小镇已重新开档"))
        row = db.get(Command, reset_cid, with_for_update=True)
        if not row or row.status != "pending":
            raise RuntimeError("重置命令已处理")
        row.status, row.result, row.seq, row.finished = "applied", {"reset": True}, head, time.time()
        for table in (EventRow, Snapshot, Newspaper, Archive):
            db.execute(delete(table))
        db.add(Snapshot(seq=head, tick=0, state=world))
        db_events.notify(db, db_events.EVENTS)
        return world, head


def events_after(seq: int, limit: int = 5000) -> list[dict]:
    with Session() as db:
        rows = db.scalars(select(EventRow).where(EventRow.seq > seq).order_by(EventRow.seq).limit(limit))
        return [row_to_event(r) for r in rows]


def row_to_event(r: EventRow, with_ops: bool = True) -> dict:
    out = {"seq": r.seq, "tick": r.tick, "type": r.type, "actor": r.actor, "text": r.text, "data": r.data}
    if with_ops:
        out["ops"] = r.ops
    return out


def feed(*, before: int | None = None, limit: int = 50, actor: str | None = None,
         types: list[str] | None = None, involving: str | None = None, since_tick: int | None = None,
         viewer: str | None = None) -> list[dict]:
    """Readable events for logs, digests and the newspaper (no ops, no tick noise).

    With a `viewer`, owner-only events of other residents are left out.
    """
    with Session() as db:
        q = select(EventRow).where(EventRow.type.not_in(FEED_HIDDEN), EventRow.text != "")
        if viewer is not None:
            q = q.where(or_(EventRow.type.not_in(OWNER_ONLY), EventRow.actor == viewer))
        if before:
            q = q.where(EventRow.seq < before)
        if actor:
            q = q.where(EventRow.actor == actor)
        if types:
            q = q.where(EventRow.type.in_(types))
        if since_tick is not None:
            q = q.where(EventRow.tick >= since_tick)
        if not involving:
            rows = list(db.scalars(q.order_by(EventRow.seq.desc()).limit(limit)))
            return [row_to_event(r, with_ops=False) for r in rows]
        own = list(db.scalars(q.where(EventRow.actor == involving).order_by(EventRow.seq.desc()).limit(limit)))
        shared = q.where(EventRow.type.in_(SHARED_TYPES), EventRow.actor != involving)
        others = [r for r in db.scalars(shared.order_by(EventRow.seq.desc()).limit(limit * 8))
                  if involving in _parties(row_to_event(r, with_ops=False))]
    rows = sorted(own + others, key=lambda r: -r.seq)[:limit]
    return [row_to_event(r, with_ops=False) for r in rows]


CHRONICLE_TYPES = frozenset({
    "famine.begin", "famine.shortage", "famine.crisis", "famine.recovery", "famine.end",
    "famine.conflict", "famine.refugee", "famine.plague", "famine.relief",
    "disaster.start", "disaster.peak", "disaster.recovery", "disaster.end",
    "disaster.flood.loss", "disaster.plague.risk", "disaster.snow.cold", "disaster.locust.swarm",
    "hall.closed", "project.completed", "festival", "festival.scheduled", "drought.end",
    "season", "fire.repaired", "fast_forward.done",
    "birth", "wedding", "death", "departure",
})
CHRONICLE_CARDS = frozenset({
    "drought", "fire", "flood", "festival", "newcomer", "flood_chain", "plague", "snow", "locust",
})


def chronicle(limit: int = 400) -> list[dict]:
    """The town chronicle: only events worth remembering, newest first.

    Daily noise (work, sleep, chatter) is left to the ordinary feed; the
    chronicle keeps disasters, famines, passed proposals, completed projects,
    festivals, season turns and time skips.  Daily cards count only when they
    are themselves notable (drought, fire, flood, festival, newcomer, chains).
    """
    with Session() as db:
        q = (select(EventRow)
             .where(EventRow.text != "", EventRow.type.in_(CHRONICLE_TYPES | {"card"}))
             .order_by(EventRow.seq.desc()).limit(limit * 2))
        rows = list(db.scalars(q))
    out: list[dict] = []
    for r in rows:
        if r.type == "card" and (r.data or {}).get("card") not in CHRONICLE_CARDS:
            continue
        if r.type == "hall.closed" and "未通过" in (r.text or ""):
            continue  # rejected proposals stay in the daily log
        out.append(row_to_event(r, with_ops=False))
        if len(out) >= limit:
            break
    return out


def _parties(e: dict) -> set[str]:
    d = e["data"] or {}
    found = {d.get(k) for k in ("partner", "buyer", "seller") if d.get(k)}
    found.update(d.get("participants") or [])
    found.update(d.get("members") or [])
    return found


def events_between(tick_from: int, tick_to: int, types: list[str] | None = None) -> list[dict]:
    with Session() as db:
        q = select(EventRow).where(EventRow.tick >= tick_from, EventRow.tick <= tick_to,
                                   EventRow.type.not_in(FEED_HIDDEN))
        if types:
            q = q.where(EventRow.type.in_(types))
        return [row_to_event(r, with_ops=False) for r in db.scalars(q.order_by(EventRow.seq))]


# --- single-writer lease ------------------------------------------------------------

def acquire_lease(owner: str, ttl: float = 15) -> bool:
    try:
        with Session.begin() as db:
            row = db.get(WorkerLease, 1, with_for_update=True)
            now = time.time()
            if row is None:
                db.add(WorkerLease(id=1, owner=owner, expires=now + ttl))
            elif row.owner == owner or row.expires < now:
                row.owner, row.expires = owner, now + ttl
            else:
                return False
        return True
    except IntegrityError:
        return False  # simultaneous first start, another instance inserted the singleton


def release_lease(owner: str) -> None:
    with Session.begin() as db:
        db.execute(update(WorkerLease).where(WorkerLease.id == 1, WorkerLease.owner == owner).values(expires=0))
