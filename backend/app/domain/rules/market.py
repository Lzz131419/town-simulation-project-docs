"""The town merchant (商行): stock-based quotes and trades with the treasury.

The merchant is not a separate party: goods come from the shared market stock
and money flows to and from the treasury, so the economy stays closed.
"""

from __future__ import annotations

import math

from ..balance import balance
from ..content import ITEMS
from ..errors import need
from ..tx import Tx
from ..world import is_market_day
from . import famine


def quote(w: dict, item: str, side: str) -> int:
    if item == "spoiled":
        return 1
    rules = balance.pricing
    target = rules.basic_target_stock if item in rules.basic_items else rules.processed_target_stock
    stock = w["market"]["stock"].get(item, 0)
    mult = min(1.8, max(0.5, 1 + 0.4 * math.tanh((target - stock) / target)))

    def rounded(base: int) -> int:
        lo, hi = max(1, math.ceil(0.5 * base)), math.floor(1.8 * base)
        return min(hi, max(lo, math.floor(base * mult + 0.5)))

    sell_floor = max(1, math.ceil(0.5 * ITEMS[item]["sell"]))
    buy = max(sell_floor + 1, rounded(ITEMS[item]["buy"]))
    sell = min(buy - 1, rounded(ITEMS[item]["sell"]))
    mods = w["market"]["mods"]
    if w["tick"] < w["market"]["mods_until"] and item in mods:
        factor = mods[item]
        sell = max(sell_floor, math.floor(sell * factor + 0.5))
        buy = max(sell + 1, math.ceil(0.5 * ITEMS[item]["buy"]), math.floor(buy * factor + 0.5))
    if balance.famine.enabled and famine.active(w) and item in balance.famine.food_pressure_items:
        cfg = famine.effective(w)
        sell = min(buy - 1, max(sell_floor, math.floor(sell * cfg["food_sell_multiplier"] + 0.5)))
        buy = max(sell + 1, math.floor(buy * cfg["food_buy_multiplier"] + 0.5))
    if is_market_day(w):
        sell = min(buy - 1, math.floor(sell * balance.market_day.sell_multiplier + 0.5))
    # A poor treasury pays less: the merchant protects the town's cash.
    sell = max(1, min(sell, math.floor(sell * liquidity(w) + 0.5)))
    return buy if side == "buy" else sell


def liquidity(w: dict) -> float:
    """1.0 when the treasury is healthy, falling towards 0.25 as it empties."""
    return max(0.25, min(1.0, 0.25 + 0.75 * w["treasury"] / balance.pricing.healthy_treasury))


def buy_price(w: dict, a: dict, item: str) -> int:
    price = quote(w, item, "buy")
    if a["reputation"] >= balance.pricing.reputation_discount_at:
        floor = quote(w, item, "sell") + 1
        price = max(floor, math.floor(price * balance.pricing.reputation_buy_multiplier))
    return price


def touch_candle(tx: Tx, item: str, price: int, volume: int) -> None:
    """Track today's open/high/low/close/volume for the price chart and the newspaper."""
    today = tx.state["market"]["today"]
    c = today.get(item)
    if c is None:
        tx.set(["market", "today", item], {"o": price, "h": price, "l": price, "c": price, "v": volume})
        return
    tx.set(["market", "today", item], {
        "o": c["o"], "h": max(c["h"], price), "l": min(c["l"], price), "c": price, "v": c["v"] + volume,
    })


def merchant_buy(tx: Tx, aid: str, item: str, qty: int, *, budget_checked: bool) -> dict:
    """Resident buys from the merchant.  Returns event data."""
    from .. import inventory as inv
    from ..world import capacity

    w = tx.state
    a = w["agents"][aid]
    need(item != "spoiled", "没人想买变质食物")
    unit = buy_price(w, a, item)
    total = unit * qty
    need(w["market"]["stock"][item] >= qty, "商行库存不足")
    need(a["cash"] >= total, "余额不足")
    need(inv.total(a["inventory"]) + qty <= capacity(w, a), "背包已满")
    if budget_checked:
        c = a["contract"]
        need(a["cash"] - total >= c["reserve"], "购买会低于保留余额", "contract")
        need(a["spent_today"] + total <= c["daily_budget"], "已达今日自主支出上限", "contract")
    tx.transfer(aid, None, total)
    tx.agent_inc(aid, "spent_today", total)
    tx.stock(item, -qty)
    tx.give(aid, item, qty)
    tx.inc(["town", "trades"], 1)
    touch_candle(tx, item, unit, qty)
    return {"item": item, "qty": qty, "unit": unit, "cash": -total, "gains": {item: qty},
            "batches": [{"qty": qty, "fresh": 100}]}


def merchant_sell(tx: Tx, aid: str, item: str, qty: int, *, min_ratio: float | None = None) -> dict:
    from .. import inventory as inv

    w = tx.state
    a = w["agents"][aid]
    need(inv.qty(a["inventory"], item) >= qty, "物资不足")
    unit = quote(w, item, "sell")
    if min_ratio is not None:
        need(unit >= math.floor(ITEMS[item]["sell"] * min_ratio), "卖价低于委托契约的最低价", "contract")
    total = inv.sale_value(a["inventory"], item, qty, unit)
    need(w["treasury"] - total >= balance.pricing.buying_stops_below, "商行资金紧张，暂停收购")
    batches = tx.take(aid, item, qty)
    tx.stock(item, qty)
    tx.transfer(None, aid, total)
    tx.inc(["town", "trades"], 1)
    touch_candle(tx, item, unit, qty)
    return {"item": item, "qty": qty, "unit": unit, "cash": total, "costs": {item: qty}, "batches": batches}


def roll_candles(tx: Tx) -> None:
    """At midnight: today's candles become yesterday's; untraded items carry the quote."""
    w = tx.state
    closes = {}
    for item in ITEMS:
        if item == "spoiled":
            continue
        c = w["market"]["today"].get(item)
        q = quote(w, item, "buy")
        closes[item] = c or {"o": q, "h": q, "l": q, "c": q, "v": 0}
    tx.set(["market", "yesterday"], closes)
    tx.set(["market", "today"], {})


def ship_surplus(tx: Tx) -> None:
    """At midnight the merchant ships a quarter of any glut downstream (goods leave, money stays)."""
    w = tx.state
    shipped = {}
    for item in sorted(w["market"]["stock"]):
        rules = balance.pricing
        target = rules.basic_target_stock if item in rules.basic_items else rules.processed_target_stock
        glut = w["market"]["stock"][item] - 4 * target
        if glut > 0 and item != "spoiled":
            n = max(1, glut // 4)
            tx.stock(item, -n)
            shipped[item] = n
    spoiled = w["market"]["stock"].get("spoiled", 0)
    if spoiled:
        tx.stock("spoiled", -spoiled)
    if shipped:
        tx.emit("market.shipped", None, "商行把积压的货装船运往下游", shipped=shipped)
