"""Event log, snapshots and the command inbox (synchronous; call via `blocking`)."""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, func, or_, select

from ..infra.config import ROOT, settings
from ..infra.db import Session
from ..infra.models import Command, EventRow, Lease, Snapshot
from ..kernel import copy_world, new_world, replay

FEED_HIDDEN = frozenset({"tick", "tick.end", "sys", "sys.error", "think.request"})
# Events only their actor may read (plans, twin requests, contract and failure details).
OWNER_ONLY = frozenset({"plan", "plan.paused", "plan.finished", "contract", "twin.ask", "twin.approved",
                        "twin.rejected", "twin.undo", "action.blocked", "think"})
SHARED_TYPES = ("action.done", "book.trade", "family.dinner", "festival", "flood")


@dataclass
class Batch:
    events: list[dict]
    command_id: int | None = None


def head_seq() -> int:
    with Session() as db:
        return db.scalar(select(func.max(EventRow.seq))) or 0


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
           snapshot: dict | None, require_owner: str | None = None) -> int:
    """Persist events, command outcomes and an optional snapshot in one transaction.

    With `require_owner`, the commit is refused unless the simulation lease is
    still held by that owner, so two hosts can never interleave events from
    divergent worlds into one log (single-writer guarantee).
    """
    with Session() as db:
        if require_owner is not None:
            lease = db.get(Lease, 1)
            if lease is None or lease.owner != require_owner:
                raise RuntimeError("模拟进程租约已失效，提交被拒绝")
        last = db.scalar(select(func.max(EventRow.seq))) or 0
        seq_by_command: dict[int, int] = {}
        for batch in batches:
            for e in batch.events:
                last += 1
                db.add(EventRow(seq=last, tick=e["tick"], type=e["type"], actor=e["actor"], text=e["text"],
                                data=e["data"], ops=e["ops"], command_id=batch.command_id))
            if batch.command_id is not None:
                seq_by_command[batch.command_id] = last
        for cid, status, result, error in results:
            row = db.get(Command, cid)
            if row:
                row.status, row.result, row.error = status, result, error
                row.seq = seq_by_command.get(cid, last)
        if snapshot is not None:
            db.merge(Snapshot(seq=last, tick=snapshot["tick"], state=snapshot))
        db.commit()
        return last


def submit(payload: dict, user_id: str | None = None) -> int:
    with Session() as db:
        row = Command(payload=payload, user_id=user_id)
        db.add(row)
        db.commit()
        return row.id


def pending(limit: int = 50) -> list[tuple[int, dict]]:
    with Session() as db:
        rows = db.scalars(select(Command).where(Command.status == "pending").order_by(Command.id).limit(limit))
        return [(r.id, r.payload) for r in rows]


def command(cid: int) -> Command | None:
    with Session() as db:
        return db.get(Command, cid)


def prune_commands(older_than: float = 3600) -> None:
    with Session() as db:
        db.execute(delete(Command).where(Command.status != "pending", Command.created < time.time() - older_than))
        db.commit()


def archive_and_reset(seed: int, reset_cid: int | None = None,
                       others: list[int] | None = None, require_owner: str | None = None) -> tuple[dict, int]:
    """Archive the current database, clear the event log and seed a fresh world.

    Returns (world, seq).  The fresh snapshot keeps a strictly increasing seq
    (old head + 1) so live clients never see a backwards jump.  The reset
    command row is marked applied and any other pending rows are rejected in
    the same transaction, so no submitter is left waiting forever.
    """
    url = settings.database_url or ""
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///"):]
        src = Path(raw) if Path(raw).is_absolute() else ROOT / raw
        if src.exists():
            dest_dir = src.parent / "archive"
            dest_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            dest = dest_dir / f"{src.stem}-{stamp}.db"
            live = sqlite3.connect(src)
            try:
                live.backup(sqlite3.connect(dest))
            finally:
                live.close()
    world = new_world(seed)
    pending_ids = ([reset_cid] if reset_cid is not None else []) + (others or [])
    with Session() as db:
        if require_owner is not None:
            lease = db.get(Lease, 1)
            if lease is None or lease.owner != require_owner:
                raise RuntimeError("模拟进程租约已失效，提交被拒绝")
        last = db.scalar(select(func.max(EventRow.seq))) or 0
        for cid in others or []:
            row = db.get(Command, cid)
            if row:
                row.status, row.result, row.error = "rejected", None, "小镇已重新开档"
        if reset_cid is not None:
            row = db.get(Command, reset_cid)
            if row:
                row.status, row.result, row.error, row.seq = "applied", {"reset": True}, None, last + 1
        # Prune history rows, but keep the rows being answered this transaction
        # so their submitters can read the outcome.
        db.execute(delete(Command).where(Command.status != "pending", Command.id.not_in(pending_ids)))
        db.execute(delete(EventRow))
        db.execute(delete(Snapshot))
        db.add(Snapshot(seq=last + 1, tick=0, state=world))
        db.commit()
        return world, last + 1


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
    with Session() as db:
        row = db.get(Lease, 1)
        now = time.time()
        if row is None:
            db.add(Lease(id=1, owner=owner, expires=now + ttl))
        elif row.owner == owner or row.expires < now:
            row.owner, row.expires = owner, now + ttl
        else:
            return False
        db.commit()
        return True


def release_lease(owner: str) -> None:
    with Session() as db:
        row = db.get(Lease, 1)
        if row and row.owner == owner:
            row.expires = 0
            db.commit()
