"""Deterministic famine scenario: run N days and print the chain's timeline.

Run from ``backend/`` with ``python -m evals.famine_eval``.  The evaluator
uses the real kernel and seeded residents; it does not call an AI provider.

``--force`` starts a drought on day 1 by writing the director flag directly
into the fresh world, so the scenario runs even if no drought card is drawn;
otherwise the chain depends on the seeded card draws (also deterministic).

``--dry`` keeps the weather rain-free for the whole run (the midnight weather
draw is stubbed), so the chain is guaranteed to progress to shortage/crisis
and back.  Combine with ``--force`` for the full scenario.

Example:
    python -m evals.famine_eval --days 20 --seed 20261215 --force --dry
"""

from __future__ import annotations

import argparse
import json
from time import perf_counter

from app.kernel import execute, new_world
from app.kernel.world import money

TICKS_PER_DAY = 144
FAMINE_EVENTS = {
    "famine.begin", "famine.shortage", "famine.crisis", "famine.recovery",
    "famine.end", "famine.conflict", "famine.refugee", "famine.plague",
    "famine.relief", "drought.end", "hall.closed",
}


def run_seed(seed: int, days: int, *, force: bool, dry: bool = False) -> dict:
    world = new_world(seed)
    if dry:
        from app.kernel.rules import weather as weather_mod

        def no_rain(tx, rand):
            tx.set(["weather"], "cloudy")

        weather_mod.advance_climate = no_rain
    if force:
        world["director"]["drought"] = True
    initial_money = money(world)
    initial_treasury = world["treasury"]
    timeline: list[dict] = []
    phases: list[dict] = []
    grain_min = world["market"]["stock"].get("grain", 0)
    grain_buy_max = 0
    last_phase = None
    started = perf_counter()

    from app.kernel.rules.market import quote

    for t in range(1, days * TICKS_PER_DAY + 1):
        result = execute(world, {"type": "tick"})
        f = world["director"].get("famine")
        phase = f["phase"] if f else None
        if phase != last_phase:
            phases.append({"day": t // TICKS_PER_DAY + 1, "phase": phase})
            last_phase = phase
        grain_min = min(grain_min, world["market"]["stock"].get("grain", 0))
        grain_buy_max = max(grain_buy_max, quote(world, "grain", "buy"))
        for event in result.events:
            if event["type"] in FAMINE_EVENTS and event["text"]:
                timeline.append({
                    "day": event["tick"] // TICKS_PER_DAY + 1,
                    "type": event["type"],
                    "text": event["text"],
                })

    if money(world) != initial_money:
        raise RuntimeError(f"seed {seed}: closed-economy cash changed")
    f = world["director"].get("famine")
    return {
        "seed": seed,
        "days": days,
        "force": force,
        "elapsed_seconds": round(perf_counter() - started, 2),
        "famine_active": f is not None,
        "final_phase": f["phase"] if f else None,
        "phase_timeline": phases,
        "dry_days": f["dry_days"] if f else 0,
        "plague_risk": f["plague_risk"] if f else 0,
        "treasury_start": initial_treasury,
        "treasury_end": world["treasury"],
        "grain_stock_min": grain_min,
        "grain_buy_price_max": grain_buy_max,
        "hunger": {aid: a["hunger"] for aid, a in sorted(world["agents"].items())},
        "mood": {aid: a["mood"] for aid, a in sorted(world["agents"].items())},
        "money_conserved": True,
        "timeline": timeline,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=20)
    parser.add_argument("--seed", type=int, default=20261215)
    parser.add_argument("--force", action="store_true", help="force a drought on day 1")
    parser.add_argument("--dry", action="store_true", help="keep weather rain-free for the whole run")
    args = parser.parse_args()
    print(json.dumps(run_seed(args.seed, args.days, force=args.force, dry=args.dry),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
