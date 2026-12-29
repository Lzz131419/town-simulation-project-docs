"""The offline twin's paper trail: approvals it asked for, decisions it can undo."""

from __future__ import annotations

from .. import clock, inventory as inv
from ..content import ACTIONS, ITEMS
from ..errors import need
from ..tx import Tx
from ..world import capacity
from . import actions, book

MAX_PENDING = 5
MAX_LOG = 40


def ask(tx: Tx, aid: str, action: dict, cost: int, why: str) -> bool:
    """Queue a spend above the contract threshold instead of doing it."""
    a = tx.state["agents"][aid]
    if any(p["action"] == action for p in a["pending"]) or len(a["pending"]) >= MAX_PENDING:
        return False
    pid = tx.serial()
    tx.push(["agents", aid, "pending"], {"id": pid, "tick": tx.state["tick"], "action": action, "cost": cost, "why": why})
    tx.emit("twin.ask", aid, f"{a['name']}的分身想{why}（{cost}镇币），等你回来批准", action=action, cost=cost, pending=pid)
    return True


def _take_pending(tx: Tx, aid: str, pid: int) -> dict:
    a = tx.state["agents"][aid]
    item = next((p for p in a["pending"] if p["id"] == pid), None)
    need(item is not None, "这条请求已经处理过了")
    tx.set(["agents", aid, "pending"], [p for p in a["pending"] if p["id"] != pid])
    return item


def approve(tx: Tx, aid: str, pid: int) -> None:
    item = _take_pending(tx, aid, pid)
    a = tx.state["agents"][aid]
    tx.emit("twin.approved", aid, f"{a['name']}批准了分身的请求", pending=pid)
    if a["task"] or a["path"]:
        actions.cancel(tx, aid, "执行已批准的请求")
    actions.start(tx, aid, item["action"], "manual")


def reject(tx: Tx, aid: str, pid: int) -> None:
    _take_pending(tx, aid, pid)
    a = tx.state["agents"][aid]
    tx.emit("twin.rejected", aid, f"{a['name']}拒绝了分身的请求", pending=pid)


def log(tx: Tx, aid: str, entry: dict) -> None:
    """Record a twin decision for the return summary; trades stay undoable that day."""
    w = tx.state
    entry = {"id": tx.serial(), "tick": w["tick"], "day": clock.day(w["tick"]), "undone": False, **entry}
    tx.push(["agents", aid, "twin_log"], entry)
    tx.trim(["agents", aid, "twin_log"], MAX_LOG)


def undo(tx: Tx, aid: str, entry_id: int) -> str:
    w = tx.state
    a = w["agents"][aid]
    entries = a.get("twin_log", [])
    idx = next((i for i, e in enumerate(entries) if e["id"] == entry_id), None)
    need(idx is not None, "找不到这条分身记录")
    e = entries[idx]
    need(not e["undone"], "已经撤销过了")
    need(e.get("reversible"), "这项决定无法撤销")
    need(e["day"] == clock.day(w["tick"]), "只能撤销当天的决定")
    kind, item, qty = e["kind"], e.get("item"), e.get("qty", 0)
    if kind == "sell":
        # Buy back exactly what was sold, for exactly what was received.
        total = e.get("paid", e["unit"] * qty)
        need(w["market"]["stock"][item] >= qty, "商行已经把货卖掉了")
        need(a["cash"] >= total, "余额不足以买回")
        need(inv.total(a["inventory"]) + qty <= capacity(w, a), "背包装不下")
        tx.transfer(aid, None, total)
        tx.stock(item, -qty)
        for batch in e.get("batches") or [{"qty": qty, "fresh": 100}]:
            tx.give(aid, item, batch["qty"], batch["fresh"])
        text = f"以原价{total}镇币买回了{qty}份{ITEMS[item]['name']}"
    elif kind == "buy":
        # Return the units bought today (still fresh), refunding what was paid.
        total = e.get("paid", e["unit"] * qty)
        need(inv.fresh_units(a["inventory"], item, 100) >= qty, "买来的东西已经用掉或不新鲜了")
        need(w["treasury"] >= total, "商行资金不足")
        tx.take_freshest(aid, item, qty)
        tx.stock(item, qty)
        tx.transfer(None, aid, total)
        text = f"把{qty}份{ITEMS[item]['name']}按原价{total}镇币退给了商行"
    elif kind == "order":
        book.cancel(tx, aid, e["order"])
        text = "撤下了分身挂的单"
    else:
        need(False, "这项决定无法撤销")
        text = ""
    tx.set(["agents", aid, "twin_log", idx, "undone"], True)
    tx.emit("twin.undo", aid, f"{a['name']}撤销分身的决定：{text}", entry=entry_id, kind=kind)
    return text


def describe(entry: dict) -> str:
    kind = entry["kind"]
    if kind in ("buy", "sell"):
        verb = "买入" if kind == "buy" else "卖出"
        return f"{verb}{entry['qty']}份{ITEMS[entry['item']]['name']}（每份{entry['unit']}镇币）"
    if kind == "order":
        return f"挂单{'求购' if entry.get('side') == 'bid' else '出售'}{ITEMS[entry['item']]['name']}"
    return ACTIONS.get(kind, {"name": kind})["name"]
