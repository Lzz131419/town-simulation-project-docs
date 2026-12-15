"""Disaster chains: flood_chain, plague, snow and locust templates.

Each template gets one >=10-day scenario.  The midnight weather draw is
stubbed and the daily cards are neutralised so the scenario under test is
the only thing driving the chain.
"""

from __future__ import annotations

import pytest

from app.kernel import copy_world, new_world, replay
from app.kernel.balance import balance
from app.kernel.rules import disaster as disaster_mod
from app.kernel.world import money
from tests.conftest import Sim


@pytest.fixture
def calm_climate(monkeypatch):
    from app.kernel.rules import weather as weather_mod

    state = {"weather": "cloudy"}

    def draw(tx, rand):
        tx.set(["weather"], state["weather"])

    monkeypatch.setattr(weather_mod, "advance_climate", draw)
    return state


@pytest.fixture
def calm_cards(monkeypatch):
    from app.kernel.rules import director as director_mod

    monkeypatch.setattr(director_mod, "_play", lambda tx, rand, card, expires: ("平静的一天", {}))


@pytest.fixture
def disaster_cfg():
    original = balance.disaster

    def set_cfg(**updates):
        object.__setattr__(balance, "disaster", balance.disaster.model_copy(update=updates))

    yield set_cfg
    object.__setattr__(balance, "disaster", original)


def _start(sim: Sim, kind: str) -> None:
    """Begin a chain the way the daily card does."""
    from app.kernel import invariants
    from app.kernel.tx import Tx

    tx = Tx(sim.world)
    disaster_mod.start(tx, kind)
    tx.flush()
    invariants.check(sim.world)
    sim.events.extend(tx.events)
    assert sim.world["director"]["disaster"]["kind"] == kind


def _advance_days(sim: Sim, n: int) -> None:
    from app.kernel import clock

    seen = 0
    while seen < n:
        sim.ticks(1)
        if clock.is_midnight(sim.world["tick"]):
            seen += 1


def test_flood_chain_runs_its_course(calm_climate, calm_cards):
    sim = Sim(seed=21)
    _start(sim, "flood_chain")
    _advance_days(sim, 12)
    d = sim.world["director"].get("disaster")
    assert d is None, "chain should end within 12 days"
    kinds = {e["type"] for e in sim.events}
    assert {"disaster.start", "disaster.peak", "disaster.recovery", "disaster.end"} <= kinds
    assert "disaster.flood.loss" in kinds
    assert money(sim.world) == money(copy_world(sim.start))


def test_flood_daily_loss_rate_is_exact(calm_climate, calm_cards):
    """The flood soaks exactly market_loss_rate of each stocked item per day."""
    from app.kernel.rand import Rand
    from app.kernel.tx import Tx

    sim = Sim(seed=21)
    _start(sim, "flood_chain")
    sim.world["director"]["disaster"]["phase"] = "peak"
    sim.world["market"]["stock"]["grain"] = 100
    sim.world["market"]["stock"]["wood"] = 50
    tx = Tx(sim.world)
    disaster_mod._effects(tx, Rand(1, 1), disaster_mod.template(sim.world, "flood_chain"))
    tx.flush()
    assert sim.world["market"]["stock"]["grain"] == 80  # 100 - 20%
    assert sim.world["market"]["stock"]["wood"] == 40  # 50 - 20%


def test_plague_chain_drains_sick_residents_and_rises_risk(calm_climate, calm_cards):
    sim = Sim(seed=22)
    _start(sim, "plague")
    _advance_days(sim, 10)
    assert sim.world["director"].get("disaster") is None
    assert any(e["type"] == "disaster.plague.risk" for e in sim.events)
    assert money(sim.world) == money(copy_world(sim.start))


def test_snow_chain_reduces_yields(calm_climate, calm_cards):
    sim = Sim(seed=23)
    sim.world["season"] = "winter"
    _start(sim, "snow")
    _advance_days(sim, 2)  # into peak
    d = sim.world["director"]["disaster"]
    assert d["phase"] == "peak"
    factor = disaster_mod.yield_multiplier(sim.world, "chop")
    assert factor is not None and factor < 1.0
    assert any(e["type"] == "disaster.snow.cold" for e in sim.events)
    _advance_days(sim, 6)
    assert sim.world["director"].get("disaster") is None


def test_locust_chain_devastates_farms(calm_climate, calm_cards):
    sim = Sim(seed=24)
    _start(sim, "locust")
    _advance_days(sim, 2)  # into peak
    factor = disaster_mod.yield_multiplier(sim.world, "farm")
    assert factor is not None and factor <= 0.2
    assert any(e["type"] == "disaster.locust.swarm" for e in sim.events)
    _advance_days(sim, 6)
    assert sim.world["director"].get("disaster") is None


def test_disaster_card_reaches_director(calm_climate, disaster_cfg):
    """End-to-end: the director's daily draw picks a disaster card and the
    chain starts with the right events."""
    disaster_cfg(weights={"flood_chain": 0, "plague": 1000, "snow": 0, "locust": 0})
    sim = Sim(seed=25)
    _advance_days(sim, 1)
    d = sim.world["director"].get("disaster")
    assert d and d["kind"] == "plague"
    assert any(e["type"] == "disaster.start" for e in sim.events)
    assert any(e["type"] == "card" and e["data"].get("card") == "plague" for e in sim.events)


def test_climate_year_tunes_yields_and_weights():
    from app.kernel.balance import balance as balance_mod
    from app.kernel.rules.weather import production

    w = new_world(5)
    outputs, _hints = production(w, "farm", {"grain": 10})
    assert outputs["grain"] == 10  # normal year: no multiplier
    original = balance_mod.climate

    def set_year(year):
        object.__setattr__(balance_mod, "climate", balance_mod.climate.model_copy(update={"year": year}))

    try:
        set_year("good")
        outputs, hints = production(w, "farm", {"grain": 10})
        assert outputs["grain"] == 12  # ceil(10 * 1.15)
        assert "风调雨顺" in hints
        set_year("bad")
        outputs, hints = production(w, "farm", {"grain": 10})
        assert outputs["grain"] == 8  # int(10 * 0.85): sub-1 factors truncate
        assert "年景不佳" in hints
    finally:
        object.__setattr__(balance_mod, "climate", original)


def test_disaster_replays_identically(calm_climate, calm_cards):
    sim = Sim(seed=26)
    sim.start = copy_world(sim.world)
    _start(sim, "flood_chain")
    sim.start = copy_world(sim.world)
    sim.events = []
    _advance_days(sim, 12)
    rebuilt = replay(copy_world(sim.start), sim.events)
    assert rebuilt == sim.world
    assert money(rebuilt) == money(sim.world)


def test_disabled_disaster_keeps_cards_inert(calm_climate, disaster_cfg):
    from app.kernel.rules.director import weights

    disaster_cfg(enabled=False)
    w = new_world(7)
    for kind in disaster_mod.TEMPLATES:
        assert weights(w)[kind] == 0


def test_new_world_starts_without_disaster():
    w = new_world(1)
    assert w["director"].get("disaster") is None


# --- review fixes (2026-12-15 adversarial review) ------------------------------

def test_disabled_plus_bad_year_keeps_cards_zero(calm_climate, disaster_cfg):
    """B2a: with the system disabled, no climate shift may revive the cards."""
    from app.kernel.balance import balance as balance_mod
    from app.kernel.rules.director import weights

    original = balance_mod.climate
    try:
        object.__setattr__(balance_mod, "climate",
                           balance_mod.climate.model_copy(update={"year": "bad"}))
        disaster_cfg(enabled=False)
        w = new_world(7)
        for kind in disaster_mod.TEMPLATES:
            assert weights(w)[kind] == 0
    finally:
        object.__setattr__(balance_mod, "climate", original)


def test_disabled_mid_chain_ends_cleanly(calm_climate, calm_cards, disaster_cfg):
    """B2b: disabling the system mid-run ends the chain instead of freezing."""
    sim = Sim(seed=31)
    _start(sim, "flood_chain")
    disaster_cfg(enabled=False)
    assert disaster_mod.yield_multiplier(sim.world, "farm") is None  # gated immediately
    _advance_days(sim, 1)
    assert sim.world["director"].get("disaster") is None
    assert any(e["type"] == "disaster.end" and "停用" in e["text"] for e in sim.events)


def test_plague_risk_announces_only_on_crossing(calm_climate, calm_cards):
    """H2: the plague warning fires once, not every midnight past the threshold."""
    sim = Sim(seed=32)
    _start(sim, "plague")
    _advance_days(sim, 10)
    assert sum(1 for e in sim.events if e["type"] == "disaster.plague.risk") == 1


def test_second_disaster_card_waits_for_the_first(calm_climate, disaster_cfg):
    """While a chain is active all disaster cards are silenced."""
    from app.kernel.rules.director import weights

    disaster_cfg(weights={"flood_chain": 5, "plague": 5, "snow": 5, "locust": 5})
    sim = Sim(seed=33)
    _start(sim, "flood_chain")
    w = sim.world
    for kind in disaster_mod.TEMPLATES:
        assert weights(w)[kind] == 0
