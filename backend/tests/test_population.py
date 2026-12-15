"""Population life cycle: marriage, birth, ageing, death, departure."""

from __future__ import annotations

import pytest

from app.kernel import copy_world, new_world, replay
from app.kernel.balance import balance
from app.kernel.rules import population as pop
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
def pop_cfg():
    original = balance.population

    def set_cfg(**updates):
        object.__setattr__(balance, "population", balance.population.model_copy(update=updates))

    yield set_cfg
    object.__setattr__(balance, "population", original)


def _midnights(sim: Sim, n: int) -> None:
    from app.kernel import clock

    seen = 0
    while seen < n:
        sim.ticks(1)
        if clock.is_midnight(sim.world["tick"]):
            seen += 1


def test_initial_agents_have_ages_and_no_spouses():
    w = new_world(7)
    for a in w["agents"].values():
        assert a["birth_tick"] < 0
        assert a["spouse"] is None


def test_marriage_when_relations_are_high(calm_climate, calm_cards, pop_cfg):
    pop_cfg(marriage_chance=1.0)
    sim = Sim(seed=40)
    # 林溪 and 周木: unrelated adults (陈禾/苏晴 are already a couple in-world)
    x, y = sim.agent("npc-1"), sim.agent("npc-3")
    x["relations"]["npc-3"] = 90
    y["relations"]["npc-1"] = 90
    _midnights(sim, 1)
    assert sim.agent("npc-1")["spouse"] == "npc-3"
    assert any(e["type"] == "wedding" for e in sim.events)


def test_no_marriage_below_threshold(calm_climate, calm_cards, pop_cfg):
    pop_cfg(marriage_chance=1.0)
    sim = Sim(seed=41)
    _midnights(sim, 3)
    assert not any(e["type"] == "wedding" for e in sim.events)


def test_birth_adds_a_child_that_cannot_work(calm_climate, calm_cards, pop_cfg):
    pop_cfg(marriage_chance=1.0, birth_chance=1.0)
    sim = Sim(seed=42)
    x, y = sim.agent("npc-1"), sim.agent("npc-3")
    x["relations"]["npc-3"] = 90
    y["relations"]["npc-1"] = 90
    n0 = len(sim.world["agents"])
    _midnights(sim, 2)  # midnight 1: wedding (+ possibly a first birth); midnight 2: another birth
    assert len(sim.world["agents"]) >= n0 + 1
    babies = [a for a in sim.world["agents"].values() if a["birth_tick"] > 0]
    assert babies
    baby = babies[-1]
    assert pop.is_child(sim.world, baby)
    assert any(e["type"] == "birth" for e in sim.events)
    # children don't take tasks
    for _ in range(60):
        sim.ticks(1)
        assert baby["task"] is None


def test_elder_dies_and_estate_goes_to_family(calm_climate, calm_cards, pop_cfg):
    pop_cfg(elder_death_chance=1.0, elder_age_days=100)
    sim = Sim(seed=43)
    # wangjue is 147 days old; NPCs only die of old age in this build.
    target = "npc-3"  # 242 days old
    before = money(sim.world)
    _midnights(sim, 1)
    assert sim.world["agents"][target]["alive"] is False
    assert money(sim.world) == before  # estate stays in the closed economy
    assert any(e["type"] == "death" for e in sim.events)


def test_famine_death_at_crisis(calm_climate, calm_cards, pop_cfg, monkeypatch):
    from app.minds import deliberation as deliberation_mod

    monkeypatch.setattr(deliberation_mod, "npc_proposals", lambda tx, rand: None)
    pop_cfg(famine_death_chance=1.0)
    sim = Sim(seed=44)
    sim.world["director"]["drought"] = True
    _midnights(sim, 5)  # still shortage
    from app.kernel import clock

    while not clock.is_midnight(sim.world["tick"] + 1):
        sim.ticks(1)
    for a in list(sim.world["agents"].values()):
        if a["kind"] == "npc":
            a["hunger"] = 95
    sim.ticks(1)  # dry_days 6 -> crisis; deaths check hunger before agents eat
    assert any(not a["alive"] for a in sim.world["agents"].values())
    assert any(e["type"] == "death" and "饥荒" in e["text"] for e in sim.events)


def test_refugee_departs_during_crisis(calm_climate, calm_cards, pop_cfg, monkeypatch):
    from app.minds import deliberation as deliberation_mod

    monkeypatch.setattr(deliberation_mod, "npc_proposals", lambda tx, rand: None)
    pop_cfg(refugee_leave_chance=1.0)
    sim = Sim(seed=45)
    sim.world["director"]["drought"] = True
    _midnights(sim, 6)  # crisis
    sim.world["director"]["famine"]["refugees"] = ["npc-1"]
    sim.world["director"]["famine"]["refugee_day"] = 10
    _midnights(sim, 1)
    assert sim.world["agents"]["npc-1"]["alive"] is False
    assert any(e["type"] == "departure" for e in sim.events)


def test_population_replays_identically(calm_climate, calm_cards, pop_cfg):
    pop_cfg(marriage_chance=1.0, birth_chance=1.0)
    sim = Sim(seed=46)
    x, y = sim.agent("npc-2"), sim.agent("npc-5")
    x["relations"]["npc-5"] = 90
    y["relations"]["npc-2"] = 90
    sim.start = copy_world(sim.world)
    _midnights(sim, 4)
    rebuilt = replay(copy_world(sim.start), sim.events)
    assert rebuilt == sim.world
    assert money(rebuilt) == money(sim.world)


def test_disabled_population_keeps_town_static(calm_climate, calm_cards, pop_cfg):
    pop_cfg(enabled=False)
    sim = Sim(seed=47)
    n0 = len(sim.world["agents"])
    _midnights(sim, 10)
    assert len(sim.world["agents"]) == n0
    assert not any(e["type"] in ("wedding", "birth", "death", "departure") for e in sim.events)
