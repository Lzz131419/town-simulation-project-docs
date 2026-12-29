"""Player-facing control: manual / plan / auto, plan queues and the twin contract."""

from __future__ import annotations

from ..balance import balance
from ..content import ACTIONS, ITEMS
from ..errors import RuleError, need
from ..tx import Tx
from . import actions
from .common import activity

MAX_PLAN = 8
MODES = ("manual", "plan", "auto")
CATEGORIES = ("production", "food", "trade", "civic", "social", "leisure", "rest")
VOTE_POLICIES = ("abstain", "with_friends", "yes", "no")


def set_control(tx: Tx, aid: str, mode: str) -> None:
    need(mode in MODES, "控制方式不正确")
    a = tx.state["agents"][aid]
    if a["control"] == mode:
        return
    tx.agent_set(aid, "control", mode)
    tx.agent_set(aid, "next_think", tx.state["tick"])
    label = {"manual": "亲自操作", "plan": "按计划行动", "auto": "交给分身托管"}[mode]
    tx.emit("control", aid, f"{a['name']}切换为{label}", mode=mode)


def set_plan(tx: Tx, aid: str, steps: list, *, summary: str = "", source: str = "manual") -> list[dict]:
    need(isinstance(steps, list) and len(steps) <= MAX_PLAN, f"计划最多{MAX_PLAN}步")
    clean = [actions.validate(step) for step in steps]
    for step in clean:
        need(step["type"] != "rest" or len(clean) == 1 or step is clean[-1], "“回家睡觉”只能放在计划最后")
    a = tx.state["agents"][aid]
    tx.agent_set(aid, "plan", clean)
    tx.emit("plan", aid, f"{a['name']}{'采纳了AI建议的' if source == 'ai' else '排好了'}{len(clean)}步计划",
            steps=len(clean), source=source, summary=summary[:300])
    return clean


def run_next(tx: Tx, aid: str) -> bool:
    """Start the next plan step when the resident is idle in plan mode."""
    w = tx.state
    a = w["agents"][aid]
    if a["control"] != "plan" or a["task"] or a["path"] or a["sleeping"]:
        return False
    if not a["plan"]:
        tx.agent_set(aid, "control", "manual")
        activity(tx, aid, "计划都完成了")
        tx.emit("plan.finished", aid, f"{a['name']}完成了全部计划")
        return False
    step = a["plan"][0]
    tx.set(["agents", aid, "plan"], a["plan"][1:])
    try:
        with tx.attempt():
            actions.start(tx, aid, step, "plan")
    except RuleError as error:
        fail(tx, aid, step, str(error))
        return False
    return True


def fail(tx: Tx, aid: str, step: dict, reason: str) -> None:
    a = tx.state["agents"][aid]
    retry = balance.minds.retry_ticks
    tx.agent_set(aid, "next_think", tx.state["tick"] + retry)
    activity(tx, aid, "等待新安排")
    if a["control"] == "plan":
        tx.agent_set(aid, "control", "manual")
        tx.emit("plan.paused", aid, f"{a['name']}的计划暂停：{reason}", step=step, reason=reason)
    else:
        tx.emit("action.blocked", aid, f"{a['name']}：{reason}", step=step, reason=reason)


def set_contract(tx: Tx, aid: str, contract: dict) -> dict:
    need(isinstance(contract, dict), "契约格式不正确")
    a = tx.state["agents"][aid]
    merged = {**a["contract"], **contract}
    need(set(merged) == set(a["contract"]), "契约包含未知条款")
    for key in ("reserve", "daily_budget", "ask_above"):
        need(type(merged[key]) is int and 0 <= merged[key] <= 10000, "金额条款必须是0至10000的整数")
    need(isinstance(merged["allow"], list) and set(merged["allow"]) <= set(CATEGORIES), "允许的行动类别不正确")
    need(isinstance(merged["never_sell"], list) and set(merged["never_sell"]) <= set(ITEMS),
         "禁售物资不正确")
    need(isinstance(merged["min_sell_ratio"], (int, float)) and 0 <= merged["min_sell_ratio"] <= 2,
         "最低卖价比例应在0至2之间")
    need(merged["vote"] in VOTE_POLICIES, "投票方式不正确")
    merged["min_sell_ratio"] = round(float(merged["min_sell_ratio"]), 2)
    merged["allow"] = sorted(set(merged["allow"]))
    merged["never_sell"] = sorted(set(merged["never_sell"]))
    tx.agent_set(aid, "contract", merged)
    tx.emit("contract", aid, f"{a['name']}更新了分身委托契约")
    return merged


def allowed(a: dict, kind: str) -> bool:
    """Whether the twin may do this on its own (players only; NPCs are unrestricted)."""
    if a["kind"] != "player":
        return True
    category = ACTIONS[kind]["category"]
    return category in ("move",) or category in a["contract"]["allow"]
