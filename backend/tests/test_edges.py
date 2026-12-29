"""Edge cases: provider failures, invariant detection, twin undo paths."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.domain import RuleError, copy_world, new_world
from app.domain import inventory as inv
from app.domain.world import money
from app.domain import invariants


# --- provider -------------------------------------------------------------------

def test_parse_extracts_json_from_fenced_or_chatty_output():
    from app.services.ai.provider import ModelError, parse

    raw = json.dumps({"choices": [{"message": {"content": "好的：\n```json\n{\"summary\": \"x\", \"steps\": []}\n```"}}],
                      "usage": {"prompt_tokens": 5, "completion_tokens": 7}}).encode()
    result, p, c = parse(raw)
    assert result["summary"] == "x" and (p, c) == (5, 7)
    for bad in (b"not json", json.dumps({"choices": []}).encode(),
                json.dumps({"choices": [{"message": {"content": "no object here"}}]}).encode()):
        with pytest.raises(ModelError):
            parse(bad)


@pytest.fixture
def model_env(tmp_path, monkeypatch):
    from app.infra import config, db

    monkeypatch.setattr(config.settings, "database_url", f"sqlite:///{tmp_path}/m.db")
    monkeypatch.setattr(config.settings, "allow_private_model_hosts", True)
    db.reset_engine()
    from app.infra.models import Base
    Base.metadata.create_all(db.engine())
    yield
    db.reset_engine()


def _run(coro):
    return asyncio.run(coro)


def test_provider_reports_http_errors_and_timeouts(model_env, monkeypatch):
    from app.services.ai import provider

    ep = provider.Endpoint("https://model.test/v1", "k", "m")
    for transport, message in (
        (httpx.MockTransport(lambda r: httpx.Response(401)), "HTTP 401"),
        (httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("slow"))), "超时"),
        (httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ConnectError("down"))), "无法连接"),
        (httpx.MockTransport(lambda r: httpx.Response(200, content=b"x" * (provider.MAX_RESPONSE + 10))), "过大"),
    ):
        monkeypatch.setattr(provider, "transport", transport)
        with pytest.raises(provider.ModelError, match=message):
            _run(provider.chat(ep, "s", {}, purpose="test", user_id="u1"))
    assert provider.calls_today("u1") == 4


def test_base_url_rules(model_env, monkeypatch):
    from app.services.ai import provider
    from app.infra import config

    for bad in ("http://x.test/v1", "https://user:pw@x.test/v1", "https://x.test:8443/v1", "https://x.test/v1?a=1"):
        with pytest.raises(RuleError):
            _run(provider.validate_base_url(bad))
    monkeypatch.setattr(config.settings, "allow_private_model_hosts", False)
    with pytest.raises(RuleError, match="内网|解析"):
        _run(provider.validate_base_url("https://localhost/v1"))


# --- invariants -------------------------------------------------------------------

def test_invariants_detect_corruption():
    w = new_world()
    assert not list(invariants.find(w))
    broken = copy_world(w)
    broken["agents"]["wangjue"]["cash"] += 5
    broken["agents"]["npc-1"]["energy"] = 140
    broken["agents"]["npc-2"]["inventory"]["wood"] = -1
    broken["market"]["stock"]["ore"] = -3
    broken["agents"]["npc-3"]["sleeping"] = {"since": 0, "phase": "light"}
    broken["agents"]["npc-3"]["task"] = {"type": "farm"}
    found = " ".join(invariants.find(broken))
    for word in ("资金不守恒", "energy", "背包异常", "库存异常", "睡着"):
        assert word in found
    with pytest.raises(RuleError):
        invariants.check(broken)


# --- twin undo paths ------------------------------------------------------------------

def test_twin_buy_and_order_can_be_undone(sim):
    from app.domain.rules import twin
    from app.domain.tx import Tx

    w = sim.world
    tx = Tx(w)
    a = w["agents"]["wangjue"]
    inv.add(a["inventory"], "bread", 2)
    w["market"]["stock"]["bread"] -= 2
    a["cash"] -= 8
    w["treasury"] += 8
    twin.log(tx, "wangjue", {"kind": "buy", "item": "bread", "qty": 2, "unit": 4, "reversible": True, "text": "买面包"})
    entry = a["twin_log"][-1]["id"]
    text = twin.undo(tx, "wangjue", entry)
    assert "退给了商行" in text and a["cash"] == 80
    from app.domain.rules import book
    order = book.post(tx, "wangjue", "bid", "fish", 3, 2)
    twin.log(tx, "wangjue", {"kind": "order", "side": "bid", "item": "fish", "order": order["id"], "reversible": True})
    twin.undo(tx, "wangjue", w["agents"]["wangjue"]["twin_log"][-1]["id"])
    assert not book.open_orders(w, "wangjue")
    twin.log(tx, "wangjue", {"kind": "farm", "reversible": False})
    with pytest.raises(RuleError, match="无法撤销"):
        twin.undo(tx, "wangjue", w["agents"]["wangjue"]["twin_log"][-1]["id"])
    assert "卖出" in twin.describe({"kind": "sell", "item": "fish", "qty": 1, "unit": 2})


def test_twin_reject_and_limits(sim):
    from app.domain.rules import twin
    from app.domain.tx import Tx

    tx = Tx(sim.world)
    for i in range(7):
        twin.ask(tx, "wangjue", {"type": "buy", "item": "tool", "qty": i + 1}, 15 * (i + 1), "买工具")
    pending = sim.world["agents"]["wangjue"]["pending"]
    assert len(pending) == twin.MAX_PENDING
    twin.reject(tx, "wangjue", pending[0]["id"])
    assert len(sim.world["agents"]["wangjue"]["pending"]) == twin.MAX_PENDING - 1
    with pytest.raises(RuleError):
        twin.reject(tx, "wangjue", 123456789)


# --- fixes from the review ------------------------------------------------------------

def test_a_failing_hook_never_stops_the_clock(sim, monkeypatch):
    from app.domain.hooks import hooks
    from app.domain.rules.common import need

    def broken(tx, rand):
        tx.set(["treasury"], tx.state["treasury"])  # partial change that must roll back
        need(False, "boom")

    from app.domain.engine import _install

    _install()  # the real hooks first, then replace one of them
    monkeypatch.setattr(hooks, "after_tick", broken)
    t = sim.world["tick"]
    sim.ticks(3)
    assert sim.world["tick"] == t + 3
    assert any(e["type"] == "sys.error" for e in sim.events)


def test_festival_with_an_empty_treasury_is_paid_partially(sim):
    from app.domain.rules import society
    from app.domain.tx import Tx

    w = sim.world
    moved = w["treasury"] - 7
    w["agents"]["npc-1"]["cash"] += moved
    w["treasury"] = 7
    society.schedule_festival(Tx(w))
    assert w["treasury"] >= 0 and w["director"]["festival_day"] > 0


def test_sleeping_players_are_left_alone(sim):
    w = sim.world
    sim.online("wangjue")
    sim.online("zhangguo")
    a, b = w["agents"]["wangjue"], w["agents"]["zhangguo"]
    b["x"], b["z"] = a["x"], a["z"]
    b["sleeping"] = {"since": 0, "phase": "deep"}
    b["energy"] = 10
    b["path"], b["task"] = [], None
    sim.act("wangjue", {"type": "talk", "target": "zhangguo"})
    sim.ticks(2)
    assert w["agents"]["zhangguo"]["sleeping"]
    assert any("正在睡觉" in t for t in sim.texts())


def test_contract_rejects_unknown_items(sim):
    sim.online("wangjue")
    with pytest.raises(RuleError):
        sim.run({"type": "contract", "agent": "wangjue", "contract": {"never_sell": ["x" * 5000]}})


def test_undoing_a_twin_sale_returns_the_same_batches_for_what_was_received(sim):
    from app.domain.rules import market, twin
    from app.domain.tx import Tx

    w = sim.world
    inv.add(w["agents"]["wangjue"]["inventory"], "fish", 2, fresh=50)
    tx = Tx(w)
    data = market.merchant_sell(tx, "wangjue", "fish", 2)
    twin.log(tx, "wangjue", {"kind": "sell", "reversible": True, "item": "fish", "qty": 2, "unit": data["unit"],
                             "batches": data["batches"], "paid": data["cash"]})
    cash_after_sale = w["agents"]["wangjue"]["cash"]
    twin.undo(tx, "wangjue", w["agents"]["wangjue"]["twin_log"][-1]["id"])
    a = w["agents"]["wangjue"]
    assert a["inventory"]["fish"] == [{"qty": 2, "fresh": 50}]
    assert a["cash"] == cash_after_sale - data["cash"]
    assert money(w) == w["money_total"]
