"""Civic life: public work, delivery commissions, public works and flood defence."""

from __future__ import annotations

from itertools import combinations

from .. import clock, inventory as inv
from ..balance import balance
from ..content import DELIVERY_DAILY_LIMIT, PROJECTS, REQUESTS
from ..errors import need
from ..tx import Tx
from ..world import is_market_day, param
from .common import change_relation, change_reputation, goods_text, item_name, remember


def work(tx: Tx, aid: str) -> dict:
    from .market import liquidity

    pay = max(1, round(balance.economy.work_pay * liquidity(tx.state)))
    need(tx.state["treasury"] >= pay, "公共工作预算不足")
    tx.transfer(None, aid, pay)
    return {"cash": pay}


def commission_reward(w: dict, item: str) -> int:
    """Delivery pay, scaled by treasury liquidity and never paid out of the
    merchant's emergency reserve (see pricing.buying_stops_below)."""
    from .market import liquidity

    reward = round(REQUESTS[item]["reward"] * param(w, "commission_reward_pct") / 100 * liquidity(w))
    reward = max(1, reward * (balance.market_day.delivery_multiplier if is_market_day(w) else 1))
    return min(reward, max(0, w["treasury"] - balance.pricing.buying_stops_below))


def deliver(tx: Tx, aid: str, item: str) -> dict:
    w = tx.state
    a = w["agents"][aid]
    need(item in REQUESTS, "没有这项委托")
    req = REQUESTS[item]
    today = clock.day(w["tick"])
    done = a["deliveries"]["items"] if a["deliveries"]["day"] == today else []
    need(item not in done, "今天已经完成过这项委托")
    need(len(done) < DELIVERY_DAILY_LIMIT, f"每天最多完成{DELIVERY_DAILY_LIMIT}项委托")
    for key, n in req["inputs"].items():
        need(inv.qty(a["inventory"], key) >= n, f"委托需要{goods_text(req['inputs'])}")
    reward = commission_reward(w, item)
    need(reward >= 1, "公库紧张，委托报酬暂停发放")
    for key, n in req["inputs"].items():
        tx.take(aid, key, n)
        tx.stock(key, n)  # delivered goods return to the town's shared stock
    tx.transfer(None, aid, reward)
    tx.agent_set(aid, "deliveries", {"day": today, "items": [*done, item]})
    tx.inc(["town", "deliveries"], 1)
    change_reputation(tx, aid, balance.reputation.delivery_gain, "delivery")
    remember(tx, aid, f"完成了「{req['name']}」委托", topic="work")
    return {"request": item, "cash": reward, "costs": dict(req["inputs"]), "label": req["name"]}


def contribute(tx: Tx, aid: str, project: str, item: str, qty: int, *, budget_checked: bool) -> dict:
    w = tx.state
    a = w["agents"][aid]
    need(project in PROJECTS, "没有这项公共工程")
    state = w["projects"][project]
    need(not state["done"], "这项工程已经建成")
    needs = PROJECTS[project]["needs"]
    need(item in needs, f"这项工程不需要{item_name(item)}")
    remaining = needs[item] - state["progress"][item]
    need(remaining > 0, f"{item_name(item)}已经筹够")
    qty = min(qty, remaining)
    if item == "cash":
        need(a["cash"] >= qty, "余额不足")
        if budget_checked:
            need(a["cash"] - qty >= a["contract"]["reserve"]
                 and a["spent_today"] + qty <= a["contract"]["daily_budget"], "捐款超出自主预算", "contract")
        tx.transfer(aid, None, qty)
        tx.agent_inc(aid, "spent_today", qty)
    else:
        need(inv.qty(a["inventory"], item) >= qty, f"{item_name(item)}不足")
        tx.take(aid, item, qty)
    tx.inc(["projects", project, "progress", item], qty)
    tx.set(["projects", project, "contributors", aid], state["contributors"].get(aid, 0) + qty)
    remember(tx, aid, f"为{PROJECTS[project]['name']}捐了{qty}{'镇币' if item == 'cash' else '份' + item_name(item)}",
             topic="civic", importance=2)
    data = {"project": project, "item": item, "qty": qty}
    if item == "cash":
        data["cash"] = -qty
    else:
        data["costs"] = {item: qty}
    _maybe_complete(tx, project)
    return data


def fund_project(tx: Tx, project: str, amount: int) -> int:
    """Treasury allocation approved by the town hall."""
    w = tx.state
    state = w["projects"][project]
    remaining = PROJECTS[project]["needs"].get("cash", 0) - state["progress"].get("cash", 0)
    amount = max(0, min(amount, remaining))
    if amount:
        tx.inc(["projects", project, "progress", "cash"], amount)
        _maybe_complete(tx, project)
    return amount


def _maybe_complete(tx: Tx, project: str) -> None:
    w = tx.state
    state = w["projects"][project]
    if state["done"] or any(state["progress"][k] < n for k, n in PROJECTS[project]["needs"].items()):
        return
    tx.set(["projects", project, "done"], True)
    spec = PROJECTS[project]
    tx.emit("project.completed", None, f"{spec['name']}落成！{spec['effect']}", project=project)
    for aid in sorted(state["contributors"]):
        remember(tx, aid, f"亲眼看着{spec['name']}落成", topic="civic", importance=4)
        change_reputation(tx, aid, 3, "project")


# --- flood defence --------------------------------------------------------------

def start_flood(tx: Tx) -> None:
    w = tx.state
    flood = w["director"]["flood"]
    if flood and not flood["settled"]:
        return
    rules = balance.flood
    tx.set(["director", "flood"], {
        "goal": rules.goal, "donated": 0, "deadline": w["tick"] + rules.deadline_ticks,
        "participants": [], "settled": False, "outcome": None,
    })
    hours = rules.deadline_ticks // clock.ticks_per_hour()
    tx.emit("flood", None, f"暴雨预警！全镇筑堤防洪：{hours}小时内需要{rules.goal}份木材",
            phase="warning", goal=rules.goal, deadline=w["tick"] + rules.deadline_ticks)


def reinforce(tx: Tx, aid: str) -> dict:
    w = tx.state
    flood = w["director"]["flood"]
    rules = balance.flood
    need(flood and not flood["settled"] and w["tick"] < flood["deadline"], "现在没有筑堤任务")
    need(flood["donated"] < flood["goal"], "河堤已经加固好了")
    need(inv.qty(w["agents"][aid]["inventory"], "wood") >= rules.wood_per_contribution,
         f"筑堤需要{rules.wood_per_contribution}份木材")
    tx.take(aid, "wood", rules.wood_per_contribution)
    tx.inc(["director", "flood", "donated"], rules.wood_per_contribution)
    if aid not in flood["participants"]:
        tx.push(["director", "flood", "participants"], aid)
    return {"costs": {"wood": rules.wood_per_contribution}, "donated": flood["donated"], "goal": flood["goal"]}


def settle_flood(tx: Tx) -> None:
    w = tx.state
    flood = w["director"]["flood"]
    if not flood or flood["settled"] or w["tick"] < flood["deadline"]:
        return
    tx.set(["director", "flood", "settled"], True)
    people = list(flood["participants"])
    if flood["donated"] >= flood["goal"]:
        tx.set(["director", "flood", "outcome"], "success")
        for a, b in combinations(people, 2):
            change_relation(tx, a, b, 10)
            change_relation(tx, b, a, 10)
        for aid in people:
            change_reputation(tx, aid, 5, "flood")
            remember(tx, aid, "和大家一起守住了河堤", topic="civic", about=[p for p in people if p != aid], importance=4)
        tx.emit("flood", None, "筑堤成功！暴雨中石桥安然无恙", phase="settled", outcome="success", participants=people)
        return
    tx.set(["director", "flood", "outcome"], "failed")
    closure = balance.director.bridge_closed_ticks * balance.flood.failure_bridge_multiplier
    if not w["projects"]["bridge_repair"]["done"]:
        tx.set(["director", "bridge_closed_until"], max(w["director"]["bridge_closed_until"], w["tick"] + closure))
    stock = w["market"]["stock"]
    lost = {}
    for item in sorted(k for k, v in stock.items() if v > 0 and k != "spoiled")[:3]:
        n = int(stock[item] * balance.flood.market_loss_rate)
        if n:
            tx.stock(item, -n)
            lost[item] = n
    for aid in people:
        change_reputation(tx, aid, 2, "flood")
    tx.emit("flood", None, "筑堤失败，洪水漫过集市，冲走了一些货物", phase="settled", outcome="failed",
            participants=people, lost=lost)
