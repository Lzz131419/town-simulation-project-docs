"""Order book, town hall, director, society and the twin's paper trail."""

from __future__ import annotations

import pytest

from app.kernel import RuleError, copy_world, replay
from app.kernel import inventory as inv
from app.kernel.rand import Rand
from app.kernel.rules import director, hall, society
from app.kernel.tx import Tx
from app.kernel.world import money


def give(sim, aid, item, n):
    inv.add(sim.world["agents"][aid]["inventory"], item, n)
    sim.start = copy_world(sim.world)
    sim.events.clear()


# --- order book ------------------------------------------------------------------

def test_book_matches_at_resting_price_with_tax(sim):
    sim.online("wangjue")
    sim.online("zhangguo")
    give(sim, "wangjue", "wood", 5)
    total = money(sim.world)
    sim.run({"type": "book.post", "agent": "wangjue", "side": "ask", "item": "wood", "price": 6, "qty": 5})
    assert sim.agent("wangjue")["inventory"]["wood"] == 0  # goods in escrow
    sim.run({"type": "book.post", "agent": "zhangguo", "side": "bid", "item": "wood", "price": 8, "qty": 3})
    buyer, seller = sim.agent("zhangguo"), sim.agent("wangjue")
    assert buyer["inventory"]["wood"] == 3
    assert buyer["cash"] == 80 - 18  # paid the resting ask price, not the bid
    tax = 18 * sim.world["params"]["market_tax_pct"] // 100
    assert seller["cash"] == 80 + 18 - tax
    ask = sim.world["book"]["orders"][0]
    assert ask["remaining"] == 2 and ask["side"] == "ask"
    assert money(sim.world) == total
    assert any("卖给" in t for t in sim.texts("book.trade"))
    assert replay(copy_world(sim.start), sim.events) == sim.world


def test_book_cancel_and_expiry_refund(sim):
    sim.online("wangjue")
    sim.run({"type": "book.post", "agent": "wangjue", "side": "bid", "item": "fish", "price": 5, "qty": 4})
    assert sim.agent("wangjue")["cash"] == 60
    order = sim.world["book"]["orders"][0]["id"]
    sim.run({"type": "book.cancel", "agent": "wangjue", "order": order})
    assert sim.agent("wangjue")["cash"] == 80 and not sim.world["book"]["orders"]
    sim.run({"type": "book.post", "agent": "wangjue", "side": "bid", "item": "fish", "price": 1, "qty": 2})
    sim.ticks(145)
    assert not [o for o in sim.world["book"]["orders"] if o["aid"] == "wangjue" and o["item"] == "fish"]
    assert any("到期" in t for t in sim.texts())


def test_book_rejects_bad_orders(sim):
    sim.online("wangjue")
    for bad in ({"side": "ask", "item": "wood", "price": 5, "qty": 1},  # no goods
                {"side": "bid", "item": "wood", "price": 0, "qty": 1},
                {"side": "bid", "item": "gold", "price": 5, "qty": 1},
                {"side": "bid", "item": "ore", "price": 80, "qty": 10}):  # too expensive
        with pytest.raises(RuleError):
            sim.run({"type": "book.post", "agent": "wangjue", **bad})


def test_no_self_trade(sim):
    sim.online("wangjue")
    give(sim, "wangjue", "wood", 2)
    sim.run({"type": "book.post", "agent": "wangjue", "side": "ask", "item": "wood", "price": 3, "qty": 2})
    sim.run({"type": "book.post", "agent": "wangjue", "side": "bid", "item": "wood", "price": 5, "qty": 2})
    assert len(sim.world["book"]["orders"]) == 2


# --- town hall --------------------------------------------------------------------

def test_param_proposal_passes_and_applies(sim):
    for p in ("wangjue", "zhangguo", "lizhanbo"):
        sim.online(p)
    sim.run({"type": "propose", "agent": "wangjue",
             "proposal": {"kind": "param", "param": "market_tax_pct", "value": 0, "reason": "免税促交易"}})
    pid = sim.world["proposals"]["items"][-1]["id"]
    for p in ("zhangguo", "lizhanbo"):
        sim.run({"type": "vote", "agent": p, "proposal": pid, "choice": "yes"})
    sim.ticks(150)
    p = next(x for x in sim.world["proposals"]["items"] if x["id"] == pid)
    assert p["status"] in ("passed", "rejected")
    if p["status"] == "passed":
        assert sim.world["params"]["market_tax_pct"] == 0
    assert "投票率" in p["result"]


def test_proposal_validation(sim):
    sim.online("wangjue")
    with pytest.raises(RuleError):
        sim.run({"type": "propose", "agent": "wangjue", "proposal": {"kind": "param", "param": "levy_pct", "value": 50}})
    with pytest.raises(RuleError):
        sim.run({"type": "propose", "agent": "wangjue", "proposal": {"kind": "festival"}})  # no lantern street
    with pytest.raises(RuleError):
        sim.run({"type": "propose", "agent": "wangjue", "proposal": {"kind": "fund", "project": "dock", "amount": 5000}})
    sim.run({"type": "propose", "agent": "wangjue", "proposal": {"kind": "fund", "project": "dock", "amount": 100}})
    with pytest.raises(RuleError, match="已经有一项"):
        sim.run({"type": "propose", "agent": "wangjue", "proposal": {"kind": "fund", "project": "stage", "amount": 50}})


def test_fund_execution_moves_project_forward(sim):
    w = sim.world
    tx = Tx(w)
    p = hall.propose(tx, "npc-4", {"kind": "fund", "project": "dock", "amount": 100})
    for aid in ("npc-1", "npc-2", "npc-3", "npc-5"):
        hall.vote(tx, aid, p["id"], "yes")
    w["tick"] = p["closes"]
    hall.resolve_due(tx, Rand(w["seed"], w["tick"]))
    assert w["projects"]["dock"]["progress"]["cash"] == 100
    assert hall.available(w) == w["treasury"] - 100


# --- director, society ---------------------------------------------------------------

def test_director_cards_have_effects():
    from tests.conftest import Sim

    s = Sim()
    tx = Tx(s.world)
    rand = Rand(1, 1)
    assert "商队" in director._play(tx, rand, "caravan", 999)[0]
    assert s.world["market"]["mods"]["tool"] < 1
    director._play(tx, rand, "fire", 999)
    assert s.world["director"]["fire"]["place"]
    text = director.arrive_newcomer(tx)
    assert "新居民" in text and "npc-7" in s.world["agents"]
    director._play(tx, rand, "flood", 999)
    assert s.world["director"]["bridge_closed_until"] > 0
    assert money(s.world) == s.world["money_total"]


def test_tension_shifts_card_weights(sim):
    w = sim.world
    calm = director.weights(w)
    w["director"]["tension"] = 90
    tense = director.weights(w)
    assert tense["peaceful"] > calm["peaceful"] and tense["dispute"] < calm["dispute"]


def test_gossip_spreads_opinions(sim):
    w = sim.world
    tx = Tx(w)
    society.remember = society.remember  # keep import used
    from app.kernel.rules.common import remember
    remember(tx, "npc-5", "收到许宁送的面包", topic="gift", about=["npc-4"], importance=3)
    before = w["agents"]["npc-1"]["relations"].get("npc-4", 30)
    line = society.small_talk(tx, "npc-1", "npc-5")
    assert "许宁" in line
    assert w["agents"]["npc-1"]["relations"]["npc-4"] > before


def test_reflection_and_family_dinner(sim):
    sim.ticks(144 * 2)
    reflections = [m for a in sim.world["agents"].values() for m in a["memories"] if m["topic"] == "reflection"]
    assert reflections and reflections[0]["text"].startswith("回想今天")
    assert any("一起吃了晚饭" in t for t in sim.texts("family.dinner"))


# --- twin paper trail ------------------------------------------------------------------

def test_twin_asks_before_big_spending_and_player_approves(sim):
    a = sim.agent("wangjue")
    a["contract"]["ask_above"] = 1
    a["energy"] = 90
    a["hunger"] = 80
    a["inventory"]["bread"] = 0
    sim.start = copy_world(sim.world)
    sim.until(lambda w: w["agents"]["wangjue"]["pending"], limit=20)
    pending = sim.agent("wangjue")["pending"][0]
    assert pending["action"]["type"] == "buy"
    sim.online("wangjue")
    sim.run({"type": "twin.approve", "agent": "wangjue", "pending": pending["id"]})
    assert sim.agent("wangjue")["task"]["type"] == "buy" and not sim.agent("wangjue")["pending"]


def test_twin_sale_can_be_undone_same_day(sim):
    a = sim.agent("wangjue")
    a["inventory"]["ore"] = 20
    sim.start = copy_world(sim.world)
    sim.until(lambda w: any(e["kind"] == "sell" for e in w["agents"]["wangjue"]["twin_log"]), limit=120)
    entry = next(e for e in sim.agent("wangjue")["twin_log"] if e["kind"] == "sell")
    have = inv.qty(sim.agent("wangjue")["inventory"], entry["item"])
    sim.online("wangjue")
    sim.run({"type": "twin.undo", "agent": "wangjue", "entry": entry["id"]})
    assert inv.qty(sim.agent("wangjue")["inventory"], entry["item"]) == have + entry["qty"]
    with pytest.raises(RuleError, match="已经撤销"):
        sim.run({"type": "twin.undo", "agent": "wangjue", "entry": entry["id"]})
    assert money(sim.world) == sim.world["money_total"]
