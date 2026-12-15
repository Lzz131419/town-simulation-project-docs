"""The town hall: proposals, votes and their execution."""

from __future__ import annotations

from ..balance import balance
from ..content import PROJECTS
from ..errors import need
from ..rand import Rand
from ..tx import Tx
from ..world import project_done, relation, residents
from . import civic, famine, progress
from .common import change_relation, remember

G = balance.governance
PARAM_NAMES = {
    "market_tax_pct": "交易税",
    "levy_pct": "公共维护金",
    "commission_reward_pct": "委托酬劳",
    "market_day_interval": "集市日间隔",
}
PARAM_UNITS = {"market_tax_pct": "%", "levy_pct": "%", "commission_reward_pct": "%", "market_day_interval": "天"}
KINDS = ("param", "fund", "festival", "relief")


def describe(p: dict) -> str:
    if p["kind"] == "param":
        return f"把{PARAM_NAMES[p['param']]}调整为{p['value']}{PARAM_UNITS[p['param']]}"
    if p["kind"] == "fund":
        return f"从公库拨款{p['amount']}镇币修建{PROJECTS[p['project']]['name']}"
    if p["kind"] == "relief":
        return "商行开仓赈济，向每户分发粮食"
    return "举办一场灯会"


def available(w: dict) -> int:
    """Treasury cash not already earmarked for unfinished public works."""
    reserved = sum(s["progress"].get("cash", 0) for s in w["projects"].values() if not s["done"])
    return w["treasury"] - reserved


def eligible(w: dict) -> set[str]:
    """Voters counted for quorum: living system residents, present players,
    and twins told to vote."""
    return {a["id"] for a in residents(w)
            if a["kind"] == "npc" or not a["away"] or a["contract"]["vote"] != "abstain"}


def open_proposals(w: dict) -> list[dict]:
    return [p for p in w["proposals"]["items"] if p["status"] == "open"]


def propose(tx: Tx, aid: str, spec: dict) -> dict:
    w = tx.state
    a = w["agents"][aid]
    need(isinstance(spec, dict) and spec.get("kind") in KINDS, "议案类型不正确")
    need(len(open_proposals(w)) < G.max_open_proposals, "议事厅的议案已经排满了")
    need(not any(p["by"] == aid for p in open_proposals(w)), "你已经有一项议案在表决中")
    kind = spec["kind"]
    p = {"id": w["proposals"]["next_id"], "by": aid, "kind": kind, "opened": w["tick"],
         "closes": w["tick"] + G.vote_ticks, "votes": {}, "status": "open", "result": None}
    if kind == "param":
        name, value = spec.get("param"), spec.get("value")
        need(name in G.params, "没有这项可议参数")
        lo, hi, _ = G.params[name]
        need(type(value) is int and lo <= value <= hi, f"{PARAM_NAMES[name]}应在{lo}至{hi}之间")
        need(value != w["params"][name], "新数值与现行规定相同")
        p.update(param=name, value=value)
    elif kind == "fund":
        project, amount = spec.get("project"), spec.get("amount")
        need(project in PROJECTS and not project_done(w, project), "请选择尚未建成的工程")
        remaining = PROJECTS[project]["needs"].get("cash", 0) - w["projects"][project]["progress"].get("cash", 0)
        need(remaining > 0, "这项工程不缺镇币")
        need(type(amount) is int and 1 <= amount <= remaining, f"拨款应在1至{remaining}之间")
        need(amount <= available(w) // 2, "拨款不能超过公库可用资金的一半")
        p.update(project=project, amount=amount)
    elif kind == "relief":
        need(famine.active(w), "眼下没有饥荒，不必开仓赈济")
        f = famine.famine(w)
        need(f["relief_day"] is None, "本场饥荒已经赈过一次了")
        need(not any(q["kind"] == "relief" for q in open_proposals(w)), "已经有赈灾议案在表决中")
        need(w["market"]["stock"].get("grain", 0) >= 2, "商行存粮不足，无法开仓")
    else:
        need(project_done(w, "lantern_street"), "要先建成灯笼街才能办灯会")
        need(w["treasury"] >= G.festival_cost, "公库不够办灯会")
    reason = spec.get("reason", "")
    need(isinstance(reason, str) and len(reason) <= 120, "理由最多120字")
    p["reason"] = reason
    p["text"] = describe(p)
    tx.inc(["proposals", "next_id"], 1)
    tx.push(["proposals", "items"], p)
    tx.emit("hall.proposed", aid, f"{a['name']}在议事厅提议：{p['text']}", proposal=p["id"], kind=kind)
    vote(tx, aid, p["id"], "yes")
    return p


def _index(w: dict, pid: int) -> int:
    for i, p in enumerate(w["proposals"]["items"]):
        if p["id"] == pid:
            return i
    need(False, "议案不存在")
    return -1


def vote(tx: Tx, aid: str, pid: int, choice: str) -> None:
    w = tx.state
    need(choice in ("yes", "no"), "请选择赞成或反对")
    i = _index(w, pid)
    p = w["proposals"]["items"][i]
    need(p["status"] == "open", "表决已经结束")
    first = aid not in p["votes"]
    tx.set(["proposals", "items", i, "votes", aid], choice)
    a = w["agents"][aid]
    if first:
        progress.record(tx, aid, "vote", 4)
        if aid != p["by"]:
            change_relation(tx, p["by"], aid, 2 if choice == "yes" else -1)
    tx.emit("hall.vote", aid, f"{a['name']}对“{p['text']}”投了{'赞成' if choice == 'yes' else '反对'}票",
            proposal=pid, choice=choice)


def npc_choice(w: dict, a: dict, p: dict, rand: Rand) -> str | None:
    """Rule-based stance of a system resident (used when no model deliberated)."""
    score = (relation(a, p["by"]) - 40) / 40
    pers = a["personality"]
    if p["kind"] == "param":
        delta = p["value"] - w["params"][p["param"]]
        if p["param"] in ("market_tax_pct", "levy_pct"):
            score += -0.8 * delta / 2 if pers in ("merchant", "diligent") else -0.2 * delta
            score += 0.3 * delta / 2 if pers == "generous" else 0
        elif p["param"] == "commission_reward_pct":
            score += 0.6 if delta > 0 else -0.3
        else:
            score += 0.4 if pers in ("sociable", "merchant") and delta < 0 else 0
    elif p["kind"] == "fund":
        score += 0.8 if pers in ("generous", "diligent") else 0.3
    elif p["kind"] == "relief":
        score += 0.8 if pers in ("generous", "diligent") else (-0.3 if pers == "merchant" else 0.2)
        score += 0.6 if a["hunger"] >= 60 else 0
    else:
        score += 1.0 if pers in ("sociable", "generous") else (-0.3 if pers == "quiet" else 0.3)
    score += rand.random(f"vote:{p['id']}:{a['id']}") - 0.5
    if abs(score) < 0.15 and pers in ("introvert", "quiet"):
        return None
    return "yes" if score > 0 else "no"


def twin_choice(w: dict, a: dict, p: dict) -> str | None:
    policy = a["contract"]["vote"]
    if policy in ("yes", "no"):
        return policy
    if policy == "with_friends":
        return "yes" if relation(a, p["by"]) >= 60 else None
    return None


def resolve_due(tx: Tx, rand: Rand) -> None:
    w = tx.state
    for p in list(open_proposals(w)):
        if w["tick"] < p["closes"]:
            continue
        for a in residents(w):
            if a["id"] in p["votes"]:
                continue
            if a["kind"] == "npc":
                choice = npc_choice(w, a, p, rand)
            elif a["control"] == "auto":
                choice = twin_choice(w, a, p)
            else:
                choice = None
            if choice:
                vote(tx, a["id"], p["id"], choice)
        _close(tx, p["id"])


def _close(tx: Tx, pid: int) -> None:
    w = tx.state
    i = _index(w, pid)
    p = w["proposals"]["items"][i]
    yes = sum(1 for v in p["votes"].values() if v == "yes")
    no = len(p["votes"]) - yes
    turnout = len(p["votes"]) / max(1, len(eligible(w) | set(p["votes"])))
    passed = yes > no and turnout >= G.quorum
    status = "passed" if passed else "rejected"
    result = f"赞成{yes}、反对{no}，投票率{round(turnout * 100)}%"
    if passed:
        result += "；" + _execute(tx, p)
    tx.set(["proposals", "items", i, "status"], status)
    tx.set(["proposals", "items", i, "result"], result)
    tx.emit("hall.closed", p["by"], f"议案“{p['text']}”{'通过' if passed else '未通过'}（{result}）",
            proposal=pid, passed=passed, yes=yes, no=no, turnout=round(turnout, 2))
    remember(tx, p["by"], f"我提的议案{'通过了' if passed else '没通过'}", topic="civic", importance=3)
    # Keep only the last 20 closed proposals in the live world.
    items = tx.state["proposals"]["items"]
    closed = [q for q in items if q["status"] != "open"]
    if len(closed) > 20:
        drop = {q["id"] for q in closed[:-20]}
        tx.set(["proposals", "items"], [q for q in items if q["id"] not in drop])


def _execute(tx: Tx, p: dict) -> str:
    w = tx.state
    if p["kind"] == "param":
        tx.set(["params", p["param"]], p["value"])
        if p["param"] == "market_day_interval":
            from .. import clock
            today = clock.day(w["tick"])
            tx.set(["market_day", "next_day"], min(w["market_day"]["next_day"], today + p["value"]))
        return f"{PARAM_NAMES[p['param']]}已调整为{p['value']}{PARAM_UNITS[p['param']]}"
    if p["kind"] == "fund":
        amount = min(p["amount"], max(0, available(w)))
        granted = civic.fund_project(tx, p["project"], amount)
        return f"拨款{granted}镇币已到位"
    if p["kind"] == "relief":
        # Never raises: the vote window is a whole day, so conditions may have
        # changed since the proposal; a raise here would stall the hall hook.
        result = famine.relief(tx, p["by"])
        if result.get("note"):
            return result["note"]
        return f"开仓放粮{result['given']}份，居民分得粮食，饥饿稍解"
    from . import society
    return society.schedule_festival(tx)
