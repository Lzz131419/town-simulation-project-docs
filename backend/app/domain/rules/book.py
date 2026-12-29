"""Resident-to-resident limit order book with escrow.

Bids escrow cash at the bid price; asks escrow the goods themselves.  A new
order matches the best resting orders on the other side (price, then time);
trades happen at the resting order's price.  The seller pays the town's
market tax to the treasury (no tax on market day).
"""

from __future__ import annotations

from .. import clock, inventory as inv
from ..balance import balance
from ..content import ITEMS
from ..errors import need
from ..tx import Tx
from ..world import is_market_day, param
from . import progress
from .common import change_reputation, remember
from .market import touch_candle

B = balance.book
SIDES = ("bid", "ask")


def open_orders(w: dict, aid: str | None = None) -> list[dict]:
    return [o for o in w["book"]["orders"] if aid is None or o["aid"] == aid]


def _replace(tx: Tx, order_id: int, order: dict | None) -> None:
    orders = [dict(o) for o in tx.state["book"]["orders"]]
    out = []
    for o in orders:
        if o["id"] == order_id:
            if order is not None:
                out.append(order)
        else:
            out.append(o)
    tx.set(["book", "orders"], out)


def post(tx: Tx, aid: str, side: str, item: str, price: int, qty: int, *, source: str = "manual") -> dict:
    w = tx.state
    a = w["agents"][aid]
    need(side in SIDES, "挂单方向不正确")
    need(item in ITEMS and item != "spoiled", "请选择有效的物资")
    need(type(price) is int and B.min_price <= price <= B.max_price, f"单价应在{B.min_price}至{B.max_price}之间")
    need(type(qty) is int and 1 <= qty <= B.max_quantity, f"数量应在1至{B.max_quantity}之间")
    need(len(open_orders(w, aid)) < B.max_open_orders, f"最多同时挂{B.max_open_orders}笔单")
    oid = w["book"]["next_id"]
    order = {
        "id": oid, "aid": aid, "side": side, "item": item, "price": price, "qty": qty,
        "remaining": qty, "created": w["tick"], "expires": w["tick"] + B.ttl_ticks,
        "escrow_cash": 0, "goods": [], "source": source,
    }
    if side == "bid":
        total = price * qty
        need(a["cash"] >= total, "余额不足以托管买单资金")
        if source in ("auto", "twin"):
            need(a["cash"] - total >= a["contract"]["reserve"], "买单会低于保留余额", "contract")
            need(a["spent_today"] + total <= a["contract"]["daily_budget"], "已达今日自主支出上限", "contract")
            tx.agent_inc(aid, "spent_today", total)
        tx.cash(aid, -total)
        order["escrow_cash"] = total
    else:
        need(inv.qty(a["inventory"], item) >= qty, "物资不足，无法挂卖单")
        order["goods"] = tx.take(aid, item, qty)
    tx.inc(["book", "next_id"], 1)
    tx.push(["book", "orders"], order)
    verb = "求购" if side == "bid" else "出售"
    tx.emit("book.posted", aid, f"{a['name']}挂单{verb}{qty}份{ITEMS[item]['name']}，每份{price}镇币",
            order=oid, side=side, item=item, price=price, qty=qty, source=source)
    _match(tx, oid)
    return next((o for o in tx.state["book"]["orders"] if o["id"] == oid), {**order, "remaining": 0})


def _match(tx: Tx, oid: int) -> None:
    while True:
        w = tx.state
        incoming = next((o for o in w["book"]["orders"] if o["id"] == oid), None)
        if incoming is None:
            return
        if incoming["side"] == "bid":
            resting = sorted((o for o in w["book"]["orders"] if o["side"] == "ask" and o["item"] == incoming["item"]
                              and o["aid"] != incoming["aid"] and o["price"] <= incoming["price"]),
                             key=lambda o: (o["price"], o["id"]))
        else:
            resting = sorted((o for o in w["book"]["orders"] if o["side"] == "bid" and o["item"] == incoming["item"]
                              and o["aid"] != incoming["aid"] and o["price"] >= incoming["price"]),
                             key=lambda o: (-o["price"], o["id"]))
        if not resting:
            return
        other = resting[0]
        bid, ask = (incoming, other) if incoming["side"] == "bid" else (other, incoming)
        _trade(tx, bid, ask, other["price"], min(bid["remaining"], ask["remaining"]))


def _trade(tx: Tx, bid: dict, ask: dict, price: int, qty: int) -> None:
    w = tx.state
    buyer, seller = bid["aid"], ask["aid"]
    total = price * qty
    tax = 0 if is_market_day(w) else total * param(w, "market_tax_pct") // 100
    # Cash: the bid escrow paid at the bid price; refund any price improvement.
    bid_paid = bid["price"] * qty
    new_bid = {**bid, "remaining": bid["remaining"] - qty, "escrow_cash": bid["escrow_cash"] - bid_paid}
    if bid_paid > total:
        tx.cash(buyer, bid_paid - total)
    tx.cash(seller, total - tax)
    if tax:
        tx.treasury(tax)
    # Goods: oldest escrowed batches go to the buyer.
    goods, moved, need_qty = [], [], qty
    for batch in ask["goods"]:
        take = min(need_qty, batch["qty"])
        if take:
            moved.append({"qty": take, "fresh": batch["fresh"]})
            need_qty -= take
        if batch["qty"] - take:
            goods.append({"qty": batch["qty"] - take, "fresh": batch["fresh"]})
    for batch in moved:
        tx.give(buyer, ask["item"], batch["qty"], batch["fresh"])
    new_ask = {**ask, "remaining": ask["remaining"] - qty, "goods": goods}
    _replace(tx, bid["id"], new_bid if new_bid["remaining"] else None)
    _replace(tx, ask["id"], new_ask if new_ask["remaining"] else None)
    if not new_bid["remaining"] and new_bid["escrow_cash"]:
        tx.cash(buyer, new_bid["escrow_cash"])
    touch_candle(tx, ask["item"], price, qty)
    tx.inc(["town", "trades"], 1)
    a, b = w["agents"][buyer], w["agents"][seller]
    name = ITEMS[ask["item"]]["name"]
    for aid, other, verb in ((buyer, seller, "买到"), (seller, buyer, "卖给")):
        change_reputation(tx, aid, balance.reputation.trade_gain, "trade")
        progress.record(tx, aid, "book_trade", 4)
        if w["agents"][aid]["kind"] == "player" and w["agents"][aid]["control"] == "manual":
            tx.inc(["agents", aid, "style", "trade"], 1)
    remember(tx, buyer, f"从{b['name']}那里买到{qty}份{name}", topic="trade", about=[seller])
    remember(tx, seller, f"把{qty}份{name}卖给了{a['name']}", topic="trade", about=[buyer])
    tx.emit("book.trade", seller, f"{b['name']}以每份{price}镇币把{qty}份{name}卖给{a['name']}",
            buyer=buyer, seller=seller, item=ask["item"], qty=qty, price=price, tax=tax,
            bid=bid["id"], ask=ask["id"])


def cancel(tx: Tx, aid: str, oid: int, reason: str = "cancelled") -> None:
    w = tx.state
    order = next((o for o in w["book"]["orders"] if o["id"] == oid), None)
    need(order is not None, "挂单不存在或已成交")
    need(order["aid"] == aid or reason == "expired", "只能撤销自己的挂单")
    _refund(tx, order)
    _replace(tx, oid, None)
    a = w["agents"][order["aid"]]
    text = "挂单到期，已退回" if reason == "expired" else "撤销了挂单"
    tx.emit(f"book.{reason}", order["aid"], f"{a['name']}{text}（{ITEMS[order['item']]['name']}×{order['remaining']}）",
            order=oid, item=order["item"], qty=order["remaining"])


def _refund(tx: Tx, order: dict) -> None:
    if order["escrow_cash"]:
        tx.cash(order["aid"], order["escrow_cash"])
    for batch in order["goods"]:
        tx.give(order["aid"], order["item"], batch["qty"], batch["fresh"])


def expire(tx: Tx) -> None:
    for order in list(tx.state["book"]["orders"]):
        if order["expires"] <= tx.state["tick"]:
            cancel(tx, order["aid"], order["id"], "expired")


def best(w: dict, item: str, side: str, exclude: str | None = None) -> dict | None:
    """Best resting order on one side (lowest ask / highest bid)."""
    orders = [o for o in w["book"]["orders"] if o["item"] == item and o["side"] == side and o["aid"] != exclude]
    if not orders:
        return None
    return min(orders, key=lambda o: (o["price"], o["id"])) if side == "ask" else \
        min(orders, key=lambda o: (-o["price"], o["id"]))


def summary(w: dict) -> dict:
    """Depth per item for the UI: best bid/ask and quantities."""
    out = {}
    for item in sorted({o["item"] for o in w["book"]["orders"]}):
        bid, ask = best(w, item, "bid"), best(w, item, "ask")
        out[item] = {"bid": bid["price"] if bid else None, "ask": ask["price"] if ask else None}
    return out


__all__ = ["post", "cancel", "expire", "best", "summary", "open_orders", "clock"]
