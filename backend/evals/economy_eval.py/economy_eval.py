"""Deterministic long-run evaluation for the unattended town economy.

Run from ``backend/`` with ``python -m evals.economy_eval``.  The evaluator
uses the real kernel and seeded residents; it does not call an AI provider.
"""

from __future__ import annotations

import argparse
import json
from time import perf_counter

from app.kernel import execute, new_world
from app.kernel.world import money

TICKS_PER_DAY = 144


def run_seed(seed: int, days: int) -> dict:
    world = new_world(seed)
    initial_money = money(world)
    initial_treasury = world["treasury"]
    treasury_min = world["treasury"]
    project_days: dict[str, int] = {}
    produced: dict[str, int] = {}
    contributions: dict[str, dict[str, int]] = {}
    started = perf_counter()

    for _ in range(days * TICKS_PER_DAY):
        result = execute(world, {"type": "tick"})
        treasury_min = min(treasury_min, world["treasury"])
        for event in result.events:
            data = event["data"]
            if event["type"] == "action.done":
                for item, quantity in data.get("gains", {}).items():
                    produced[item] = produced.get(item, 0) + quantity
                if "project" in data and "item" in data:
                    project = data["project"]
                    item = data["item"]
                    bucket = contributions.setdefault(project, {})
                    bucket[item] = bucket.get(item, 0) + data.get("qty", 0)
            elif event["type"] == "project.completed":
                project_days[event["data"]["project"]] = event["tick"] // TICKS_PER_DAY + 1

    if money(world) != initial_money:
        raise RuntimeError(f"seed {seed}: closed-economy cash changed")

    return {
        "seed": seed,
        "days": days,
        "elapsed_seconds": round(perf_counter() - started, 2),
        "treasury_start": initial_treasury,
        "treasury_end": world["treasury"],
        "treasury_min": treasury_min,
        "projects_completed": project_days,
        "project_contributions": contributions,
        "produced": {item: produced[item] for item in sorted(produced)},
        "market_stock": {
            item: world["market"]["stock"][item] for item in ("flax", "cloth", "wood")
        },
        "resident_stock": {
            item: sum(agent["inventory"].get(item, 0) for agent in world["agents"].values())
            for item in ("flax", "cloth", "wood")
        },
        "money_conserved": initial_money == world["money_total"],
    }


def run(days: int, seeds: list[int]) -> list[dict]:
    if days < 1:
        raise ValueError("days must be positive")
    if not seeds:
        raise ValueError("provide at least one seed")
    return [run_seed(seed, days) for seed in seeds]


if __name__ == "__main__":  # pragma: no cover - command-line entry point
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=60,
                        help="simulated unattended days (default: 60)")
    parser.add_argument("--seeds", type=int, nargs="+", default=[7, 42],
                        help="deterministic world seeds")
    args = parser.parse_args()
    reports = run(args.days, args.seeds)
    for report in reports:
        print(json.dumps(report, ensure_ascii=False))
