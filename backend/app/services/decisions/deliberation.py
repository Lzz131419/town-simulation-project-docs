"""Deliberation layer: where model calls may enter the world.

The kernel never calls a model.  At decision points it emits `think.request`
events; the command worker (outside the kernel) may answer one with an `intent`
command produced by a model.  Every tool call in an intent is validated like
any other command, and each resident has a daily deliberation budget.  When
no model is configured nothing answers and the rule-based layers carry on.
"""

from __future__ import annotations

from ...domain import clock, inventory as inv
from ...domain.balance import balance
from ...domain.content import ACTIONS, ITEMS, PROJECTS, RECIPES
from ...domain.errors import RuleError, need
from ...domain.rand import Rand
from ...domain.rules import actions, book, famine, hall
from ...domain.rules.common import bubble
from ...domain.rules.market import quote
from ...domain.tx import Tx
from ...domain.world import project_done, residents

TOOLS = ("focus", "vote", "propose", "order", "say")
MAX_CALLS = 4


def request_thinking(tx: Tx, reason: str) -> None:
    """Emit decision points for system residents with budget left today."""
    w = tx.state
    today = clock.day(w["tick"])
    for a in residents(w):
        if a["kind"] != "npc" or a["sleeping"]:
            continue
        used = a["thinks"]["n"] if a["thinks"]["day"] == today else 0
        if used >= balance.minds.daily_deliberations:
            continue
        tx.emit("think.request", a["id"], "", reason=reason)


def intent(tx: Tx, cmd: dict) -> dict:
    """Apply a model deliberation for a system resident."""
    w = tx.state
    aid = cmd.get("agent")
    need(isinstance(aid, str) and aid in w["agents"], "居民不存在")
    a = w["agents"][aid]
    need(a["kind"] == "npc", "只有系统居民通过深思层行动；玩家使用计划")
    today = clock.day(w["tick"])
    used = a["thinks"]["n"] if a["thinks"]["day"] == today else 0
    need(used < balance.minds.daily_deliberations, "今天的深思次数已用完", "budget")
    calls = cmd.get("calls")
    need(isinstance(calls, list) and len(calls) <= MAX_CALLS, f"最多{MAX_CALLS}个调用")
    summary = cmd.get("summary", "")
    need(isinstance(summary, str) and len(summary) <= 200, "说明最多200字")
    tx.agent_set(aid, "thinks", {"day": today, "n": used + 1})
    applied, rejected = [], []
    for call in calls:
        try:
            with tx.attempt():
                applied.append(_call(tx, aid, call))
        except RuleError as error:
            rejected.append(str(error))
    tx.emit("think", aid, f"{a['name']}想了想：{summary}" if summary else "", applied=applied,
            rejected=rejected, summary=summary)
    return {"applied": applied, "rejected": rejected}


def _call(tx: Tx, aid: str, call: object) -> str:
    need(isinstance(call, dict) and call.get("tool") in TOOLS, "未知工具")
    args = call.get("args") or {}
    need(isinstance(args, dict), "工具参数必须是对象")
    tool = call["tool"]
    w = tx.state
    if tool == "focus":
        kind = args.get("action")
        need(kind in ACTIONS and ACTIONS[kind]["category"] in ("production", "civic", "social", "leisure", "trade"),
             "不能把这个当作今天的重点")
        hours = args.get("hours", 4)
        need(type(hours) is int and 1 <= hours <= 12, "时长应为1至12小时")
        note = str(args.get("note", ""))[:60]
        tx.agent_set(aid, "intent", {"focus": kind, "until": w["tick"] + hours * clock.ticks_per_hour(), "note": note})
        return f"focus:{kind}"
    if tool == "vote":
        hall.vote(tx, aid, args.get("proposal"), args.get("choice"))
        return f"vote:{args.get('proposal')}"
    if tool == "propose":
        hall.propose(tx, aid, args)
        return "propose"
    if tool == "order":
        book.post(tx, aid, args.get("side"), args.get("item"), args.get("price"), args.get("qty"), source="ai")
        return "order"
    text = args.get("text")
    need(isinstance(text, str) and 0 < len(text.strip()) <= 40, "一句话最多40字")
    bubble(tx, aid, text.strip(), 4)
    return "say"


def say(tx: Tx, cmd: dict) -> None:
    aid = cmd.get("agent")
    need(isinstance(aid, str) and aid in tx.state["agents"], "居民不存在")
    text = cmd.get("text")
    need(isinstance(text, str) and 0 < len(text.strip()) <= 40, "一句话最多40字")
    a = tx.state["agents"][aid]
    bubble(tx, aid, text.strip(), 4)
    tx.emit("say", aid, f"{a['name']}：{text.strip()}", line=text.strip())


# --- rule-based civic initiative and market making ------------------------------

def npc_proposals(tx: Tx, rand: Rand) -> None:
    """Every other morning one system resident may bring a matter to the hall."""
    w = tx.state
    if clock.day(w["tick"]) % 2 or any(w["agents"][p["by"]]["kind"] == "npc" for p in hall.open_proposals(w)):
        return
    npcs = [a for a in residents(w) if a["kind"] == "npc" and not a["sleeping"]]
    ideas = []
    for a in npcs:
        p = a["personality"]
        if p in ("generous", "diligent"):
            for pid in sorted(PROJECTS):
                s = w["projects"][pid]
                left = PROJECTS[pid]["needs"].get("cash", 0) - s["progress"].get("cash", 0)
                avail = hall.available(w) // 3
                if not s["done"] and left > 0 and avail >= 20:
                    ideas.append((a["id"], {"kind": "fund", "project": pid, "amount": min(left, avail),
                                            "reason": f"大家都盼着{PROJECTS[pid]['name']}早日建成"}))
                    break
        if p == "merchant" and w["params"]["market_tax_pct"] > 1:
            ideas.append((a["id"], {"kind": "param", "param": "market_tax_pct",
                                    "value": w["params"]["market_tax_pct"] - 1, "reason": "税低一点，买卖更活络"}))
        if p == "sociable" and project_done(w, "lantern_street") and \
                clock.day(w["tick"]) - w["director"]["festival_day"] >= 6:
            ideas.append((a["id"], {"kind": "festival", "reason": "好久没热闹热闹了"}))
        if famine.active(w) and p in ("generous", "diligent", "sociable"):
            f = famine.famine(w)
            if w["params"]["levy_pct"] > 0:
                ideas.append((a["id"], {"kind": "param", "param": "levy_pct", "value": 0,
                                        "reason": "饥荒当头，先免了维护金吧"}))
            if f["relief_day"] is None and w["market"]["stock"].get("grain", 0) >= 2 and \
                    not any(q["kind"] == "relief" for q in hall.open_proposals(w)):
                ideas.append((a["id"], {"kind": "relief", "reason": "粮价飞涨，请公库开仓赈济"}))
    if not ideas:
        return
    aid, spec = rand.choice("proposal", ideas)
    try:
        with tx.attempt():
            hall.propose(tx, aid, spec)
    except RuleError:
        return


def fill_bids(tx: Tx) -> None:
    """System residents with spare goods answer neighbours' bids that beat the shop."""
    w = tx.state
    for a in residents(w):
        if a["kind"] != "npc" or a["sleeping"]:
            continue
        for bid in sorted(w["book"]["orders"], key=lambda o: (-o["price"], o["id"])):
            if bid["side"] != "bid" or bid["aid"] == a["id"]:
                continue
            spare = inv.qty(a["inventory"], bid["item"]) - (2 if ITEMS[bid["item"]].get("food") else 0)
            if spare < 1 or bid["price"] < quote(w, bid["item"], "sell"):
                continue
            try:
                with tx.attempt():
                    book.post(tx, a["id"], "ask", bid["item"], bid["price"], min(spare, bid["remaining"]), source="auto")
            except RuleError:
                continue
            break


def market_making(tx: Tx, rand: Rand) -> None:
    """Merchant-minded residents list surplus a little under the shop price."""
    w = tx.state
    for a in residents(w):
        if a["personality"] != "merchant" or a["kind"] != "npc" or a["sleeping"]:
            continue
        if len(book.open_orders(w, a["id"])) >= 3:
            continue
        job_inputs = RECIPES.get(a["job"] or "", {}).get("inputs", {})
        for item in sorted(a["inventory"]):
            have = inv.qty(a["inventory"], item) - (2 if ITEMS[item].get("food") else 0) - job_inputs.get(item, 0) * 2
            if have < 3 or item in ("spoiled", "tool"):
                continue
            price = quote(w, item, "buy") - 1
            if price <= quote(w, item, "sell"):
                continue
            try:
                with tx.attempt():
                    book.post(tx, a["id"], "ask", item, price, min(3, have), source="auto")
            except RuleError:
                pass
            break


def cleanup_intents(tx: Tx) -> None:
    for a in residents(tx.state):
        if a.get("intent") and a["intent"]["until"] <= tx.state["tick"]:
            tx.agent_set(a["id"], "intent", None)


__all__ = ["intent", "say", "request_thinking", "npc_proposals", "market_making", "cleanup_intents", "actions"]
