"""Life cycle: marriage, birth, ageing, death and migration.

Evaluated once per midnight (hooked in by minds).  All randomness uses
per-tick named keys, all changes go through Tx, so the whole population
history replays exactly.  ``balance.population.enabled = False`` restores
the fixed-population behaviour.
"""

from __future__ import annotations

from .. import inventory as inv
from ..balance import balance
from ..content import PERSONALITIES
from ..rand import Rand
from ..tx import Tx
from ..world import new_agent, residents, same_family
from . import disaster as disaster_mod
from . import famine as famine_mod
from .common import remember

NPC_COLORS = ["#7B8F6A", "#86705A", "#6F6A8A"]

SURNAMES = ("沈", "顾", "宋", "唐", "韩", "叶", "孟", "柳", "罗", "姜")
GIVEN = ("阿禾", "小满", "阿舟", "春生", "秋实", "青禾", "念安", "望舒", "知远", "亦舟",
         "晚晴", "归帆")
JOBS = ("farm", "fish", "chop", "gather", "harvest_flax", "gather_honey")
KINSHIP = ("有情人",)


def is_child(w: dict, a: dict) -> bool:
    return age_days(w, a) < balance.population.child_age_days


def is_adult(w: dict, a: dict) -> bool:
    return age_days(w, a) >= balance.population.adult_age_days


def age_days(w: dict, a: dict) -> int:
    return (w["tick"] - a.get("birth_tick", w["tick"])) // balance.time.ticks_per_day


def midnight(tx: Tx, rand: Rand) -> None:
    """Marriages, births, natural deaths, famine/plague deaths, departures."""
    if not balance.population.enabled:
        return
    _marriages(tx, rand)
    _births(tx, rand)
    _deaths(tx, rand)
    _departures(tx, rand)


def _marriages(tx: Tx, rand: Rand) -> None:
    w = tx.state
    if len(residents(w)) >= balance.population.max_residents:
        return
    adults = [a for a in residents(w) if a["kind"] == "npc" and is_adult(w, a) and not a.get("spouse")]
    pairs = [(x, y) for i, x in enumerate(adults) for y in adults[i + 1:]]
    for x, y in pairs:
        if same_family(x, y):
            continue
        if x["relations"].get(y["id"], 0) < balance.population.marriage_relation or \
                y["relations"].get(x["id"], 0) < balance.population.marriage_relation:
            continue
        if not rand.chance(f"marriage:{x['id']}:{y['id']}", balance.population.marriage_chance):
            continue
        tx.agent_set(x["id"], "spouse", y["id"])
        tx.agent_set(y["id"], "spouse", x["id"])
        tx.emit("wedding", None, f"{x['name']}与{y['name']}在乡邻的见证下成了亲")
        remember(tx, x["id"], f"和{y['name']}成了亲", topic="family", importance=5)
        remember(tx, y["id"], f"和{x['name']}成了亲", topic="family", importance=5)


def _births(tx: Tx, rand: Rand) -> None:
    w = tx.state
    if len(residents(w)) >= balance.population.max_residents:
        return
    couples = {frozenset((a["id"], a.get("spouse"))) for a in residents(w)
               if a.get("spouse") and a["id"] < a.get("spouse")
               and a.get("spouse") in w["agents"]}
    for pair in sorted(couples, key=lambda s: sorted(s)[0]):
        xid, yid = sorted(pair)
        x, y = w["agents"].get(xid), w["agents"].get(yid)
        if not x or not y:
            continue
        if not rand.chance(f"birth:{xid}:{yid}", balance.population.birth_chance):
            continue
        aid = f"npc-{len([a for a in w['agents'].values() if a['kind'] == 'npc']) + 1}"
        name = rand.choice(f"birth.name:{xid}:{yid}", SURNAMES) + \
            rand.choice(f"birth.given:{xid}:{yid}", GIVEN)
        from ..content import BUILDINGS

        home_x = x.get("home")
        door = BUILDINGS[home_x]["door_tile"] if home_x else None
        baby = new_agent(aid, name, kind="npc", personality=rand.choice(f"birth.pers:{xid}", tuple(PERSONALITIES)),
                         x=door[0] if door else x["x"], z=door[1] if door else x["z"],
                         cash=0, color=rand.choice(f"birth.color:{xid}", tuple(NPC_COLORS)),
                         job=None, bio=f"{x['name']}和{y['name']}的孩子")
        baby["birth_tick"] = w["tick"]
        baby["family"] = x.get("family")
        tx.set(["agents", aid], baby)
        if home_x:
            tx.agent_set(aid, "home", home_x)
        tx.emit("birth", None, f"{name}出生了，{x['name']}和{y['name']}家里添了丁", baby=aid)
        remember(tx, xid, f"家里添了孩子{name}", topic="family", importance=5)
        remember(tx, yid, f"家里添了孩子{name}", topic="family", importance=5)


def _deaths(tx: Tx, rand: Rand) -> None:
    w = tx.state
    f = famine_mod.famine(w)
    d = disaster_mod.disaster(w)
    for a in list(residents(w)):
        if a["kind"] != "npc":
            continue
        cause = None
        age = age_days(w, a)
        if age >= balance.population.elder_age_days and rand.chance(f"death.age:{a['id']}", balance.population.elder_death_chance):
            cause = "寿终正寝"
        elif f and f["phase"] == "crisis" and a["hunger"] >= 90 and \
                rand.chance(f"death.famine:{a['id']}", balance.population.famine_death_chance):
            cause = "在饥荒中饿死"
        elif d and d["kind"] == "plague" and d["phase"] == "peak" and a["mood"] <= 25 and \
                rand.chance(f"death.plague:{a['id']}", balance.population.plague_death_chance):
            cause = "被时疫夺去生命"
        if cause:
            remove(tx, a["id"], cause)


def _departures(tx: Tx, rand: Rand) -> None:
    """Famine refugees actually leave while the crisis lasts."""
    w = tx.state
    f = famine_mod.famine(w)
    if not f or f["phase"] != "crisis" or not f.get("refugees"):
        return
    for aid in list(f["refugees"]):
        if aid not in w["agents"]:
            continue
        if rand.chance(f"depart:{aid}", balance.population.refugee_leave_chance):
            remove(tx, aid, "离开了雾河镇，另寻生路", depart=True)


def remove(tx: Tx, aid: str, cause: str, *, depart: bool = False) -> None:
    """Remove a resident: estate goes to family, then the treasury; the home
    is freed; goods pass to the merchant's stock."""
    w = tx.state
    a = w["agents"][aid]
    days = max(0, (w["tick"] - a.get("birth_tick", w["tick"])) // balance.time.ticks_per_day)
    cash = a["cash"]
    heir = _heir(w, a)
    if cash:
        if heir:
            tx.transfer(aid, heir, cash)
        else:
            tx.transfer(aid, None, cash)
    for item in sorted(a["inventory"]):
        qty = inv.qty(a["inventory"], item)
        if qty > 0:
            tx.stock(item, qty)
    if a.get("home"):
        hid = a["home"]
        if w["homes"].get(hid, {}).get("owner") == aid:
            tx.set(["homes", hid, "owner"], None)
    if a.get("spouse") and w["agents"].get(a["spouse"]):
        tx.agent_set(a["spouse"], "spouse", None)
    tx.agent_set(aid, "alive", False)
    tx.agent_set(aid, "task", None)
    tx.agent_set(aid, "path", [])
    tx.agent_set(aid, "dest", None)
    kind = "departure" if depart else "death"
    note = f"享年约{days}天" if not depart else f"时年约{days}天"
    tx.emit(kind, aid, f"{a['name']}{cause}（{note}）", cause=cause, days=days)
    for other in residents(w):
        remember(tx, other["id"], f"{a['name']}{cause}", topic="death" if not depart else "news", importance=5)


def _heir(w: dict, a: dict) -> str | None:
    spouse = a.get("spouse")
    if spouse and spouse in w["agents"]:
        return spouse
    fam = a.get("family")
    if fam:
        for other in residents(w):
            if other.get("family") and other["family"]["group"] == fam["group"] and other["id"] != a["id"]:
                return other["id"]
    return None


__all__ = ["is_child", "is_adult", "age_days", "midnight", "remove"]
