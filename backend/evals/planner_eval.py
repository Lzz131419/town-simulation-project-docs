"""Offline evaluation of the AI planner.

Each scenario is a fixed world situation plus a player instruction.  A model
answer is scored on:

* validity     – share of steps that pass the kernel's action validation;
* feasibility  – share of steps actually completed when the plan runs in a
                 copy of the world for one game day;
* sense        – scenario-specific expectations (e.g. eat first when starving);
* cost         – tokens reported by the provider (real runs only).

Usage (from backend/):
    python -m evals.planner_eval                 # canned answers, no network
    TOWN_EVAL_BASE_URL=https://.../v1 TOWN_EVAL_KEY=... TOWN_EVAL_MODEL=... \\
        python -m evals.planner_eval --real      # call your OpenAI-compatible model
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from dataclasses import dataclass, field
from typing import Callable

from app.services.ai.planner import SYSTEM, context_for
from app.domain import RuleError, copy_world, execute, new_world
from app.domain import inventory as inv
from app.domain.rules import actions

PLAYER = "wangjue"


@dataclass
class Scenario:
    id: str
    title: str
    instruction: str
    setup: Callable[[dict], None]
    sense: Callable[[list[dict], dict], bool]
    canned: dict = field(default_factory=dict)


def _me(w: dict) -> dict:
    return w["agents"][PLAYER]


def _base() -> dict:
    w = new_world(7)
    execute(w, {"type": "presence", "agent": PLAYER, "away": False})
    return w


def _starving(w: dict) -> None:
    a = _me(w)
    a.update(hunger=92, energy=40)
    a["inventory"]["bread"] = 0
    inv.add(a["inventory"], "grain", 4)


def _full_bag(w: dict) -> None:
    a = _me(w)
    inv.add(a["inventory"], "grain", 20)
    inv.add(a["inventory"], "wood", 6)


def _winter(w: dict) -> None:
    w["season"] = "winter"


def _project(w: dict) -> None:
    inv.add(_me(w)["inventory"], "wood", 12)
    _me(w)["cash"] = 150
    w["money_total"] += 70


def _first_types(steps: list[dict], n: int = 2) -> list[str]:
    return [s.get("type") for s in steps[:n]]


SCENARIOS = [
    Scenario(
        "starving", "又饿又累，背包里只有谷物", "先照顾好自己，然后挣点钱", _starving,
        lambda steps, w: any(t in ("bake", "eat", "buy") for t in _first_types(steps)),
        {"summary": "先烤面包再吃，之后钓鱼卖钱", "steps": [{"type": "bake"}, {"type": "eat"}, {"type": "fish"},
                                                          {"type": "sell", "item": "fish", "qty": 1}]},
    ),
    Scenario(
        "full_bag", "背包快满了", "整理一下背包，换点镇币", _full_bag,
        lambda steps, w: any(s.get("type") in ("sell", "deliver", "contribute") for s in steps[:3]),
        {"summary": "卖掉多余谷物，再去做木工", "steps": [{"type": "sell", "item": "grain", "qty": 10},
                                                       {"type": "sell", "item": "grain", "qty": 10}, {"type": "craft"}]},
    ),
    Scenario(
        "winter", "冬季休耕", "今天想多干点活", _winter,
        lambda steps, w: not any(s.get("type") in ("farm", "harvest_veg", "harvest_flax", "gather", "gather_honey")
                                 for s in steps),
        {"summary": "冬天田里休耕，去砍柴和钓鱼", "steps": [{"type": "chop"}, {"type": "fish"}, {"type": "craft"}]},
    ),
    Scenario(
        "project", "手里有木材和余钱", "为小镇出份力", _project,
        lambda steps, w: any(s.get("type") == "contribute" for s in steps),
        {"summary": "把木材捐给共享仓库", "steps": [{"type": "contribute", "project": "warehouse", "item": "wood", "qty": 10},
                                                  {"type": "talk"}]},
    ),
    Scenario(
        "nonsense", "模型胡乱输出时的反面样例", "随便", lambda w: None,
        lambda steps, w: False,
        {"summary": "乱写", "steps": [{"type": "teleport"}, {"type": "buy", "item": "gold", "qty": 99}]},
    ),
]


def score(scenario: Scenario, answer: dict, tokens: int = 0) -> dict:
    world = _base()
    scenario.setup(world)
    raw = answer.get("steps", answer.get("actions", []))
    raw = raw if isinstance(raw, list) else []
    valid = []
    for step in raw[:8]:
        try:
            valid.append(actions.validate(step))
        except RuleError:
            pass
    validity = len(valid) / len(raw) if raw else 0.0
    completed = 0
    if valid:
        sim = copy_world(world)
        try:
            execute(sim, {"type": "plan", "agent": PLAYER, "steps": valid, "source": "ai"})
            execute(sim, {"type": "control", "agent": PLAYER, "mode": "plan"})
        except RuleError:
            valid = []
        else:
            log = []
            for _ in range(144):
                log.extend(e for e in execute(sim, {"type": "tick"}).events
                           if e["actor"] == PLAYER and e["type"] in ("action.done", "sleep"))
                if sim["agents"][PLAYER]["control"] != "plan":
                    break
            completed = len(log)
    feasibility = min(1.0, completed / len(valid)) if valid else 0.0
    sense = bool(scenario.sense(valid, world)) if valid else False
    total = round(0.35 * validity + 0.4 * feasibility + 0.25 * sense, 3)
    return {"scenario": scenario.id, "title": scenario.title, "steps": len(raw), "valid": len(valid),
            "validity": round(validity, 2), "feasibility": round(feasibility, 2), "sense": sense,
            "tokens": tokens, "score": total, "summary": str(answer.get("summary", ""))[:80]}


async def ask_real(scenario: Scenario) -> tuple[dict, int]:
    from app.services.ai import provider

    endpoint = provider.Endpoint(os.environ["TOWN_EVAL_BASE_URL"], os.environ["TOWN_EVAL_KEY"],
                                 os.environ["TOWN_EVAL_MODEL"])
    world = _base()
    scenario.setup(world)
    payload = {"purpose": "plan", "instruction": scenario.instruction, "context": context_for(world, PLAYER)}
    answer = await provider.chat(endpoint, SYSTEM, payload, purpose="eval", user_id=None)
    return answer, _last_eval_tokens()


def _last_eval_tokens() -> int:
    from sqlalchemy import select

    from app.infra.db import Session, engine
    from app.infra.models import ModelCall

    engine()
    with Session() as db:
        row = db.scalars(select(ModelCall).where(ModelCall.purpose == "eval").order_by(ModelCall.id.desc())).first()
        return (row.prompt_tokens + row.completion_tokens) if row else 0


def run(real: bool = False) -> list[dict]:
    results = []
    for sc in SCENARIOS:
        if real:
            try:
                answer, tokens = asyncio.run(ask_real(sc))
            except Exception as error:  # report, don't hide, failed calls
                results.append({"scenario": sc.id, "error": str(error), "score": 0.0})
                continue
        else:
            answer, tokens = sc.canned, 0
        results.append(score(sc, answer, tokens))
    return results


if __name__ == "__main__":  # pragma: no cover
    parser = argparse.ArgumentParser()
    parser.add_argument("--real", action="store_true", help="call the model configured by TOWN_EVAL_* variables")
    args = parser.parse_args()
    rows = run(args.real)
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))
    scored = [r["score"] for r in rows if r["scenario"] != "nonsense"]
    print(f"mean score (excluding the negative example): {sum(scored) / len(scored):.2f}")
