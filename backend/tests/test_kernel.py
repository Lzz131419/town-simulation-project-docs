"""Kernel core: replay, determinism, rejection, actions, economy, body, civic."""

from __future__ import annotations

import pytest

from app.kernel import RuleError, copy_world, execute, new_world, replay
from app.kernel import clock, inventory as inv
from app.kernel.content import PLACES, WORLD_MAP
from app.kernel.grid import route, walkable
from app.kernel.world import capacity, money


def test_replay_rebuilds_identical_world(sim, player):
    sim.act(player, {"type": "farm"})
    sim.ticks(200)
    assert replay(copy_world(sim.start), sim.events) == sim.world


def test_same_seed_same_events():
    from tests.conftest import Sim

    runs = []
    for _ in range(2):
        s = Sim(seed=11)
        s.online("zhangguo")
        s.act("zhangguo", {"type": "fish"})
        s.ticks(150)
        runs.append(s.events)
    assert runs[0] == runs[1]


def test_rejected_command_leaves_world_unchanged(sim, player):
    before = copy_world(sim.world)
    with pytest.raises(RuleError):
        execute(sim.world, {"type": "act", "agent": player, "action": {"type": "fly"}})
    with pytest.raises(RuleError):
        execute(sim.world, {"type": "act", "agent": player, "action": {"type": "buy", "item": "gold"}})
    with pytest.raises(RuleError):
        execute(sim.world, {"type": "nope"})
    assert sim.world == before


def test_farming_walks_then_produces(sim, player):
    sim.act(player, {"type": "farm"})
    a = sim.agent(player)
    assert a["path"] and a["task"]["type"] == "farm"
    sim.until(lambda w: w["agents"][player]["task"] is None)
    a = sim.agent(player)
    farm = PLACES["farm"]
    assert (a["x"], a["z"]) == (farm["x"], farm["z"])
    assert a["inventory"]["grain"] == 3
    assert a["energy"] == 85 - 9
    assert a["progress"]["metrics"]["harvested"] == 3
    assert a["style"]["production"] == 1  # manual play teaches the twin


def test_missing_inputs_block_on_arrival(sim, player):
    sim.act(player, {"type": "bake"})
    sim.until(lambda w: w["agents"][player]["task"] is None)
    assert any("需要2份谷物" in t for t in sim.texts())
    assert sim.agent(player)["inventory"]["bread"] == 3


def test_eating_is_immediate_and_relieves_hunger(sim, player):
    sim.run({"type": "tick"})
    hunger = sim.agent(player)["hunger"]
    sim.act(player, {"type": "eat"})
    a = sim.agent(player)
    assert a["inventory"]["bread"] == 2
    assert a["hunger"] == max(0, hunger - 35)


def test_merchant_trade_conserves_money(sim, player):
    total = money(sim.world)
    sim.act(player, {"type": "buy", "item": "wood", "qty": 2})
    sim.until(lambda w: w["agents"][player]["task"] is None)
    a = sim.agent(player)
    assert a["inventory"]["wood"] == 2 and a["cash"] < 80
    sim.act(player, {"type": "sell", "item": "wood", "qty": 2})
    sim.until(lambda w: w["agents"][player]["task"] is None)
    assert money(sim.world) == total == sim.world["money_total"]
    assert sim.world["market"]["today"]["wood"]["v"] == 4


def test_food_spoils_over_days(sim, player):
    w = sim.world
    inv.add(w["agents"][player]["inventory"], "fish", 2)
    sim.start = copy_world(w)
    sim.events.clear()
    sim.until(lambda w: clock.day(w["tick"]) == 5, limit=600)
    a = sim.agent(player)
    assert inv.qty(a["inventory"], "fish") == 0
    assert a["inventory"]["spoiled"] >= 2
    assert any("放坏" in t for t in sim.texts("spoilage"))


def test_rest_walks_home_sleeps_and_claims_home(sim, player):
    a = sim.agent(player)
    a["energy"] = 30
    sim.act(player, {"type": "rest"})
    sim.until(lambda w: w["agents"][player]["sleeping"] is not None)
    a = sim.agent(player)
    assert a["home"] and sim.world["homes"][a["home"]]["owner"] == player
    assert capacity(sim.world, a) == 40
    sim.until(lambda w: w["agents"][player]["sleeping"] is None, limit=200)
    assert sim.agent(player)["energy"] >= 80


def test_weather_and_seasons_are_seeded():
    from app.kernel.balance import balance

    a, b = new_world(3), new_world(3)
    for w in (a, b):
        for _ in range(144 * (balance.time.days_per_season + 1)):
            execute(w, {"type": "tick"})
    assert a["weather"] == b["weather"] and a["season"] == "summer"


def test_routes_avoid_water_and_cross_bridges():
    farm, orchard = PLACES["farm"], PLACES["orchard"]
    path = route(farm["x"], farm["z"], orchard["x"], orchard["z"])
    assert all(walkable(x, z) for x, z in path)
    terrain = WORLD_MAP["terrain"]
    assert any(terrain[z][x] == "b" for x, z in path)
    with pytest.raises(RuleError):
        route(farm["x"], farm["z"], orchard["x"], orchard["z"], bridges_closed=True)


def test_closed_bridge_stops_walkers(sim, player):
    sim.act(player, {"type": "gather"})
    sim.world["director"]["bridge_closed_until"] = 10_000
    sim.ticks(3)
    assert sim.agent(player)["task"] is None
    assert any("桥" in t for t in sim.texts("action.blocked"))


def test_every_place_is_reachable_from_the_plaza():
    plaza = PLACES["plaza"]
    for pid, p in PLACES.items():
        route(plaza["x"], plaza["z"], p["x"], p["z"])


def test_delivery_pays_and_respects_daily_limit(sim, player):
    a = sim.agent(player)
    inv.add(a["inventory"], "bread", 10)
    sim.act(player, {"type": "deliver", "item": "bread"})
    sim.until(lambda w: w["agents"][player]["task"] is None)
    assert sim.agent(player)["cash"] == 80 + 12
    sim.act(player, {"type": "deliver", "item": "bread"})
    sim.until(lambda w: w["agents"][player]["task"] is None)
    assert any("今天已经完成过" in t for t in sim.texts())


def test_warehouse_completion_raises_capacity(sim, player):
    w = sim.world
    w["projects"]["warehouse"]["progress"] = {"wood": 40, "cash": 390}
    a = w["agents"][player]
    a["cash"] = 200
    w["money_total"] = money(w)
    sim.act(player, {"type": "contribute", "project": "warehouse", "item": "cash", "qty": 10})
    sim.until(lambda w: w["agents"][player]["task"] is None)
    assert w["projects"]["warehouse"]["done"]
    assert capacity(w, w["agents"][player]) == 60
    assert any("落成" in t for t in sim.texts("project.completed"))


def test_flood_success_and_failure(sim):
    from app.kernel.rules import civic
    from app.kernel.tx import Tx

    w = sim.world
    tx = Tx(w)
    civic.start_flood(tx)
    w["director"]["flood"]["donated"] = 30
    w["tick"] = w["director"]["flood"]["deadline"]
    civic.settle_flood(tx)
    assert w["director"]["flood"]["outcome"] == "success"
    civic.start_flood(tx)
    w["tick"] = w["director"]["flood"]["deadline"]
    civic.settle_flood(tx)
    assert w["director"]["flood"]["outcome"] == "failed"
    assert w["director"]["bridge_closed_until"] > w["tick"]


def test_plan_runs_steps_in_order(sim, player):
    sim.run({"type": "plan", "agent": player, "steps": [{"type": "farm"}, {"type": "bake"}]})
    sim.run({"type": "control", "agent": player, "mode": "plan"})
    sim.until(lambda w: w["agents"][player]["control"] == "manual", limit=300)
    a = sim.agent(player)
    assert a["inventory"]["bread"] == 3 + 3 and a["inventory"]["grain"] == 1
    assert any("完成了全部计划" in t for t in sim.texts())


def test_plan_and_contract_validation(sim, player):
    with pytest.raises(RuleError):
        sim.run({"type": "plan", "agent": player, "steps": [{"type": "farm"}] * 9})
    with pytest.raises(RuleError):
        sim.run({"type": "contract", "agent": player, "contract": {"reserve": -1}})
    with pytest.raises(RuleError):
        sim.run({"type": "contract", "agent": player, "contract": {"hack": 1}})
    sim.run({"type": "contract", "agent": player, "contract": {"reserve": 50, "never_sell": ["wood"]}})
    assert sim.agent(player)["contract"]["reserve"] == 50


def test_presence_hands_control_to_twin(sim):
    a = sim.agent("lizhanbo")
    assert a["away"] and a["control"] == "auto"
    sim.online("lizhanbo")
    assert sim.agent("lizhanbo")["control"] == "manual"
    sim.run({"type": "presence", "agent": "lizhanbo", "away": True})
    assert sim.agent("lizhanbo")["control"] == "auto"


def test_manual_action_cancels_current_task(sim, player):
    sim.act(player, {"type": "chop"})
    sim.act(player, {"type": "farm"})
    assert sim.agent(player)["task"]["type"] == "farm"
    assert any("取消" in t for t in sim.texts("action.cancelled"))


def test_winter_blocks_farming(sim, player):
    sim.world["season"] = "winter"
    with pytest.raises(RuleError, match="冬季"):
        execute(sim.world, {"type": "act", "agent": player, "action": {"type": "farm"}})


def test_locked_leisure_needs_project(sim, player):
    with pytest.raises(RuleError):
        execute(sim.world, {"type": "act", "agent": player, "action": {"type": "boating"}})
