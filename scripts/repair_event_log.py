#!/usr/bin/env python3
"""Repair a town database whose event log interleaved two divergent worlds.

Background: if two simulation hosts ever run against one database (orphaned
Windows child processes, an old dev server on port 8765), their commits
interleave in the shared `events` table.  Replay then fails mid-log with
"物资不足" and the API mirror bricks.

The repair keeps the longest consistent prefix (the world whose events are
tick-monotonic from the earliest snapshot) and drops everything after the
first tick regression.  A full backup is written to .local/archive BEFORE any
row is deleted, so the operation is reversible.

Usage:
    python scripts/repair_event_log.py --source .local/town-v3.db
"""

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.kernel import replay  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Repair an interleaved town event log")
    ap.add_argument("--source", required=True, help="path to the SQLite database to repair")
    ap.add_argument("--no-backup", action="store_true", help="skip the archive backup (not recommended)")
    args = ap.parse_args()
    src = Path(args.source)
    if not src.exists():
        print(f"source not found: {src}", file=sys.stderr)
        return 2

    # 1. Reversible backup first.
    if not args.no_backup:
        dest_dir = src.parent / "archive"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"repair-{src.stem}-{time.strftime('%Y%m%d-%H%M%S')}.db"
        live = sqlite3.connect(src)
        try:
            live.backup(sqlite3.connect(dest))
            print(f"backup written: {dest}")
        finally:
            live.close()

    db = sqlite3.connect(src)

    # 2. Genesis snapshot and the longest tick-monotonic prefix.
    snap = db.execute("select seq, tick from snapshots order by seq limit 1").fetchone()
    if snap is None:
        print("no snapshots found; nothing to repair", file=sys.stderr)
        return 2
    rows = db.execute("select seq, tick from events where seq > ? order by seq", (snap[0],)).fetchall()
    max_tick = snap[1]
    cutoff = None
    for seq, tick in rows:
        if tick < max_tick:
            cutoff = seq
            break
        max_tick = max(max_tick, tick)
    if cutoff is None:
        print("event log is already tick-monotonic; nothing to repair")
        db.close()
        return 0
    dropped = db.execute("select count(*) from events where seq >= ?", (cutoff,)).fetchone()[0]
    print(f"first tick regression at seq {cutoff}; dropping {dropped} events "
          f"(kept world ends at tick {max_tick})")

    # 3. Delete the divergent tail and any snapshots beyond it.
    db.execute("delete from events where seq >= ?", (cutoff,))
    db.execute("delete from snapshots where seq >= ?", (cutoff,))
    db.commit()
    db.execute("pragma wal_checkpoint(TRUNCATE)")
    db.commit()

    # 4. Verify the repaired log replays cleanly from genesis to the end.
    snap = db.execute("select seq, state from snapshots order by seq limit 1").fetchone()
    world = json.loads(snap[1])
    n = 0
    try:
        for (seq, ops) in db.execute("select seq, ops from events where seq > ? order by seq", (snap[0],)):
            replay(world, [{"ops": json.loads(ops)}])
            n += 1
    except Exception as ex:  # pragma: no cover - the repair missed something
        print(f"REPAIR VERIFY FAILED at seq {seq}: {ex}", file=sys.stderr)
        db.close()
        return 3
    db.close()
    print(f"repair verified: {n} events replayed, world at tick {world['tick']}, "
          f"{len(world['agents'])} residents")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
