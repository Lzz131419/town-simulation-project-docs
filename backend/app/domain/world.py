"""World construction and read-only queries shared by every rule module."""

from __future__ import annotations

from . import clock, inventory as inv
from .balance import balance
from .content import (
    BUILDINGS, HOME_IDS, INITIAL_MARKET, ITEMS, KIN, NPCS, PERSONALITIES, PLACES, PLAYERS, PROJECTS,
)
from .grid import walkable

SCHEMA = 3
PLAYER_COLORS = ["#C0392B", "#2E86AB", "#E09F3E", "#6A4C93", "#3B8B5A", "#D35D8A"]
NPC_COLORS = ["#8A7E6B", "#7A6A4F", "#5E6E5A", "#8C6A5C", "#9B7E5E", "#6B7A80"]
NEWCOMER_COLORS = ["#7B8F6A", "#86705A", "#6F6A8A"]


def new_agent(aid: str, name: str, *, kind: str, personality: str, x: int, z: int,
              cash: int, color: str, job: str | None = None, bio: str = "",
              birth_tick: int | None = None) -> dict:
    return {
        "id": aid,
        "birth_tick": birth_tick if birth_tick is not None else 0,
        "spouse": None,
        "alive": True,
        "name": name,
        "kind": kind,  # player | npc
        "personality": personality,
        "bio": bio,
        "color": color,
        "job": job,
        "x": x,
        "z": z,
        "path": [],
        "dest": None,
        "task": None,
        "activity": "在河畔安顿下来",
        "bubble": None,
        "cash": cash,
        "energy": 85,
        "hunger": 20,
        "mood": 60,
        "inventory": inv.empty(),
        "home": None,
        "sleeping": None,
        "slept": [0, 0],  # ticks slept yesterday, today
        "fatigue": False,
        # Players start away: their twin lives for them until they first connect.
        "control": "auto",
        "away": kind == "player",
        "plan": [],
        "contract": default_contract(),
        "spent_today": 0,
        "next_think": 0,
        "relations": {},
        "memories": [],
        "family": None,
        "reputation": 0,
        "rep_today": 0,
        "progress": {"xp": 0, "metrics": {}, "badges": []},
        "deliveries": {"day": 0, "items": []},
        "style": {"production": 0, "trade": 0, "social": 0, "leisure": 0, "civic": 0, "generosity": 0,
                  "kinds": {}},
        "pending": [],  # twin requests waiting for approval
        "twin_log": [],  # twin decisions, shown in the return summary
        "intent": None,  # focus chosen by a model deliberation
        "thinks": {"day": 0, "n": 0},
    }


def default_contract() -> dict:
    return {
        "reserve": 20,
        "daily_budget": 30,
        "allow": ["production", "food", "trade", "civic", "social", "leisure", "rest"],
        "never_sell": [],
        "min_sell_ratio": 0.8,
        "ask_above": 40,
        "vote": "abstain",  # abstain | with_friends | yes | no
    }


def new_world(seed: int = 20261130) -> dict:
    plaza = PLACES["plaza"]
    agents: dict[str, dict] = {}
    for i, (uid, name) in enumerate(PLAYERS):
        x, z = _free_tile_near(plaza["x"] - 3 + i, plaza["z"] + 1)
        age = 100 + (i * 47) % 180  # deterministic adult ages in days
        agents[uid] = new_agent(uid, name, kind="player", personality="balanced", x=x, z=z,
                                cash=balance.economy.player_cash, color=PLAYER_COLORS[i],
                                birth_tick=-(age * balance.time.ticks_per_day))
        agents[uid]["inventory"]["bread"] = 3
    homes = {hid: {"owner": None, "level": 1} for hid in HOME_IDS}
    free_homes = list(HOME_IDS)
    family_home: dict[str, str] = {}
    for i, spec in enumerate(NPCS):
        group = spec.get("family")
        if group and group in family_home:
            hid = family_home[group]
        else:
            hid = free_homes.pop(len(free_homes) - 1 - i % 3)  # spread across districts
            homes[hid]["owner"] = spec["id"]
            if group:
                family_home[group] = hid
        door = BUILDINGS[hid]["door_tile"]
        age = 120 + (i * 61) % 220  # npc-6 (i=5) lands near elder age for long runs
        agent = new_agent(spec["id"], spec["name"], kind="npc", personality=spec["personality"],
                          x=door[0], z=door[1], cash=balance.economy.npc_cash, color=NPC_COLORS[i],
                          job=spec["job"], bio=spec["bio"],
                          birth_tick=-(age * balance.time.ticks_per_day))
        agent["home"] = hid
        agent["family"] = {"group": group, "kin": KIN[group]} if group else None
        agent["activity"] = "在家门口晒太阳"
        for item, n in (("grain", 3), ("bread", 3), ("wood", 2)):
            agent["inventory"][item] = n
        agents[spec["id"]] = agent
    for a in agents.values():
        for b in agents.values():
            if a is not b and a["family"] and b["family"] and a["family"]["group"] == b["family"]["group"]:
                a["relations"][b["id"]] = balance.social.family_baseline
    stock = {item: INITIAL_MARKET.get(item, 0) for item in ITEMS}
    world = {
        "schema": SCHEMA,
        "seed": seed,
        "serial": 0,
        "tick": 0,
        "weather": "sunny",
        "season": "spring",
        "treasury": balance.economy.treasury,
        "money_total": 0,
        "market": {"stock": stock, "mods": {}, "mods_until": 0, "today": {}, "yesterday": {}},
        "book": {"next_id": 1, "orders": []},
        "projects": {pid: {"progress": {k: 0 for k in p["needs"]}, "done": False, "contributors": {}}
                     for pid, p in PROJECTS.items()},
        "proposals": {"next_id": 1, "items": []},
        "params": {name: spec[2] for name, spec in balance.governance.params.items()},
        "director": {
            "tension": 20, "boredom": 30, "card": "peaceful", "card_text": "平静的一天",
            "bridge_closed_until": 0, "action_mods": {}, "mods_until": 0,
            "fire": None, "drought": False, "fog": False, "festival_day": 0,
            "newcomers": 0, "flood": None, "climate_year": "normal",
        },
        "market_day": {"next_day": balance.governance.params["market_day_interval"][2], "active": False},
        "homes": homes,
        "agents": agents,
        "town": {"trades": 0, "deliveries": 0, "festivals": 0, "dinners": {}},
    }
    world["money_total"] = money(world)
    return world


def _free_tile_near(x: int, z: int) -> tuple[int, int]:
    for r in range(0, 6):
        for dz in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if walkable(x + dx, z + dz):
                    return x + dx, z + dz
    raise ValueError("no free tile")


# --- queries -------------------------------------------------------------------

def money(w: dict) -> int:
    """Total cash in the closed economy; project donations go to the treasury."""
    escrow = sum(o["escrow_cash"] for o in w["book"]["orders"])
    return w["treasury"] + sum(a["cash"] for a in w["agents"].values()) + escrow


def project_done(w: dict, pid: str) -> bool:
    return w["projects"][pid]["done"]


def capacity(w: dict, a: dict) -> int:
    base = balance.economy.warehouse_capacity if project_done(w, "warehouse") else balance.economy.base_capacity
    home = owned_home(w, a)
    return base + (w["homes"][home]["level"] * balance.homes.capacity_per_level if home else 0)


def owned_home(w: dict, a: dict) -> str | None:
    hid = a.get("home")
    if not hid:
        return None
    owner = w["homes"][hid]["owner"]
    if owner == a["id"]:
        return hid
    other = w["agents"].get(owner)
    if other and same_family(a, other):
        return hid
    return None


def same_family(a: dict, b: dict) -> bool:
    return bool(a.get("family") and b.get("family") and a["family"]["group"] == b["family"]["group"])


def free_home_for(w: dict, a: dict) -> str | None:
    for b in w["agents"].values():
        if b is not a and same_family(a, b) and owned_home(w, b):
            return owned_home(w, b)
    free = [h for h, s in w["homes"].items() if s["owner"] is None]
    if not free:
        return None
    return min(free, key=lambda h: (
        (BUILDINGS[h]["door_tile"][0] - a["x"]) ** 2 + (BUILDINGS[h]["door_tile"][1] - a["z"]) ** 2, h))


BENCH = {"x": PLACES["plaza"]["x"] - 3, "z": PLACES["plaza"]["z"] + 2, "name": "广场长椅"}


def home_spot(w: dict, a: dict) -> dict:
    hid = owned_home(w, a) or free_home_for(w, a)
    if hid:
        door = BUILDINGS[hid]["door_tile"]
        return {"x": door[0], "z": door[1], "name": f"{a['name']}的家" if owned_home(w, a) else BUILDINGS[hid]["name"]}
    return BENCH


def bridges_closed(w: dict) -> bool:
    return w["tick"] < w["director"]["bridge_closed_until"]


def is_market_day(w: dict) -> bool:
    return w["market_day"]["active"]


def param(w: dict, name: str) -> int:
    return w["params"][name]


def personality(a: dict) -> dict:
    return PERSONALITIES[a["personality"]]


def bedtime(a: dict) -> tuple[int, int]:
    p = personality(a)
    return balance.sleep.wake_hour + p["wake"], balance.sleep.bed_hour + p["bed"]


def at_bedtime(w: dict, a: dict) -> bool:
    wake, bed = bedtime(a)
    h = clock.hour(w["tick"])
    return h < wake or h >= bed


def residents(w: dict) -> list[dict]:
    return [w["agents"][k] for k in sorted(w["agents"]) if w["agents"][k].get("alive", True)]


def relation(a: dict, other_id: str) -> int:
    return a["relations"].get(other_id, balance.social.default_relation)


def level(xp: int) -> int:
    return int((xp / balance.progression.level_divisor) ** 0.5) + 1


def place_open(w: dict, place_id: str) -> bool:
    place = PLACES[place_id]
    if place.get("project") and not project_done(w, place["project"]):
        return False
    fire = w["director"]["fire"]
    return not (fire and fire.get("place") == place_id)
