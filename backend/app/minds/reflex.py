"""Reflex layer: score every feasible action and start the best one.

Runs whenever a resident under automatic control (system residents and the
offline twins of players) is idle.  Free: no model calls.  Scores combine
needs, the habit routine, personality, a model-chosen focus (if any) and, for
twins, the player's learned style and contract.
"""

from __future__ import annotations

from ..kernel import clock, inventory as inv
from ..kernel.balance import balance
from ..kernel.content import ACTIONS, FOOD_ACTIONS, CONSUMABLES, ITEMS, PROJECTS, RECIPES, REQUESTS, TOOL_BONUS
from ..kernel.errors import RuleError
from ..kernel.rand import Rand
from ..kernel.rules import actions, book, plans, population, twin
from ..kernel.rules.civic import commission_reward
from ..kernel.rules.common import energy_cost
from ..kernel.rules.market import buy_price, quote
from ..kernel.rules import society
from ..kernel.rules.society import festival_tonight
from ..kernel.rules.weather import production
from ..kernel.tx import Tx
from ..kernel.world import (
    at_bedtime, capacity, owned_home, place_open, project_done, relation, residents,
)
from ..kernel.grid import distance
from . import habits

FOCUS_WEIGHT = {
    "work": {"production": 1.0, "trade": 0.6, "civic": 0.8, "social": 0.3, "leisure": 0.2, "home": 0.1},
    "social": {"production": 0.4, "trade": 0.5, "civic": 0.5, "social": 1.0, "leisure": 0.6, "home": 0.2},
    "leisure": {"production": 0.3, "trade": 0.4, "civic": 0.3, "social": 0.7, "leisure": 1.0, "home": 0.4},
    "home": {"production": 0.15, "trade": 0.2, "civic": 0.2, "social": 0.4, "leisure": 0.5, "home": 1.0},
    "trade": {"production": 0.6, "trade": 1.0, "civic": 0.5, "social": 0.5, "leisure": 0.3, "home": 0.1},
}
LEISURE_TASTE = {
    "introvert": {"stroll": 6, "daydream": 6, "browse": 1, "play": 0, "watch_opera": 2, "boating": 4},
    "quiet": {"stroll": 2, "daydream": 10, "browse": 1, "play": 0, "watch_opera": 2, "boating": 3},
    "sociable": {"stroll": 1, "daydream": 1, "browse": 3, "play": 6, "watch_opera": 6, "boating": 3},
    "generous": {"stroll": 2, "daydream": 1, "browse": 2, "play": 5, "watch_opera": 4, "boating": 2},
    "merchant": {"stroll": 1, "daydream": 1, "browse": 10, "play": 1, "watch_opera": 2, "boating": 1},
    "diligent": {"stroll": 3, "daydream": 2, "browse": 2, "play": 1, "watch_opera": 2, "boating": 1},
    "balanced": {"stroll": 3, "daydream": 2, "browse": 2, "play": 2, "watch_opera": 3, "boating": 3},
}
STYLE_GROUPS = ("production", "trade", "social", "leisure", "civic")
SPENDING = ("buy", "contribute", "upgrade_home")


def think(tx: Tx, rand: Rand, aid: str) -> None:
    """Kernel idle hook."""
    w = tx.state
    a = w["agents"][aid]
    if population.is_child(w, a) and a["kind"] == "npc":
        # Children play rather than work; needs (eat/sleep) still tick normally.
        if a["activity"] != "在镇子里玩耍":
            tx.agent_set(aid, "activity", "在镇子里玩耍")
        tx.agent_set(aid, "next_think", w["tick"] + balance.minds.think_interval_ticks)
        return
    if a["control"] == "plan":
        plans.run_next(tx, aid)
        return
    if a["control"] != "auto":
        return
    source = "twin" if a["kind"] == "player" else "auto"
    _instant(tx, rand, aid, source)
    a = tx.state["agents"][aid]
    if a["task"] or a["path"] or a["sleeping"]:
        return
    ranked = sorted(candidates(tx.state, a, rand), key=lambda c: -c[0])
    for _score, action, cost in ranked[:6]:
        if source == "twin" and action["type"] in SPENDING and cost > a["contract"]["ask_above"]:
            twin.ask(tx, aid, action, cost, ACTIONS[action["type"]]["name"])
            continue
        try:
            with tx.attempt():
                actions.start(tx, aid, action, source)
        except RuleError:
            continue
        tx.agent_set(aid, "next_think", tx.state["tick"] + 1)
        return
    tx.agent_set(aid, "next_think", tx.state["tick"] + balance.minds.think_interval_ticks)


def candidates(w: dict, a: dict, rand: Rand) -> list[tuple[float, dict, int]]:
    out: list[tuple[float, dict, int]] = []
    is_twin = a["kind"] == "player"
    h = clock.hour(w["tick"])
    focus = habits.focus_now(w, a)
    fw = FOCUS_WEIGHT[focus]
    intent = a.get("intent")
    intent_kind = intent["focus"] if intent and intent["until"] > w["tick"] else None
    job = favourite_job(a)

    def add(score: float, action: dict, group: str, cost: int = 0) -> None:
        kind = action["type"]
        if is_twin and not plans.allowed(a, kind):
            return
        if is_twin and group in STYLE_GROUPS:
            score *= style_multiplier(a, group)
        if kind == intent_kind:
            score += 35
        score += rand.random(f"think:{a['id']}") * 6
        out.append((score, action, cost))

    food = best_food(a)
    if at_bedtime(w, a):
        if a["hunger"] >= 45 and food:
            add(99, {"type": food}, "home")
        if festival_tonight(w) and h < 21 and a["personality"] in ("sociable", "generous", "balanced"):
            add(97, {"type": "go", "place": "plaza"}, "social")
        add(96, {"type": "rest"}, "home")
        return out
    if a["energy"] < 18:
        if inv.qty(a["inventory"], "herb") >= 2:
            add(92, {"type": "brew"}, "home")
        add(90, {"type": "rest"}, "home")
    if a["hunger"] >= balance.needs.auto_eat_hunger:
        if food:
            add(95, {"type": food}, "home")
        else:
            if inv.qty(a["inventory"], "grain") >= 2 and _recipe_value(w, a, "bake") is not None:
                add(82, {"type": "bake"}, "production")
            price = buy_price(w, a, "bread")
            room = inv.total(a["inventory"]) + 2 <= capacity(w, a)
            if room and w["market"]["stock"]["bread"] >= 2 and _budget_ok(a, 2 * price):
                add(80, {"type": "buy", "item": "bread", "qty": 2}, "trade", 2 * price)
            if _recipe_value(w, a, "gather") is not None:
                add(70, {"type": "gather"}, "production")
    flood = w["director"]["flood"]
    if (flood and not flood["settled"] and w["tick"] < flood["deadline"] and flood["donated"] < flood["goal"]
            and inv.qty(a["inventory"], "wood") >= balance.flood.wood_per_contribution
            and a["energy"] >= energy_cost(w, a, "reinforce")):
        willing = a["personality"] in ("generous", "diligent", "sociable") or is_twin or _avg_relation(a) >= 55
        if willing:
            add(88, {"type": "reinforce"}, "civic")
    if festival_tonight(w) and 18 <= h < 20:
        add(85, {"type": "go", "place": "plaza"}, "social")
    if a["family"] and 17 <= h < 20 and owned_home(w, a) and not society.dined_today(w, a):
        add(90, {"type": "home"}, "home")

    for kind in RECIPES:
        value = _recipe_value(w, a, kind)
        if value is None:
            continue
        score = 38 + min(30, value * 8) + (16 if kind == job else 0)
        score += _public_work_bonus(w, a, kind)
        add(score * fw["production"] + 8, {"type": kind}, "production")

    used, cap = inv.total(a["inventory"]), capacity(w, a)
    sale = best_sale(w, a) if w["treasury"] >= 60 else None
    if sale:
        if used >= cap - 4:
            add(86, sale, "trade")
        elif a["personality"] == "merchant" and h >= 14:
            add(58 * fw["trade"] + 10, sale, "trade")
        elif a["cash"] < 40 or (a["kind"] == "player" and used >= cap // 2):
            add(40 * fw["trade"], sale, "trade")
    for item in sorted(REQUESTS):
        if _delivery_ready(w, a, item) and w["treasury"] >= commission_reward(w, item):
            add(62 * fw["civic"] + 14, {"type": "deliver", "item": item}, "civic")
    treat = _treat(w, a)
    if treat:
        add(58, treat[0], "trade", treat[1])
    tool = _tool_purchase(w, a)
    if tool:
        add(50 * fw["trade"] + 10, tool[0], "trade", tool[1])

    if w["weather"] not in ("rain", "storm"):
        sociable = 15 if a["personality"] in ("sociable", "generous") else (-10 if a["personality"] == "introvert" else 0)
        add((45 + sociable + (10 if a["mood"] < 45 else 0)) * fw["social"], {"type": "talk"}, "social")
        friend = _friend_to_visit(w, a)
        if friend:
            add(34 * fw["social"], {"type": "visit", "target": friend}, "social")
    leisure = _leisure_choice(w, a, rand)
    if leisure:
        add((38 + (12 if a["mood"] < 50 else 0)) * fw["leisure"], {"type": leisure}, "leisure")
    gift = _gift_target(w, a)
    if gift:
        add(52, {"type": "gift", "target": gift[0], "item": gift[1]}, "social")
    upgrade = _upgrade_ready(w, a)
    if upgrade:
        add(60, {"type": "upgrade_home"}, "home", upgrade)
    donation = _donation(w, a)
    if donation:
        urgent = 18 if donation["item"] != "cash" else 0
        add(44 * fw["civic"] + 6 + urgent, donation, "civic", donation["qty"] if donation["item"] == "cash" else 0)
    if w["treasury"] >= balance.economy.work_pay and a["energy"] >= energy_cost(w, a, "work") + 10:
        add(24 * fw["production"] + 4, {"type": "work"}, "civic")
    if 19 <= h and not a["sleeping"]:
        add(30 * fw["home"], {"type": "home"}, "home")
    return out


# --- helpers -------------------------------------------------------------------

def _budget_ok(a: dict, cost: int) -> bool:
    return a["spent_today"] + cost <= a["contract"]["daily_budget"] and a["cash"] - cost >= a["contract"]["reserve"]


def _treat(w: dict, a: dict) -> tuple[dict, int] | None:
    """Comfortable residents buy a prepared meal instead of plain bread."""
    if a["hunger"] < 40 or a["cash"] < 120 or inv.total(a["inventory"]) + 1 > capacity(w, a):
        return None
    for item in ("meal", "soup", "honey"):
        price = buy_price(w, a, item)
        if w["market"]["stock"][item] >= 1 and _budget_ok(a, price) and a["cash"] - price >= 80:
            return {"type": "buy", "item": item, "qty": 1}, price
    return None


def _tool_purchase(w: dict, a: dict) -> tuple[dict, int] | None:
    job = favourite_job(a)
    if job not in TOOL_BONUS or inv.qty(a["inventory"], "tool") or w["market"]["stock"]["tool"] < 1:
        return None
    price = buy_price(w, a, "tool")
    if not _budget_ok(a, price) or a["cash"] - price < 60:
        return None
    return {"type": "buy", "item": "tool", "qty": 1}, price


def favourite_job(a: dict) -> str | None:
    if a["kind"] == "npc":
        return a["job"]
    kinds = a["style"].get("kinds", {})
    return max(sorted(kinds), key=lambda k: kinds[k]) if kinds else "farm"


def style_multiplier(a: dict, group: str) -> float:
    style = a["style"]
    total = sum(style.get(k, 0) for k in STYLE_GROUPS)
    if total < 5:
        return 1.0
    return 0.7 + 2.0 * style.get(group, 0) / total


def best_food(a: dict) -> str | None:
    for kind in FOOD_ACTIONS:
        if all(inv.qty(a["inventory"], i) >= n for i, n in CONSUMABLES[kind]["inputs"].items()):
            return kind
    return None


def _recipe_value(w: dict, a: dict, kind: str) -> float | None:
    if w["season"] == "winter" and kind in balance.season.winter_blocked_actions:
        return None
    if not place_open(w, ACTIONS[kind]["place"]):
        return None
    cost = energy_cost(w, a, kind)
    if a["energy"] < cost + 5:
        return None
    recipe = RECIPES[kind]
    inputs, outputs = dict(recipe["inputs"]), dict(recipe["outputs"])
    if kind in TOOL_BONUS and inv.qty(a["inventory"], "tool"):
        inputs["tool"] = 1
        for item, n in TOOL_BONUS[kind].items():
            outputs[item] += n
    if any(inv.qty(a["inventory"], i) < n for i, n in inputs.items()):
        return None
    outputs, _ = production(w, kind, outputs)
    if inv.total(a["inventory"]) - sum(inputs.values()) + sum(outputs.values()) > capacity(w, a):
        return None
    value = sum(quote(w, i, "sell") * n for i, n in outputs.items()) - sum(
        quote(w, i, "sell") * n for i, n in inputs.items() if i != "tool")
    return value / max(1, cost)


def best_sale(w: dict, a: dict) -> dict | None:
    keep_food = 2
    best, best_value = None, 0
    for item in sorted(a["inventory"]):
        have = inv.qty(a["inventory"], item)
        if ITEMS[item].get("food"):
            have -= keep_food
        if a["kind"] == "npc" and a["job"] and item in RECIPES.get(a["job"], {}).get("inputs", {}):
            have -= 4  # keep raw materials for their own craft
        if a["kind"] == "npc" and _can_contribute(a):
            have -= _project_reserve(w, item)
        if have <= 0 or item == "tool":
            continue
        if a["kind"] == "player":
            c = a["contract"]
            if item in c["never_sell"] or quote(w, item, "sell") < int(ITEMS[item]["sell"] * c["min_sell_ratio"]):
                continue
        qty = min(5, have)
        value = inv.sale_value(a["inventory"], item, qty, quote(w, item, "sell"))
        if value > w["treasury"]:
            continue
        if value > best_value:
            best, best_value = {"type": "sell", "item": item, "qty": qty}, value
    return best


def _delivery_ready(w: dict, a: dict, item: str) -> bool:
    req = REQUESTS[item]
    today = clock.day(w["tick"])
    done = a["deliveries"]["items"] if a["deliveries"]["day"] == today else []
    if item in done or len(done) >= 3:
        return False
    keep = 2 if ITEMS[item].get("food") else 0
    return all(inv.qty(a["inventory"], k) >= n + keep for k, n in req["inputs"].items())


def _avg_relation(a: dict) -> float:
    rel = a["relations"]
    return sum(rel.values()) / len(rel) if rel else balance.social.default_relation


def _friend_to_visit(w: dict, a: dict) -> str | None:
    friends = [o for o in residents(w) if o["id"] != a["id"] and relation(a, o["id"]) >= 60 and owned_home(w, o)
               and not o["sleeping"]]
    if not friends:
        return None
    return max(friends, key=lambda o: (relation(a, o["id"]), o["id"]))["id"]


def _leisure_choice(w: dict, a: dict, rand: Rand) -> str | None:
    taste = dict(LEISURE_TASTE.get(a["personality"], LEISURE_TASTE["balanced"]))
    for kind in list(taste):
        spec = ACTIONS[kind]
        if spec.get("requires") and not project_done(w, spec["requires"]):
            taste[kind] = 0
        elif spec["place"] and not place_open(w, spec["place"]):
            taste[kind] = 0
        elif a["energy"] < energy_cost(w, a, kind) + 5:
            taste[kind] = 0
    if not any(taste.values()):
        return None
    return rand.weighted(f"leisure:{a['id']}", taste)


def _gift_target(w: dict, a: dict) -> tuple[str, str] | None:
    if a["personality"] != "generous" and not (a["kind"] == "player" and a["style"].get("generosity", 0) >= 3):
        return None
    if w["tick"] - max([m["tick"] for m in a["memories"] if m["topic"] == "gift"] or [-999]) < balance.time.ticks_per_day:
        return None
    item = next((i for i in ("bread", "fruit", "honey") if inv.qty(a["inventory"], i) >= 2), None)
    if not item:
        return None
    needy = [o for o in residents(w) if o["id"] != a["id"] and not o["sleeping"] and distance(a, o) <= 12
             and (o["cash"] < 25 or o["hunger"] >= 60) and inv.total(o["inventory"]) < capacity(w, o)]
    if not needy:
        return None
    return min(needy, key=lambda o: (o["cash"], o["id"]))["id"], item


def _upgrade_ready(w: dict, a: dict) -> int:
    hid = owned_home(w, a)
    if not hid or a["personality"] not in ("diligent", "generous", "balanced"):
        return 0
    lvl = w["homes"][hid]["level"]
    if lvl >= 3:
        return 0
    wood, cash = balance.homes.upgrade_wood[lvl - 1], balance.homes.upgrade_cash[lvl - 1]
    if inv.qty(a["inventory"], "wood") >= wood and a["cash"] - cash >= max(a["contract"]["reserve"], 40):
        return cash
    return 0


def _donation(w: dict, a: dict) -> dict | None:
    if not _can_contribute(a):
        return None
    # Projects closest to completion first.
    order = sorted(PROJECTS, key=lambda pid: (-_completion(w, pid), pid))
    for pid in order:
        state = w["projects"][pid]
        if state["done"]:
            continue
        needs = PROJECTS[pid]["needs"]
        for item in ("wood", "cloth"):
            left = needs.get(item, 0) - state["progress"].get(item, 0)
            if left > 0 and inv.qty(a["inventory"], item) >= 3:
                return {"type": "contribute", "project": pid, "item": item, "qty": min(3, left)}
        cash_left = needs.get("cash", 0) - state["progress"].get("cash", 0)
        spare = a["cash"] - max(a["contract"]["reserve"], 60)
        if cash_left > 0 and spare >= 10 and a["spent_today"] + 10 <= a["contract"]["daily_budget"]:
            return {"type": "contribute", "project": pid, "item": "cash", "qty": min(10, cash_left, spare)}
    return None


def _post_wanted_bid(tx: Tx, aid: str, item: str) -> bool:
    """When the shop has run dry, a system resident asks the neighbours instead."""
    w = tx.state
    a = w["agents"][aid]
    if w["market"]["stock"][item] >= 3 or any(o["item"] == item and o["side"] == "bid" for o in book.open_orders(w, aid)):
        return False
    price = quote(w, item, "buy")
    if not _budget_ok(a, price * 2):
        return False
    try:
        with tx.attempt():
            book.post(tx, aid, "bid", item, price, 2, source="auto")
        return True
    except RuleError:
        return False


def _completion(w: dict, pid: str) -> float:
    needs = PROJECTS[pid]["needs"]
    progress = w["projects"][pid]["progress"]
    return sum(min(progress.get(k, 0), n) for k, n in needs.items()) / sum(needs.values())


def _instant(tx: Tx, rand: Rand, aid: str, source: str) -> None:
    """Things done without walking: buying food from a neighbour's ask."""
    w = tx.state
    a = w["agents"][aid]
    if source == "twin" and not plans.allowed(a, "buy"):
        return
    wants = []
    food_units = sum(inv.qty(a["inventory"], i) for i in ("bread", "fruit", "meal", "soup"))
    if a["hunger"] >= 35 and food_units < 2:
        wants += ["bread", "fruit", "meal", "soup"]
    bid_ok = a["hunger"] >= 50
    if favourite_job(a) in TOOL_BONUS and not inv.qty(a["inventory"], "tool") and a["cash"] > 60:
        wants.append("tool")
    for item in wants:
        ask = book.best(w, item, "ask", exclude=aid)
        if not ask or ask["price"] > quote(w, item, "buy"):
            if source == "auto" and bid_ok and item in ("bread", "fruit") and _post_wanted_bid(tx, aid, item):
                return
            continue
        if a["cash"] - ask["price"] < a["contract"]["reserve"]:
            continue
        if source == "twin" and ask["price"] > a["contract"]["ask_above"]:
            continue
        try:
            with tx.attempt():
                order = book.post(tx, aid, "bid", item, ask["price"], 1, source=source)
                if source == "twin":
                    twin.log(tx, aid, {"kind": "order", "side": "bid", "item": item, "order": order["id"],
                                       "reversible": order.get("remaining", 0) > 0,
                                       "text": f"向邻居求购1份{ITEMS[item]['name']}"})
            return
        except RuleError:
            continue



def _can_contribute(a: dict) -> bool:
    return (a["kind"] == "player" or a["personality"] in ("generous", "diligent", "sociable")
            or a["job"] in ("chop", "craft", "weave"))


def _project_reserve(w: dict, item: str) -> int:
    """Keep enough project goods out of the merchant's sale flow to make a donation."""
    remaining = 0
    for pid, spec in PROJECTS.items():
        project = w["projects"][pid]
        if project["done"]:
            continue
        remaining += max(0, spec["needs"].get(item, 0) - project["progress"].get(item, 0))
    return min(remaining, 6)


def _public_work_bonus(w: dict, a: dict, kind: str) -> float:
    """Favor making goods the residents can pledge toward unfinished town projects."""
    if a["kind"] != "npc" or not _can_contribute(a):
        return 0
    outputs = RECIPES[kind]["outputs"]
    bonus = 0.0
    for item, quantity in outputs.items():
        reserve = _project_reserve(w, item)
        pledged = sum(inv.qty(other["inventory"], item) for other in w["agents"].values()
                      if other["kind"] == "npc" and _can_contribute(other))
        shortage = max(0, reserve - pledged)
        if shortage:
            bonus += min(quantity, shortage) * 10
    return min(36, bonus)
