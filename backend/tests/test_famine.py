"""Famine event chain: dry -> shortage -> crisis -> recovery -> end.

The midnight weather draw is stubbed in most tests so the chain's
progression is driven by the scenario instead of the Markov draw.
"""

from __future__ import annotations

import pytest

from app.kernel import copy_world, new_world, replay
from app.kernel.balance import balance
from app.kernel.rules import famine as famine_mod
from app.kernel.rules.market import buy_price, quote
from app.kernel.world import money
from tests.conftest import Sim

NPC = "npc-2"  # 陈禾, a diligent npc


@pytest.fixture
def calm_climate(monkeypatch):
    """Stub the midnight weather draw; tests control tomorrow's weather."""
    from app.kernel.rules import weather as weather_mod

    state = {"weather": "cloudy"}

    def draw(tx, rand):
        tx.set(["weather"], state["weather"])  # via Tx, so replay covers it

    monkeypatch.setattr(weather_mod, "advance_climate", draw)
    return state


@pytest.fixture
def famine_cfg():
    """Temporarily replace the frozen balance.famine with a modified copy."""
    original = balance.famine

    def set_cfg(**updates):
        object.__setattr__(balance, "famine", balance.famine.model_copy(update=updates))

    yield set_cfg
    object.__setattr__(balance, "famine", original)


@pytest.fixture
def calm_cards(monkeypatch):
    """Neutralise the midnight card draw so surprise droughts/fires cannot
    interfere with a scenario the test is driving."""
    from app.kernel.rules import director as director_mod

    monkeypatch.setattr(director_mod, "_play", lambda tx, rand, card, expires: ("平静的一天", {}))


def _force_drought(sim: Sim) -> None:
    sim.world["director"]["drought"] = True


def _midnights(sim: Sim, n: int) -> None:
    """Advance past the next n midnight rollovers.

    Day 1 starts at 08:00, so the first midnight falls at tick 96 and the
    following ones every 144 ticks; use the clock's own predicate instead of
    arithmetic."""
    from app.kernel import clock

    seen = 0
    while seen < n:
        sim.ticks(1)
        if clock.is_midnight(sim.world["tick"]):
            seen += 1


def test_chain_progresses_dry_shortage_crisis(calm_climate):
    sim = Sim(seed=3)
    _force_drought(sim)
    _midnights(sim, 1)
    f = sim.world["director"]["famine"]
    assert f and f["phase"] == "dry" and f["dry_days"] == 1
    _midnights(sim, 1)
    assert sim.world["director"]["famine"]["dry_days"] == 2
    _midnights(sim, 1)  # dry_days 3 -> shortage
    assert sim.world["director"]["famine"]["phase"] == "shortage"
    assert any(e["type"] == "famine.shortage" for e in sim.events)
    _midnights(sim, 3)  # dry_days 6 -> crisis
    assert sim.world["director"]["famine"]["phase"] == "crisis"
    assert any(e["type"] == "famine.crisis" for e in sim.events)


def test_famine_reduces_farm_yield_and_raises_food_prices(calm_climate):
    sim = Sim(seed=4)
    _force_drought(sim)
    _midnights(sim, 3)  # into shortage
    w = sim.world
    factor = famine_mod.effective(w)["yield_multipliers"]["shortage"]
    assert famine_mod.yield_multiplier(w) == factor
    base = buy_price(w, sim.agent(NPC), "grain")
    assert base == quote(w, "grain", "buy")  # reputation 0, no discount
    no_famine = copy_world(w)
    no_famine["director"]["famine"] = None
    assert base > quote(no_famine, "grain", "buy")


def test_hunger_rises_faster_while_starving(calm_climate):
    sim = Sim(seed=5)
    _force_drought(sim)
    _midnights(sim, 3)  # shortage
    sim.world["weather"] = "cloudy"
    start = sim.agent(NPC)["hunger"]
    for _ in range(balance.needs.hunger_interval_ticks):
        sim.ticks(1)
    extra = famine_mod.effective(sim.world)["hunger_extra"]
    assert sim.agent(NPC)["hunger"] == min(100, start + balance.needs.hunger_gain + extra)


def test_rain_moves_to_recovery_then_chain_ends(calm_climate, calm_cards):
    sim = Sim(seed=6)
    _force_drought(sim)
    _midnights(sim, 6)  # crisis
    assert sim.world["director"]["famine"]["phase"] == "crisis"
    calm_climate["weather"] = "rain"
    _midnights(sim, 1)
    f = sim.world["director"]["famine"]
    assert f["phase"] == "recovery" and f["recovery_since"] is not None
    assert sim.world["director"]["drought"] is False
    # Restocked markets end recovery at the next midnight.
    sim.world["market"]["stock"]["grain"] = 30
    _midnights(sim, 1)
    assert sim.world["director"]["famine"] is None
    assert any(e["type"] == "famine.end" for e in sim.events)


def test_crisis_spawns_conflicts_plague_risk_and_refugee(calm_climate, calm_cards, monkeypatch):
    from app.kernel import clock
    from app.minds import deliberation as deliberation_mod

    monkeypatch.setattr(deliberation_mod, "npc_proposals", lambda tx, rand: None)
    sim = Sim(seed=7)
    _force_drought(sim)
    _midnights(sim, 5)  # still shortage (dry_days 5)
    while not clock.is_midnight(sim.world["tick"] + 1):
        sim.ticks(1)
    for a in sim.world["agents"].values():
        a["hunger"] = 90  # right before the rollover, so agents cannot eat first
    sim.ticks(1)  # dry_days 6 -> crisis; rollover checks hunger before agent ticks
    f = sim.world["director"]["famine"]
    assert f["phase"] == "crisis"
    assert any(e["type"] == "famine.conflict" for e in sim.events)
    assert f["refugee_day"] is not None and f["refugees"]
    assert any(e["type"] == "famine.refugee" for e in sim.events)
    _midnights(sim, 3)
    f = sim.world["director"]["famine"]
    assert f["plague_risk"] >= famine_mod.effective(sim.world)["plague_threshold"] or \
        any(e["type"] == "famine.plague" for e in sim.events)


def test_relief_proposal_distributes_grain_and_eases_chain(calm_climate, calm_cards, monkeypatch):
    from app.minds import deliberation as deliberation_mod

    monkeypatch.setattr(deliberation_mod, "npc_proposals", lambda tx, rand: None)
    sim = Sim(seed=8)
    _force_drought(sim)
    _midnights(sim, 6)  # crisis
    grain_before = sim.world["market"]["stock"]["grain"]
    for a in sim.world["agents"].values():
        a["hunger"] = 80  # starving voters favour the granary
    sim.run({"type": "propose", "agent": NPC,
             "proposal": {"kind": "relief", "reason": "粮价飞涨，请公库开仓赈济"}})
    assert any(p["kind"] == "relief" for p in sim.world["proposals"]["items"])
    sim.until(lambda w: all(p["status"] != "open" for p in w["proposals"]["items"]), limit=400)
    closed = [p for p in sim.world["proposals"]["items"] if p["kind"] == "relief"]
    assert closed and any(p["status"] == "passed" for p in closed)
    f = sim.world["director"]["famine"]
    assert f["phase"] == "recovery" and f["relief_day"] is not None
    assert sim.world["market"]["stock"]["grain"] < grain_before
    assert any(e["type"] == "famine.relief" for e in sim.events)


def test_relief_requires_active_famine(sim, player):
    with pytest.raises(Exception, match="饥荒"):
        sim.run({"type": "propose", "agent": player,
                 "proposal": {"kind": "relief", "reason": "以防万一"}})


def test_npc_famine_ideas_reach_the_hall(calm_climate):
    """During a famine the hourly hook can bring relief/levy ideas to the hall."""
    from app.kernel import engine
    from app.kernel.rand import Rand
    from app.kernel.tx import Tx
    from app.minds.deliberation import npc_proposals

    sim = Sim(seed=10)
    _force_drought(sim)
    _midnights(sim, 6)  # crisis
    engine._install()
    kinds_seen = set()
    for i in range(24):
        tx = Tx(copy_world(sim.world))
        npc_proposals(tx, Rand(sim.world["seed"], sim.world["tick"] + i))
        for p in tx.state["proposals"]["items"]:
            kinds_seen.add(p["kind"])
    assert "relief" in kinds_seen


def test_famine_replays_identically(calm_climate, calm_cards):
    sim = Sim(seed=11)
    _force_drought(sim)
    sim.start = copy_world(sim.world)  # snapshot after the forced drought
    _midnights(sim, 8)
    assert sim.world["director"]["famine"] is not None
    rebuilt = replay(copy_world(sim.start), sim.events)
    assert rebuilt == sim.world
    assert money(rebuilt) == money(sim.world)


def test_disabled_config_keeps_plain_drought(calm_climate, famine_cfg):
    famine_cfg(enabled=False)
    sim = Sim(seed=12)
    _force_drought(sim)
    _midnights(sim, 3)
    assert sim.world["director"].get("famine") is None
    assert sim.world["director"]["drought"]  # plain drought behaviour unchanged


def test_severity_three_hits_shortage_immediately(calm_climate, famine_cfg):
    famine_cfg(severity=3)
    sim = Sim(seed=13)
    _force_drought(sim)
    _midnights(sim, 1)
    f = sim.world["director"]["famine"]
    assert f and f["severity"] == 3
    _midnights(sim, 1)  # severity 3: shortage_days == 1
    assert sim.world["director"]["famine"]["phase"] == "shortage"


def test_money_conserved_through_crisis(calm_climate):
    sim = Sim(seed=14)
    _force_drought(sim)
    _midnights(sim, 10)
    assert money(sim.world) == money(copy_world(sim.start))


def test_new_world_starts_without_famine():
    w = new_world(1)
    assert w["director"].get("famine") is None


# --- review fixes (2026-12-15 adversarial review) -------------------------------

def _crisis_world(calm_climate, calm_cards, monkeypatch, seed=30):
    """A world already in famine crisis, with npc self-rescue stubbed out."""
    from app.minds import deliberation as deliberation_mod

    monkeypatch.setattr(deliberation_mod, "npc_proposals", lambda tx, rand: None)
    sim = Sim(seed=seed)
    _force_drought(sim)
    _midnights(sim, 6)  # crisis
    assert sim.world["director"]["famine"]["phase"] == "crisis"
    return sim


def test_relief_closing_after_famine_ends_does_not_stall(calm_climate, calm_cards, monkeypatch):
    """B1a: the famine can end during the vote window; closing must not raise
    and must not wedge the after-tick hook (further proposals keep working)."""
    from app.minds import deliberation as deliberation_mod

    monkeypatch.setattr(deliberation_mod, "npc_proposals", lambda tx, rand: None)
    sim = Sim(seed=30)
    _force_drought(sim)
    _midnights(sim, 1)  # chain in the "dry" phase
    assert sim.world["director"]["famine"]["phase"] == "dry"
    sim.world["market"]["stock"]["grain"] = 30
    sim.run({"type": "propose", "agent": NPC,
             "proposal": {"kind": "relief", "reason": "粮价飞涨，请公库开仓赈济"}})
    calm_climate["weather"] = "rain"  # dry-phase rain ends the chain outright
    sim.until(lambda w: all(p["status"] != "open" for p in w["proposals"]["items"]), limit=400)
    closed = [p for p in sim.world["proposals"]["items"] if p["kind"] == "relief"]
    assert closed and "饥荒已经结束" in closed[0]["result"]
    assert not any(e["type"] == "sys.error" for e in sim.events)
    # The hall keeps working: a follow-up proposal opens and closes normally.
    sim.run({"type": "propose", "agent": NPC,
             "proposal": {"kind": "param", "param": "market_tax_pct", "value": 1, "reason": "试一下"}})
    sim.until(lambda w: all(p["status"] != "open" for p in w["proposals"]["items"]), limit=400)
    assert all(p["status"] in ("passed", "rejected") for p in sim.world["proposals"]["items"])


def test_relief_without_grain_returns_note_instead_of_raising(calm_climate, calm_cards, monkeypatch):
    """B1b: with an empty granary, relief must note the fact, never raise
    (residents restock the market on their own, so this is unit-tested)."""
    from app.kernel.tx import Tx

    sim = _crisis_world(calm_climate, calm_cards, monkeypatch)
    sim.world["market"]["stock"]["grain"] = 0
    tx = Tx(sim.world)
    result = famine_mod.relief(tx, NPC)
    assert result == {"given": 0, "note": "商行存粮不足，开仓无粮可分"}
    # And with no famine at all:
    sim.world["director"]["famine"] = None
    tx2 = Tx(sim.world)
    assert famine_mod.relief(tx2, NPC)["note"] == "饥荒已经结束，无需再开仓"


def test_duplicate_relief_is_rejected(calm_climate, calm_cards, monkeypatch):
    """H1: one relief per famine, and only one open relief proposal at a time."""
    sim = _crisis_world(calm_climate, calm_cards, monkeypatch)
    sim.world["market"]["stock"]["grain"] = 60
    for a in sim.world["agents"].values():
        a["hunger"] = 80
    sim.run({"type": "propose", "agent": NPC,
             "proposal": {"kind": "relief", "reason": "粮价飞涨，请公库开仓赈济"}})
    sim.until(lambda w: all(p["status"] != "open" for p in w["proposals"]["items"]), limit=400)
    with pytest.raises(Exception, match="已经赈过"):
        sim.run({"type": "propose", "agent": "npc-4",
                 "proposal": {"kind": "relief", "reason": "再开一次仓吧"}})


def test_plague_risk_announces_only_on_crossing(calm_climate, calm_cards, monkeypatch):
    """H2: the plague warning fires once, not every midnight past the threshold."""
    sim = _crisis_world(calm_climate, calm_cards, monkeypatch)
    _midnights(sim, 6)
    assert sum(1 for e in sim.events if e["type"] == "famine.plague") == 1


def test_famine_restart_respects_cooldown(calm_climate, calm_cards, monkeypatch):
    """H3: a stubborn drought cannot churn famines back to back."""
    sim = _crisis_world(calm_climate, calm_cards, monkeypatch)
    sim.world["market"]["stock"]["grain"] = 60
    for a in sim.world["agents"].values():
        a["hunger"] = 80
    sim.run({"type": "propose", "agent": NPC,
             "proposal": {"kind": "relief", "reason": "粮价飞涨，请公库开仓赈济"}})
    sim.until(lambda w: all(p["status"] != "open" for p in w["proposals"]["items"]), limit=400)
    # Relief passed -> recovery; drought persists -> the chain ends with a cooldown.
    _midnights(sim, 1)
    assert sim.world["director"].get("famine") is None
    assert "famine_cooldown_until" in sim.world["director"]
    _midnights(sim, 1)  # still inside the cooldown
    assert sim.world["director"].get("famine") is None
    _midnights(sim, 1)  # cooldown over: a new chain may begin
    assert sim.world["director"].get("famine") is not None


def test_disabled_mid_chain_ends_cleanly(calm_climate, calm_cards, monkeypatch, famine_cfg):
    """B2b: disabling the chain mid-run ends it instead of freezing it."""
    sim = _crisis_world(calm_climate, calm_cards, monkeypatch)
    famine_cfg(enabled=False)
    assert famine_mod.hunger_extra(sim.world) == 0  # effects gated immediately
    _midnights(sim, 1)
    assert sim.world["director"].get("famine") is None
    assert any(e["type"] == "famine.end" and "停用" in e["text"] for e in sim.events)
