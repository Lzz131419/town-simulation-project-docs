"""Golden replay: a fixed three-day scenario whose event log must not drift.

If you change rules on purpose, regenerate the expectation and review the
count differences it prints:

    cd backend && python -m tests.golden update
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from app.kernel import RuleError, copy_world, execute, new_world, replay

EXPECTED = Path(__file__).with_name("golden_expected.json")

# (at tick, command) — applied just before the given tick is run.
SCRIPT: list[tuple[int, dict]] = [
    (0, {"type": "presence", "agent": "wangjue", "away": False}),
    (0, {"type": "presence", "agent": "zhangguo", "away": False}),
    (0, {"type": "act", "agent": "wangjue", "action": {"type": "fish"}}),
    (0, {"type": "act", "agent": "zhangguo", "action": {"type": "chop"}}),
    (12, {"type": "act", "agent": "wangjue", "action": {"type": "grill"}}),
    (20, {"type": "book.post", "agent": "zhangguo", "side": "ask", "item": "wood", "price": 4, "qty": 2}),
    (21, {"type": "book.post", "agent": "wangjue", "side": "bid", "item": "wood", "price": 5, "qty": 1}),
    (24, {"type": "propose", "agent": "wangjue",
          "proposal": {"kind": "fund", "project": "dock", "amount": 120, "reason": "想去泛舟"}}),
    (25, {"type": "vote", "agent": "zhangguo", "proposal": 1, "choice": "yes"}),
    (30, {"type": "plan", "agent": "zhangguo", "steps": [{"type": "farm"}, {"type": "bake"}, {"type": "rest"}]}),
    (30, {"type": "control", "agent": "zhangguo", "mode": "plan"}),
    (40, {"type": "say", "agent": "wangjue", "text": "今晚河上有雾！"}),
    (60, {"type": "presence", "agent": "wangjue", "away": True}),
    (80, {"type": "contract", "agent": "wangjue", "contract": {"reserve": 30, "never_sell": ["meal"]}}),
    (200, {"type": "presence", "agent": "wangjue", "away": False}),
    (201, {"type": "wake", "agent": "wangjue"}),
    (201, {"type": "act", "agent": "wangjue", "action": {"type": "deliver", "item": "bread"}}),
    (300, {"type": "intent", "agent": "npc-2", "summary": "多砍木头",
           "calls": [{"tool": "focus", "args": {"action": "chop", "hours": 6}}]}),
]
TICKS = 432  # three days


def run() -> tuple[dict, list[dict], dict]:
    world = new_world(2026)
    start = copy_world(world)
    events: list[dict] = []
    pending = sorted(SCRIPT, key=lambda s: s[0])
    for t in range(TICKS):
        while pending and pending[0][0] <= t:
            _, cmd = pending.pop(0)
            try:
                events.extend(execute(world, cmd).events)
            except RuleError as error:
                events.append({"type": "rejected", "text": str(error), "data": cmd, "ops": [], "tick": t, "actor": None})
        events.extend(execute(world, {"type": "tick"}).events)
    replayed = replay(start, [e for e in events if e["type"] != "rejected"])
    return world, events, replayed


def digest(world: dict, events: list[dict]) -> dict:
    def h(obj) -> str:
        return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return {
        "events": len(events),
        "events_hash": h([[e["type"], e["actor"], e["text"], e["data"], e["ops"]] for e in events]),
        "world_hash": h(world),
        "tick": world["tick"],
        "treasury": world["treasury"],
        "counts": dict(sorted(Counter(e["type"] for e in events).items())),
    }


if __name__ == "__main__":  # pragma: no cover
    world, events, replayed = run()
    assert replayed == world
    new = digest(world, events)
    if len(sys.argv) > 1 and sys.argv[1] == "update":
        old = json.loads(EXPECTED.read_text()) if EXPECTED.exists() else {"counts": {}}
        for k in sorted(set(old["counts"]) | set(new["counts"])):
            if old["counts"].get(k) != new["counts"].get(k):
                print(f"{k}: {old['counts'].get(k)} -> {new['counts'].get(k)}")
        EXPECTED.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n")
        print("updated", EXPECTED.name)
    else:
        print(json.dumps(new, ensure_ascii=False, indent=2))
