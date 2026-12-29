"""Checks run after every command; a violation aborts the command."""

from __future__ import annotations

from . import inventory as inv
from .errors import RuleError
from .world import money


def check(w: dict) -> None:
    problems = list(find(w))
    if problems:
        raise RuleError("世界状态校验失败：" + "；".join(problems[:5]), "invariant")


def find(w: dict):
    if money(w) != w["money_total"]:
        yield f"资金不守恒（{money(w)} ≠ {w['money_total']}）"
    if w["treasury"] < 0:
        yield "公库为负"
    for item, n in w["market"]["stock"].items():
        if type(n) is not int or n < 0:
            yield f"商行库存异常：{item}"
    for aid, a in w["agents"].items():
        if type(a["cash"]) is not int or a["cash"] < 0:
            yield f"{aid} 现金异常"
        if not inv.valid(a["inventory"]):
            yield f"{aid} 背包异常"
        for key in ("energy", "hunger", "mood"):
            if not 0 <= a[key] <= 100:
                yield f"{aid} {key} 越界"
        if a["sleeping"] and (a["path"] or a["task"]):
            yield f"{aid} 睡着时仍在行动"
    for order in w["book"]["orders"]:
        if order["escrow_cash"] < 0 or order["remaining"] <= 0:
            yield f"挂单 {order['id']} 状态异常"
