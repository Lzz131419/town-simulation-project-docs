"""Inventories: plain integers for durable goods, freshness batches for food.

A perishable item is stored as a list of {"qty", "fresh"} batches sorted from
least to most fresh.  Every function is deterministic and works in place.
"""

from __future__ import annotations

from .content import ITEMS, PERISHABLES


def empty() -> dict:
    return {item: ([] if item in PERISHABLES else 0) for item in ITEMS}


def qty(inventory: dict, item: str) -> int:
    value = inventory.get(item, 0)
    return sum(b["qty"] for b in value) if isinstance(value, list) else value


def total(inventory: dict) -> int:
    return sum(qty(inventory, item) for item in inventory)


def add(inventory: dict, item: str, n: int, fresh: int = 100) -> None:
    if type(n) is not int or n < 0:
        raise ValueError("库存数量不正确")
    if item not in PERISHABLES:
        inventory[item] = inventory.get(item, 0) + n
        return
    batches = inventory.setdefault(item, [])
    if not n:
        return
    for batch in batches:
        if batch["fresh"] == fresh:
            batch["qty"] += n
            break
    else:
        batches.append({"qty": n, "fresh": fresh})
    batches.sort(key=lambda b: b["fresh"])


def peek(inventory: dict, item: str, n: int) -> list[dict]:
    """The batches `take` would remove, without changing anything."""
    value = inventory.get(item, 0)
    if not isinstance(value, list):
        return [{"qty": n, "fresh": 100}] if n else []
    out = []
    for batch in value:
        count = min(n, batch["qty"])
        if count:
            out.append({"qty": count, "fresh": batch["fresh"]})
            n -= count
        if not n:
            break
    return out


def take(inventory: dict, item: str, n: int) -> None:
    if qty(inventory, item) < n:
        raise ValueError("物资不足")
    value = inventory.get(item, 0)
    if not isinstance(value, list):
        inventory[item] = value - n
        return
    for batch in value:
        count = min(n, batch["qty"])
        batch["qty"] -= count
        n -= count
        if not n:
            break
    inventory[item] = [b for b in value if b["qty"]]


def take_freshest(inventory: dict, item: str, n: int) -> None:
    """Remove the freshest units first (used to reverse a same-day purchase exactly)."""
    if qty(inventory, item) < n:
        raise ValueError("物资不足")
    value = inventory.get(item, 0)
    if not isinstance(value, list):
        inventory[item] = value - n
        return
    for batch in reversed(value):
        count = min(n, batch["qty"])
        batch["qty"] -= count
        n -= count
        if not n:
            break
    inventory[item] = [b for b in value if b["qty"]]


def fresh_units(inventory: dict, item: str, at_least: int) -> int:
    value = inventory.get(item, 0)
    if not isinstance(value, list):
        return value
    return sum(b["qty"] for b in value if b["fresh"] >= at_least)


def decay(inventory: dict, amount: int) -> int:
    """Age all food batches; anything at zero freshness becomes spoiled."""
    spoiled = 0
    for item in sorted(PERISHABLES):
        kept = []
        for batch in inventory.get(item, []):
            fresh = batch["fresh"] - amount
            if fresh <= 0:
                spoiled += batch["qty"]
            else:
                kept.append({"qty": batch["qty"], "fresh": fresh})
        inventory[item] = kept
    if spoiled:
        inventory["spoiled"] = inventory.get("spoiled", 0) + spoiled
    return spoiled


def spoiling(inventory: dict, amount: int) -> int:
    """How many units the next decay would spoil (for previews and events)."""
    return sum(
        b["qty"] for item in PERISHABLES for b in inventory.get(item, []) if b["fresh"] - amount <= 0
    )


def sale_value(inventory: dict, item: str, n: int, unit: int) -> int:
    """Price n units that `take` would remove; stale food sells for less."""
    if item not in PERISHABLES:
        return n * unit
    return sum(max(1, unit * (100 + b["fresh"]) // 200) * b["qty"] for b in peek(inventory, item, n))


def valid(inventory: dict) -> bool:
    for item, value in inventory.items():
        if item in PERISHABLES:
            if not isinstance(value, list):
                return False
            for b in value:
                if type(b.get("qty")) is not int or b["qty"] <= 0:
                    return False
                if type(b.get("fresh")) is not int or not 0 < b["fresh"] <= 100:
                    return False
        elif type(value) is not int or value < 0:
            return False
    return True
