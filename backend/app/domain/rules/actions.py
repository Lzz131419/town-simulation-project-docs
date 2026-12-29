"""Resident actions: validation, walking to the place, and settlement on arrival."""

from __future__ import annotations

from .. import inventory as inv
from ..balance import balance
from ..content import (
    ACTIONS, CONSUMABLES, GIFT_ITEMS, ITEMS, PERISHABLES, PLACES, PROJECT_ITEMS,
    PROJECTS, QUANTITY_ACTIONS, RECIPES, REQUESTS, TARGET_ACTIONS, TOOL_BONUS,
)
from ..errors import RuleError, need
from ..grid import distance, route
from ..tx import Tx
from ..world import BUILDINGS, bridges_closed, capacity, home_spot, is_market_day, owned_home, relation
from . import body, civic, market, progress
from .common import (
    activity, bubble, change_relation, change_reputation, energy_cap, energy_cost, goods_text,
    remember, require_available,
)

SOURCES = ("manual", "plan", "auto", "twin", "ai")
# Twin decisions worth reviewing later; routine work is summarised from the event log instead.
TWIN_LOGGED = ("buy", "sell", "contribute", "upgrade_home", "deliver", "gift")
# Bookkeeping kept on a running task; never part of the action itself.
PHASE_KEYS = ("chase", "stay_until", "work_from")


def work_ticks(kind: str) -> int:
    """Ticks spent on the spot before the action settles (0 = settle on arrival)."""
    spec = ACTIONS[kind]
    if spec["category"] == "leisure" or kind == "visit":
        return balance.leisure.stay_ticks
    if kind in balance.work.by_kind:
        return balance.work.by_kind[kind]
    return balance.work.by_category.get(spec["category"], 0)


class _Rehearsal(RuleError):
    pass


def rehearse(tx: Tx, aid: str, task: dict) -> None:
    """Raise the RuleError `settle` would raise right now; otherwise change nothing."""
    try:
        with tx.attempt():
            settle(tx, aid, task)
            raise _Rehearsal("rehearsal")
    except _Rehearsal:
        return


def validate(raw: object) -> dict:
    """Normalise an action request; never trusts client or model input."""
    need(isinstance(raw, dict), "行动格式不正确")
    allowed = {"type", "item", "qty", "target", "place", "project"}
    need(set(raw) <= allowed, "行动包含未知字段")
    kind = raw.get("type")
    need(isinstance(kind, str) and kind in ACTIONS, "不支持的行动")
    qty = raw.get("qty", 1)
    need(type(qty) is int and 1 <= qty <= 10, "数量必须为1至10")
    need(kind in QUANTITY_ACTIONS or qty == 1, "这项行动每次只做一次")
    for field in ("item", "target", "place", "project"):
        if field in raw:
            need(isinstance(raw[field], str) and 0 < len(raw[field]) <= 40, "行动参数不正确")
    item = raw.get("item")
    if kind in ("buy", "sell"):
        need(item in ITEMS, "请选择有效的物资")
    elif kind == "contribute":
        need(raw.get("project") in PROJECTS, "请选择公共工程")
        need(item in PROJECT_ITEMS, "只能捐木材、布料或镇币")
    elif kind == "deliver":
        need(item in REQUESTS, "请选择一项委托")
    elif kind == "gift":
        item = item or "bread"
        need(item in GIFT_ITEMS, "请选择可以赠送的食物")
    else:
        need(item is None, "这项行动不需要物品")
    need("project" not in raw or kind == "contribute", "只有捐建需要选择工程")
    if kind in TARGET_ACTIONS:
        need(kind == "talk" or raw.get("target"), "请选择对象")
    else:
        need("target" not in raw, "这项行动不能指定居民")
    if kind == "go":
        need(raw.get("place") in PLACES, "地点不存在")
    else:
        need("place" not in raw, "只有“前往”可以指定地点")
    out = {"type": kind}
    if kind in QUANTITY_ACTIONS:
        out["qty"] = qty
    for field, value in (("item", item), ("target", raw.get("target")), ("place", raw.get("place")),
                         ("project", raw.get("project"))):
        if value is not None:
            out[field] = value
    return out


def destination(w: dict, a: dict, action: dict) -> dict:
    kind = action["type"]
    if kind == "go":
        p = PLACES[action["place"]]
        return {"x": p["x"], "z": p["z"], "name": p["name"]}
    if kind in ("rest", "upgrade_home", "home"):
        return home_spot(w, a)
    if kind in ("talk", "gift") and action.get("target"):
        other = w["agents"].get(action["target"])
        need(other is not None and other["id"] != a["id"], "请选择另一位居民")
        return {"x": other["x"], "z": other["z"], "name": f"{other['name']}身边"}
    if kind == "visit":
        other = w["agents"].get(action["target"])
        need(other is not None and other["id"] != a["id"], "请选择另一位居民")
        need(relation(a, other["id"]) >= balance.social.visit_min_relation, "还不够熟，不好意思去串门")
        hid = owned_home(w, other)
        need(hid, "对方还没有安家")
        door = BUILDINGS[hid]["door_tile"]
        return {"x": door[0], "z": door[1], "name": f"{other['name']}家"}
    p = PLACES[ACTIONS[kind]["place"]]
    return {"x": p["x"], "z": p["z"], "name": p["name"]}


def start(tx: Tx, aid: str, raw: dict, source: str = "manual") -> dict:
    w = tx.state
    a = w["agents"][aid]
    action = validate(raw)
    kind = action["type"]
    need(not a["sleeping"], "正在睡觉，等醒来再说")
    require_available(w, kind)
    if ACTIONS[kind]["place"] is None and kind != "go":
        settle(tx, aid, {**action, "source": source})
        return action
    dest = destination(w, a, action)
    path = route(a["x"], a["z"], dest["x"], dest["z"], bridges_closed(w))
    tx.agent_set(aid, "path", path)
    tx.agent_set(aid, "dest", {"x": dest["x"], "z": dest["z"], "name": dest["name"]})
    tx.agent_set(aid, "task", {**action, "source": source})
    activity(tx, aid, f"前往{dest['name']}")
    tx.emit("action.started", aid, f"{a['name']}前往{dest['name']}，准备{ACTIONS[kind]['name']}",
            kind=kind, source=source, dest=dest, steps=len(path))
    return action


def cancel(tx: Tx, aid: str, reason: str = "") -> None:
    a = tx.state["agents"][aid]
    if not a["task"] and not a["path"]:
        return
    tx.agent_set(aid, "task", None)
    tx.agent_set(aid, "path", [])
    tx.agent_set(aid, "dest", None)
    activity(tx, aid, "停下脚步")
    tx.emit("action.cancelled", aid, f"{a['name']}取消了当前行动", reason=reason)


def settle(tx: Tx, aid: str, task: dict) -> None:
    """Perform the action now that the resident is in place."""
    w = tx.state
    a = w["agents"][aid]
    kind = task["type"]
    source = task.get("source", "manual")
    auto = source in ("auto", "twin")
    need(not a["sleeping"], "正在睡觉")
    require_available(w, kind)
    cost = energy_cost(w, a, kind)
    need(kind == "rest" or a["energy"] >= cost, "精力不足，先休息一下")
    spec = ACTIONS[kind]
    before_cash = a["cash"]
    data: dict = {"kind": kind, "source": source}
    text = f"{a['name']}{spec['name']}"

    if kind in RECIPES:
        data.update(_produce(tx, aid, kind))
        text += f"，得到{goods_text(data['gains'])}"
        if data.get("hints"):
            text += "（" + "、".join(data["hints"]) + "）"
    elif kind in CONSUMABLES:
        data.update(_consume(tx, aid, kind))
        if data.get("stale"):
            text += "（不太新鲜了）"
    elif kind == "buy":
        data.update(market.merchant_buy(tx, aid, task["item"], task["qty"], budget_checked=auto))
        text = f"{a['name']}花{-data['cash']}镇币买了{task['qty']}份{ITEMS[task['item']]['name']}"
    elif kind == "sell":
        ratio = a["contract"]["min_sell_ratio"] if auto and a["kind"] == "player" else None
        if auto and a["kind"] == "player":
            need(task["item"] not in a["contract"]["never_sell"], "委托契约禁止出售这项物资", "contract")
        data.update(market.merchant_sell(tx, aid, task["item"], task["qty"], min_ratio=ratio))
        text = f"{a['name']}卖出{task['qty']}份{ITEMS[task['item']]['name']}，得{data['cash']}镇币"
    elif kind == "work":
        data.update(civic.work(tx, aid))
        text += f"，挣得{data['cash']}镇币"
    elif kind == "deliver":
        data.update(civic.deliver(tx, aid, task["item"]))
        text = f"{a['name']}完成「{data['label']}」委托，得{data['cash']}镇币"
    elif kind == "contribute":
        data.update(civic.contribute(tx, aid, task["project"], task["item"], task["qty"], budget_checked=auto))
        text = f"{a['name']}为{PROJECTS[task['project']]['name']}捐了{data['qty']}{'镇币' if task['item'] == 'cash' else '份' + ITEMS[task['item']]['name']}"
    elif kind == "reinforce":
        data.update(civic.reinforce(tx, aid))
        text += f"，捐出{data['costs']['wood']}份木材"
    elif kind == "upgrade_home":
        data.update(body.upgrade_home(tx, aid, budget_checked=auto))
        text = f"{a['name']}把家翻修到了{data['level']}级"
    elif kind == "rest":
        tx.stat(aid, "energy", -cost)
        body.begin_sleep(tx, aid)
        _finish(tx, aid, kind, xp=0)
        return
    elif kind == "talk":
        data.update(_talk(tx, aid, task.get("target")))
        text = data.pop("text")
    elif kind == "gift":
        data.update(_gift(tx, aid, task["target"], task.get("item", "bread")))
        text = data.pop("text")
    elif kind == "visit":
        data.update(_visit(tx, aid, task["target"]))
        text = data.pop("text")
    elif spec["category"] == "leisure":
        gain = balance.leisure.mood_gain + (4 if kind in ("watch_opera", "boating") else 0)
        data["mood"] = tx.stat(aid, "mood", gain)
        remember(tx, aid, f"{spec['name']}，心情舒畅", topic="leisure")
    elif kind == "go":
        text = f"{a['name']}到了{PLACES[task['place']]['name']}"
    elif kind == "home":
        text = f"{a['name']}回到家里歇着"
    else:  # pragma: no cover - catalogue and dispatch are kept in sync by tests
        raise RuleError("不支持的行动")

    if cost:
        data["energy"] = tx.stat(aid, "energy", -cost, hi=energy_cap(a))
    if a["cash"] != before_cash:
        data.setdefault("cash", a["cash"] - before_cash)
    _style(tx, aid, spec["category"], source)
    _style_kind(tx, aid, kind, source)
    tx.emit("action.done", aid, text, **data)
    if source == "twin" and kind in TWIN_LOGGED:
        from . import twin
        extra = {k: data[k] for k in ("item", "qty", "unit", "batches") if k in data}
        if kind in ("buy", "sell"):
            extra["paid"] = abs(data.get("cash", 0))
        twin.log(tx, aid, {"kind": kind, "text": text, "reversible": kind in ("buy", "sell"), **extra})
    _finish(tx, aid, kind, xp=spec["xp"])


def _finish(tx: Tx, aid: str, kind: str, xp: int) -> None:
    w = tx.state
    a = w["agents"][aid]
    if ACTIONS[kind]["category"] not in ("food", "move", "rest"):
        progress.record(tx, aid, kind, xp)
    if not a["sleeping"]:
        label = {"go": "四处看看", "home": "在家歇着"}.get(kind, f"{ACTIONS[kind]['name']}完毕")
        activity(tx, aid, label)
    tx.agent_set(aid, "task", None)
    tx.agent_set(aid, "dest", None)


def _style(tx: Tx, aid: str, category: str, source: str) -> None:
    """Manual play teaches the offline twin the player's habits."""
    a = tx.state["agents"][aid]
    if a["kind"] != "player" or source != "manual" or category not in a["style"]:
        return
    tx.inc(["agents", aid, "style", category], 1)


def _style_kind(tx: Tx, aid: str, kind: str, source: str) -> None:
    a = tx.state["agents"][aid]
    if a["kind"] == "player" and source == "manual" and ACTIONS[kind]["category"] == "production":
        tx.set(["agents", aid, "style", "kinds", kind], a["style"]["kinds"].get(kind, 0) + 1)


def _produce(tx: Tx, aid: str, kind: str) -> dict:
    from .weather import production

    w = tx.state
    a = w["agents"][aid]
    recipe = RECIPES[kind]
    inputs, outputs = dict(recipe["inputs"]), dict(recipe["outputs"])
    if kind in TOOL_BONUS and inv.qty(a["inventory"], "tool") > 0:
        inputs["tool"] = 1
        for item, n in TOOL_BONUS[kind].items():
            outputs[item] += n
    outputs, hints = production(w, kind, outputs)
    for item, n in inputs.items():
        need(inv.qty(a["inventory"], item) >= n, f"需要{goods_text(recipe['inputs'])}")
    room = inv.total(a["inventory"]) - sum(inputs.values()) + sum(outputs.values())
    need(room <= capacity(w, a), "背包装不下了，先卖掉或交付一些")
    for item, n in inputs.items():
        tx.take(aid, item, n)
    for item, n in outputs.items():
        tx.give(aid, item, n)
    return {"gains": outputs, "costs": inputs, "hints": hints}


def _consume(tx: Tx, aid: str, kind: str) -> dict:
    a = tx.state["agents"][aid]
    effect = CONSUMABLES[kind]
    for item, n in effect["inputs"].items():
        need(inv.qty(a["inventory"], item) >= n, f"需要{goods_text(effect['inputs'])}")
    stale = False
    for item, n in effect["inputs"].items():
        batches = tx.take(aid, item, n)
        stale |= item in PERISHABLES and any(b["fresh"] < 50 for b in batches)
    div = 2 if stale else 1
    return {
        "costs": dict(effect["inputs"]),
        "hunger": tx.stat(aid, "hunger", -effect["hunger"] // div),
        "energy_gain": tx.stat(aid, "energy", effect["energy"] // div, hi=energy_cap(a)),
        "mood": tx.stat(aid, "mood", effect["mood"]),
        "stale": stale,
    }


def _nearby(w: dict, a: dict, rng: float) -> list[dict]:
    return [o for o in w["agents"].values()
            if o["id"] != a["id"] and not o["sleeping"] and distance(a, o) <= rng]


def _talk(tx: Tx, aid: str, target: str | None) -> dict:
    from ..hooks import hooks

    w = tx.state
    a = w["agents"][aid]
    if target:
        other = w["agents"].get(target)
        need(other is not None and other["id"] != aid, "请选择另一位居民")
        need(distance(a, other) <= balance.social.talk_range, "对方已经走远了")
        need(not (other["kind"] == "player" and other["sleeping"]), "对方正在睡觉，别吵醒人家")
    else:
        around = sorted(_nearby(w, a, balance.social.talk_range * 2), key=lambda o: o["id"])
        need(around, "附近没有人可以聊天，晚些再来")
        other = around[w["tick"] % len(around)]
    oid = other["id"]
    body.disturb(tx, oid, aid)
    gain = balance.social.talk_gain + (balance.market_day.social_bonus if is_market_day(w) else 0)
    mine = change_relation(tx, aid, oid, gain)
    change_relation(tx, oid, aid, gain)
    tx.stat(aid, "mood", 3)
    tx.stat(oid, "mood", 3)
    line = hooks.small_talk(tx, aid, oid)
    bubble(tx, oid, line)
    remember(tx, aid, f"和{other['name']}聊了聊：“{line}”", topic="talk", about=[oid])
    remember(tx, oid, f"和{a['name']}聊了聊", topic="talk", about=[aid])
    progress.set_metric(tx, aid, "close_friends", sum(1 for v in a["relations"].values() if v >= 80))
    return {"partner": oid, "relation": relation(a, oid), "relation_change": mine, "line": line,
            "text": f"{a['name']}和{other['name']}聊了聊。{other['name']}说：“{line}”"}


def _gift(tx: Tx, aid: str, target: str, item: str) -> dict:
    w = tx.state
    a = w["agents"][aid]
    other = w["agents"].get(target)
    need(other is not None and other["id"] != aid, "请选择另一位居民")
    need(distance(a, other) <= balance.social.gift_range, "对方已经走远了")
    need(not (other["kind"] == "player" and other["sleeping"]), "对方正在睡觉，等醒了再送")
    need(inv.qty(a["inventory"], item) >= 1, f"没有可以送的{ITEMS[item]['name']}")
    need(inv.total(other["inventory"]) < capacity(w, other), "对方背包满了")
    for batch in tx.take(aid, item, 1):
        tx.give(target, item, batch["qty"], batch["fresh"])
    body.disturb(tx, target, aid)
    change_relation(tx, target, aid, balance.social.gift_relation_gain)
    change_relation(tx, aid, target, balance.social.gift_relation_gain // 2)
    change_reputation(tx, aid, balance.reputation.gift_gain, "gift")
    tx.stat(target, "mood", 6)
    if a["kind"] == "player":
        tx.inc(["agents", aid, "style", "generosity"], 1)
    name = ITEMS[item]["name"]
    remember(tx, aid, f"送给{other['name']}一份{name}", topic="gift", about=[target], importance=2)
    remember(tx, target, f"收到{a['name']}送的{name}", topic="gift", about=[aid], importance=3)
    bubble(tx, target, "谢谢你！")
    return {"partner": target, "costs": {item: 1}, "text": f"{a['name']}送给{other['name']}一份{name}"}


def _visit(tx: Tx, aid: str, target: str) -> dict:
    w = tx.state
    a = w["agents"][aid]
    host = w["agents"][target]
    hid = owned_home(w, host)
    door = BUILDINGS[hid]["door_tile"] if hid else None
    home = door is not None and (host["x"], host["z"]) == (door[0], door[1])
    if home and host["kind"] == "player" and host["sleeping"]:
        home = False  # never wake a sleeping player's resident
    if home:
        body.disturb(tx, target, aid)
        change_relation(tx, aid, target, 5)
        change_relation(tx, target, aid, 5)
        tx.stat(aid, "hunger", -10)
        tx.stat(aid, "mood", 8)
        remember(tx, target, f"{a['name']}来家里串门", topic="visit", about=[aid], importance=2)
        text = f"{a['name']}去{host['name']}家串门，喝了杯茶"
    else:
        tx.stat(aid, "mood", 2)
        text = f"{a['name']}去{host['name']}家串门，可惜主人不在"
    remember(tx, aid, text, topic="visit", about=[target])
    return {"partner": target, "host_home": home, "text": text}
