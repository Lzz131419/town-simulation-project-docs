"""Command dispatch.  Every way of changing the world goes through here."""

from __future__ import annotations

from typing import Callable

from .errors import RuleError, need
from .hooks import hooks
from .rules import actions, plans
from .tick import stride, tick
from .tx import Tx

Handler = Callable[[Tx, dict], object]


def _agent(tx: Tx, cmd: dict) -> str:
    aid = cmd.get("agent")
    need(isinstance(aid, str) and aid in tx.state["agents"], "居民不存在")
    return aid


def _act(tx: Tx, cmd: dict) -> object:
    aid = _agent(tx, cmd)
    source = cmd.get("source", "manual")
    need(source in actions.SOURCES, "行动来源不正确")
    a = tx.state["agents"][aid]
    if source == "manual":
        need(not a["sleeping"], "正在睡觉，等醒来再说")
        if a["task"] or a["path"]:
            actions.cancel(tx, aid, "改变主意")
        if a["control"] != "manual":
            plans.set_control(tx, aid, "manual")
    return actions.start(tx, aid, cmd.get("action"), source)


def _cancel(tx: Tx, cmd: dict) -> None:
    actions.cancel(tx, _agent(tx, cmd), "玩家取消")


def _wake(tx: Tx, cmd: dict) -> None:
    from .rules import body

    aid = _agent(tx, cmd)
    need(tx.state["agents"][aid]["sleeping"], "没有在睡觉")
    body.wake(tx, aid, "manual")


def _control(tx: Tx, cmd: dict) -> None:
    aid = _agent(tx, cmd)
    plans.set_control(tx, aid, cmd.get("mode"))


def _plan(tx: Tx, cmd: dict) -> object:
    aid = _agent(tx, cmd)
    source = cmd.get("source", "manual")
    if "_job" in cmd:
        agent = tx.state["agents"][aid]
        need(not agent["away"], "已离线，保留原计划")
        need(agent["plan"] == cmd["_expected"], "个人计划已更改，已忽略过期结果")
    need(source in ("manual", "ai"), "计划来源不正确")
    summary = cmd.get("summary", "")
    need(isinstance(summary, str), "计划说明不正确")
    return plans.set_plan(tx, aid, cmd.get("steps"), summary=summary, source=source)


def _contract(tx: Tx, cmd: dict) -> object:
    return plans.set_contract(tx, _agent(tx, cmd), cmd.get("contract"))


def _presence(tx: Tx, cmd: dict) -> None:
    """Players leaving hand control to their twin; returning takes it back."""
    aid = _agent(tx, cmd)
    away = cmd.get("away")
    need(isinstance(away, bool), "在线状态不正确")
    a = tx.state["agents"][aid]
    need(a["kind"] == "player", "只有玩家有在线状态")
    if a["away"] == away:
        return
    tx.agent_set(aid, "away", away)
    if away:
        tx.agent_set(aid, "away_since", tx.state["tick"])
        if a["control"] == "manual":
            tx.agent_set(aid, "control", "auto")
            tx.agent_set(aid, "next_think", tx.state["tick"])
        tx.emit("presence", aid, f"{a['name']}离开了，分身接手生活", away=True)
    else:
        if a["control"] == "auto":
            tx.agent_set(aid, "control", "manual")
        tx.emit("presence", aid, f"{a['name']}回来了", away=False, since=a.get("away_since"))


HANDLERS: dict[str, Handler] = {
    "tick": lambda tx, cmd: tick(tx, walk=cmd.get("walk", True)),
    "stride": lambda tx, cmd: stride(tx),
    "act": _act,
    "cancel": _cancel,
    "wake": _wake,
    "control": _control,
    "plan": _plan,
    "contract": _contract,
    "presence": _presence,
}


def dispatch(tx: Tx, cmd: dict) -> object:
    need(isinstance(cmd, dict), "命令格式不正确")
    kind = cmd.get("type")
    handler = HANDLERS.get(kind) or hooks.commands.get(kind)
    if handler is None:
        raise RuleError(f"未知命令：{kind}", "unknown")
    return handler(tx, cmd)
