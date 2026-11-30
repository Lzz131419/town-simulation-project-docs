"""Actions take time on the spot: a visible work phase before rewards are paid."""

from __future__ import annotations

from app.api.projection import public_agent
from app.kernel import copy_world, replay
from app.kernel import inventory as inv
from app.kernel.rules.actions import work_ticks
from app.kernel.world import BUILDINGS, owned_home


def _arrive(sim, aid: str) -> None:
    sim.until(lambda w: not w["agents"][aid]["path"])


def test_work_phase_pays_only_when_it_ends(sim, player):
    sim.act(player, {"type": "farm"})
    _arrive(sim, player)
    a = sim.agent(player)
    task = a["task"]
    assert task and task["type"] == "farm" and "work_from" in task
    assert task["stay_until"] - task["work_from"] == work_ticks("farm") > 1
    assert a["activity"].startswith("正在")
    assert inv.qty(a["inventory"], "grain") == 0
    view = public_agent(sim.world, a)
    assert view["work"] == {"kind": "farm", "start": task["work_from"], "until": task["stay_until"], "target": None}
    sim.until(lambda w: w["agents"][player]["task"] is None, limit=work_ticks("farm") + 1)
    assert inv.qty(sim.agent(player)["inventory"], "grain") >= 3
    assert public_agent(sim.world, sim.agent(player))["work"] is None
    assert replay(copy_world(sim.start), sim.events) == sim.world


def test_cancelling_midway_earns_nothing(sim, player):
    sim.act(player, {"type": "chop"})
    _arrive(sim, player)
    assert "work_from" in sim.agent(player)["task"]
    energy = sim.agent(player)["energy"]
    sim.run({"type": "cancel", "agent": player})
    sim.ticks(work_ticks("chop") + 1)
    a = sim.agent(player)
    assert inv.qty(a["inventory"], "wood") == 0
    assert a["energy"] <= energy  # no reward and no refund
    assert not any(e["type"] == "action.done" and e["actor"] == player for e in sim.events)


def test_missing_inputs_fail_on_arrival_instead_of_after_working(sim, player):
    sim.act(player, {"type": "bake"})  # needs grain, which a new resident does not carry
    _arrive(sim, player)
    sim.ticks(1)
    a = sim.agent(player)
    assert a["task"] is None
    blocked = [e for e in sim.events if e["type"] == "action.blocked" and e["actor"] == player]
    assert blocked and "谷物" in blocked[-1]["text"]


def test_visiting_a_host_who_is_home_and_awake_gets_tea(sim):
    host = "npc-2"
    w = sim.world
    hid = owned_home(w, w["agents"][host])
    assert hid
    door = BUILDINGS[hid]["door_tile"]
    others = [aid for aid, a in w["agents"].items()
              if a["kind"] == "npc" and aid != host and owned_home(w, a) != hid]
    guest = others[0]
    w["agents"][host].update(x=door[0], z=door[1], sleeping=None, path=[], task=None)
    w["agents"][guest]["relations"][host] = 90
    w["agents"][host]["next_think"] = 10**9  # stay home for the test
    w["agents"][guest]["next_think"] = 10**9
    sim.start = copy_world(w)
    sim.act(guest, {"type": "visit", "target": host}, source="auto")
    sim.until(lambda w: w["agents"][guest]["task"] is None, limit=80)
    texts = [e["text"] for e in sim.events if e["type"] == "action.done" and e["actor"] == guest]
    assert texts and "喝了杯茶" in texts[-1]
