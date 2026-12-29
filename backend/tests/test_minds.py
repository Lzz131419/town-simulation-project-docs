"""Minds: residents live on their own, twins follow style and contract, intents are budgeted."""

from __future__ import annotations

import pytest

from app.domain import RuleError, copy_world, replay
from app.domain import clock, invariants
from app.services.decisions import habits


def test_thirty_days_of_town_life_hold_every_invariant():
    from tests.conftest import Sim

    s = Sim(seed=99)
    for _ in range(144 * 30):
        s.run({"type": "tick"})  # execute() checks invariants after every command
    w = s.world
    assert clock.day(w["tick"]) >= 30
    assert not list(invariants.find(w))
    assert replay(copy_world(s.start), s.events) == w
    for a in w["agents"].values():
        assert a["progress"]["xp"] > 0, a["name"]
    fatigue = sum(1 for e in s.events if e["type"] == "fatigue")
    assert fatigue <= len(w["agents"]) * 30 * 0.05  # occasional short nights only
    # Nobody gets stuck in a sleep/wake loop.
    for a in w["agents"].values():
        sleeps = [e for e in s.events if e["type"] == "sleep" and e["actor"] == a["id"]]
        assert len(sleeps) <= 30 * 3, a["name"]
    types = {e["type"] for e in s.events}
    assert {"sleep", "wake", "action.done", "card", "day"} <= types


def test_residents_sleep_at_night_and_work_by_day(sim):
    sim.until(lambda w: clock.hour(w["tick"]) == 23, limit=200)
    asleep = sum(1 for a in sim.world["agents"].values() if a["sleeping"])
    assert asleep >= 8
    sim.until(lambda w: clock.hour(w["tick"]) == 10, limit=200)
    working = [a for a in sim.world["agents"].values() if a["task"] or "完毕" in a["activity"]]
    assert len(working) >= 6


def test_hungry_resident_eats(sim):
    a = sim.agent("npc-3")
    a["hunger"] = 90
    sim.ticks(3)
    assert sim.agent("npc-3")["hunger"] < 90


def test_twin_follows_learned_style(sim):
    a = sim.agent("yaofuen")
    a["style"].update(production=20, leisure=0, social=0, trade=0, civic=0, kinds={"fish": 20})
    sim.ticks(40)
    kinds = [e["data"].get("kind") for e in sim.events if e["type"] == "action.started" and e["actor"] == "yaofuen"]
    assert "fish" in kinds


def test_contract_forbids_categories(sim):
    a = sim.agent("sunxiang")
    a["contract"]["allow"] = ["food", "rest"]
    sim.ticks(60)
    kinds = {e["data"].get("kind") for e in sim.events if e["type"] == "action.started" and e["actor"] == "sunxiang"}
    assert kinds <= {"rest", "home", "eat", "eat_fruit", "eat_soup", "eat_meal", "brew", "honey_tea", "picnic", None}


def test_intent_is_validated_and_budgeted(sim):
    cmd = {"type": "intent", "agent": "npc-2", "summary": "今天多砍些木头给工程",
           "calls": [{"tool": "focus", "args": {"action": "chop", "hours": 4}},
                     {"tool": "say", "args": {"text": "今天我去森林！"}},
                     {"tool": "order", "args": {"side": "ask", "item": "gold", "price": 1, "qty": 1}}]}
    result = sim.run(cmd).value
    assert result["applied"] == ["focus:chop", "say"] and len(result["rejected"]) == 1
    assert sim.agent("npc-2")["intent"]["focus"] == "chop"
    sim.run(cmd)
    with pytest.raises(RuleError, match="深思次数"):
        sim.run(cmd)
    with pytest.raises(RuleError):
        sim.run({**cmd, "agent": "wangjue"})


def test_routine_has_sleep_work_and_social_blocks():
    a = {"personality": "sociable"}
    blocks = habits.schedule(a, 3)
    foci = [b["focus"] for b in blocks]
    assert foci[0] == "sleep" and "work" in foci and "social" in foci
    assert blocks[-1]["to"] == 24


def test_neighbours_fill_bids_that_beat_the_shop(sim):
    from app.domain import inventory as inv
    from app.domain.rules.market import quote
    from app.services.decisions import deliberation
    from app.domain.tx import Tx

    sim.online("wangjue")
    price = quote(sim.world, "fruit", "sell") + 3
    sim.run({"type": "book.post", "agent": "wangjue", "side": "bid", "item": "fruit", "price": price, "qty": 2})
    inv.add(sim.world["agents"]["npc-1"]["inventory"], "fruit", 6)
    tx = Tx(sim.world)
    deliberation.fill_bids(tx)
    assert inv.qty(sim.world["agents"]["wangjue"]["inventory"], "fruit") == 2
    assert any(e["type"] == "book.trade" for e in tx.events)


def test_poor_treasury_pays_less():
    from app.domain import new_world
    from app.domain.rules.market import liquidity, quote

    w = new_world()
    rich = quote(w, "ore", "sell")
    w["treasury"] = 0
    assert liquidity(w) == 0.25 and quote(w, "ore", "sell") < rich


def test_say_shows_a_bubble(sim):
    sim.run({"type": "say", "agent": "wangjue", "text": "大家好！"})
    assert sim.agent("wangjue")["bubble"]["text"] == "大家好！"
    assert sim.events[-1]["data"]["line"] == "大家好！"
