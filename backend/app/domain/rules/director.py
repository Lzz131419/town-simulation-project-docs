"""The storyteller: one daily card, weighted by the town's tension and boredom."""

from __future__ import annotations

from .. import clock
from ..balance import balance
from ..content import BUILDINGS, NEWCOMERS, PERSONALITIES, PLACES
from ..rand import Rand
from ..tx import Tx
from ..world import NEWCOMER_COLORS, free_home_for, new_agent, project_done, residents
from . import disaster, famine, society, weather as weather_mod
from .common import remember

D = balance.director
FIRE_PLACES = ("bakery", "workshop", "loom", "carpentry", "kitchen")
NOTABLE = ("caravan", "bees", "flood", "dispute", "festival", "newcomer", "fog", "fire", "drought",
           *disaster.TEMPLATES)


def weights(w: dict) -> dict[str, float]:
    d = w["director"]
    out = {k: float(v) for k, v in D.weights.items()}
    for kind in disaster.TEMPLATES:
        out[kind] = float(balance.disaster.weights.get(kind, 0))
    if d["tension"] > 60:
        for k, f in (("peaceful", 2), ("festival", 2), ("dispute", 0.3), ("fire", 0.3), ("flood", 0.5)):
            out[k] *= f
    if d["boredom"] > 60:
        for k in ("caravan", "newcomer", "fire", "drought"):
            out[k] *= 1.6
        out["peaceful"] *= 0.4
    if d["card"] == "fog":
        out["fog"] = 0
    if not project_done(w, "lantern_street"):
        out["festival"] = 0
    if d["newcomers"] >= balance.population.newcomer_max or len(w["agents"]) >= balance.population.max_residents:
        out["newcomer"] = 0
    if d["drought"] or w["season"] == "winter":
        out["drought"] = 0
    if w["market_day"]["active"]:
        out["caravan"] = 0
    # Disaster cards follow the season and the climate-year tendency.
    shift = balance.climate.disaster_weight_shift.get(weather_mod.climate_year(w), 0)
    for kind in disaster.TEMPLATES:
        out[kind] = max(0, out[kind] + shift)
    if w["season"] == "winter":
        out["snow"] *= 2
        out["locust"] = 0
    elif w["season"] == "summer":
        out["locust"] *= 1.5
    # Disabled config or an active chain silences all disaster cards; the
    # zeroing happens last so no shift or season factor can revive them.
    if not balance.disaster.enabled or disaster.active(w):
        for kind in disaster.TEMPLATES:
            out[kind] = 0
    return out


def midnight(tx: Tx, rand: Rand) -> None:
    w = tx.state
    d = w["director"]
    # Yesterday's temporary effects end.
    tx.set(["market", "mods"], {})
    tx.set(["director", "action_mods"], {})
    if d["fog"]:
        tx.set(["director", "fog"], False)
    if d["fire"] and d["fire"]["until"] <= w["tick"]:
        tx.emit("fire.repaired", None, f"{PLACES[d['fire']['place']]['name']}修好了，重新开张", place=d["fire"]["place"])
        tx.set(["director", "fire"], None)
    if not balance.famine.enabled and d["drought"] and w["weather"] in ("rain", "storm"):
        tx.set(["director", "drought"], False)
        tx.emit("drought.end", None, "一场雨解了旱情，田里又绿了")
    famine.midnight(tx, rand)
    disaster.midnight(tx, rand)
    mood = sum(a["mood"] for a in w["agents"].values()) / max(1, len(w["agents"]))
    tension = max(0, min(100, d["tension"] - D.tension_decay + round((50 - mood) / 5)))
    card = rand.weighted("card", weights(w))
    expires = w["tick"] + balance.time.ticks_per_day
    text, extra = _play(tx, rand, card, expires)
    if card in ("flood", "dispute", "fire", "drought", *disaster.TEMPLATES):
        tension = min(100, tension + 15)
    boredom = 10 if card in NOTABLE else min(100, d["boredom"] + D.boredom_gain)
    tx.set(["director", "tension"], tension)
    tx.set(["director", "boredom"], boredom)
    tx.set(["director", "card"], card)
    tx.set(["director", "card_text"], text)
    tx.emit("card", None, text, card=card, tension=tension, boredom=boredom, **extra)


def _play(tx: Tx, rand: Rand, card: str, expires: int) -> tuple[str, dict]:
    w = tx.state
    if card == "caravan":
        tx.set(["market", "mods"], {item: D.caravan_factor for item in D.caravan_items})
        tx.set(["market", "mods_until"], expires)
        for item in D.caravan_items:
            tx.stock(item, 5)
        return "商队沿河而来，今日工具与布料优惠供应", {}
    if card == "bees":
        tx.set(["director", "action_mods"], {"gather_honey": D.honey_factor})
        tx.set(["director", "mods_until"], expires)
        return "蜂群分家，今日采蜜收获翻倍", {}
    if card == "flood":
        if project_done(w, "bridge_repair"):
            return "河水上涨，好在石桥修缮过，通行无碍", {}
        tx.set(["director", "bridge_closed_until"], w["tick"] + D.bridge_closed_ticks)
        hours = D.bridge_closed_ticks // clock.ticks_per_hour()
        return f"河水上涨漫过桥面，石桥封闭约{hours}小时", {"bridge_closed_until": w["tick"] + D.bridge_closed_ticks}
    if card == "dispute":
        return society.dispute(tx, rand), {}
    if card == "festival":
        society.schedule_festival(tx)
        return "今晚有灯会！傍晚七点到广场看灯", {}
    if card == "newcomer":
        return arrive_newcomer(tx), {}
    if card == "fog":
        tx.set(["director", "fog"], True)
        tx.set(["weather"], "fog")
        return f"河上短时起雾，凌晨{D.fog_end_hour}点散去；雾里鱼儿更好钓", {}
    if card == "fire":
        open_places = [p for p in FIRE_PLACES if not (w["director"]["fire"] and w["director"]["fire"]["place"] == p)]
        place = rand.choice("fire", open_places)
        tx.set(["director", "fire"], {"place": place, "until": w["tick"] + 2 * balance.time.ticks_per_day})
        return f"{PLACES[place]['name']}夜里走了水，停业两天修缮", {"place": place}
    if card == "drought":
        tx.set(["director", "drought"], True)
        return "久不下雨，田地干裂，作物减产，盼一场雨", {}
    if card in disaster.TEMPLATES:
        return disaster.start(tx, card), {}
    return "平静的一天，雾河镇的生活缓缓向前", {}


def arrive_newcomer(tx: Tx) -> str:
    w = tx.state
    n = w["director"]["newcomers"]
    from . import population

    if n < len(NEWCOMERS):
        spec = NEWCOMERS[n]
    else:
        from ..rand import Rand

        rand = Rand(w["seed"], w["tick"])
        spec = {
            "name": rand.choice(f"newcomer.name:{n}", population.SURNAMES) +
                    rand.choice(f"newcomer.given:{n}", population.GIVEN),
            "personality": rand.choice(f"newcomer.pers:{n}", tuple(PERSONALITIES)),
            "job": rand.choice(f"newcomer.job:{n}", population.JOBS),
            "bio": "听说雾河镇日子安稳，便坐船来了。",
        }
    aid = f"npc-{len([a for a in w['agents'].values() if a['kind'] == 'npc']) + 1}"
    depot = BUILDINGS["depot"]["door_tile"]
    age = 90 + (n * 29) % 160
    agent = new_agent(aid, spec["name"], kind="npc", personality=spec["personality"], x=depot[0], z=depot[1],
                      cash=0, color=NEWCOMER_COLORS[n % len(NEWCOMER_COLORS)], job=spec["job"], bio=spec["bio"],
                      birth_tick=-(age * balance.time.ticks_per_day))
    agent["control"] = "auto"
    agent["away"] = False
    agent["activity"] = "刚到雾河镇，四处打量"
    tx.set(["agents", aid], agent)
    tx.inc(["director", "newcomers"], 1)
    hid = free_home_for(w, w["agents"][aid])
    if hid:
        tx.set(["homes", hid, "owner"], aid)
        tx.agent_set(aid, "home", hid)
    # Newcomers arrive with a small purse from the town's welcome fund.
    gift = min(40, w["treasury"])
    if gift:
        tx.transfer(None, aid, gift)
    for other in residents(w):
        if other["id"] != aid:
            remember(tx, other["id"], f"镇上来了新居民{spec['name']}", topic="news", about=[aid])
    return f"新居民{spec['name']}在渡口上岸：{spec['bio']}"
