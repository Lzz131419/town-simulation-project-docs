"""Homes, sleep and bodily needs (hunger, mood, fatigue)."""

from __future__ import annotations

from ..balance import balance
from ..content import BUILDINGS
from ..errors import need
from ..tx import Tx
from ..world import home_spot, owned_home, free_home_for, same_family, at_bedtime
from . import famine
from .common import activity, change_relation, energy_cap, remember

S = balance.sleep


def claim_home(tx: Tx, aid: str) -> str | None:
    w = tx.state
    a = w["agents"][aid]
    if owned_home(w, a):
        return owned_home(w, a)
    hid = free_home_for(w, a)
    if not hid:
        return None
    if w["homes"][hid]["owner"] is None:
        tx.set(["homes", hid, "owner"], aid)
    for b in w["agents"].values():
        if b["id"] == aid or (same_family(a, b) and not owned_home(w, b)):
            tx.agent_set(b["id"], "home", hid)
    text = f"{a['name']}在{BUILDINGS[hid]['name']}安了家"
    remember(tx, aid, text, topic="home", importance=3)
    tx.emit("home.claimed", aid, text, home=hid)
    return hid


def upgrade_home(tx: Tx, aid: str, *, budget_checked: bool) -> dict:
    from .. import inventory as inv

    w = tx.state
    a = w["agents"][aid]
    hid = owned_home(w, a)
    need(hid, "请先回家睡一次，认领住宅")
    lvl = w["homes"][hid]["level"]
    need(lvl < 3, "住宅已经是最高等级")
    wood, cash = balance.homes.upgrade_wood[lvl - 1], balance.homes.upgrade_cash[lvl - 1]
    need(inv.qty(a["inventory"], "wood") >= wood, f"翻修需要{wood}份木材")
    need(a["cash"] >= cash, f"翻修需要{cash}镇币")
    if budget_checked:
        need(a["cash"] - cash >= a["contract"]["reserve"], "翻修会低于保留余额", "contract")
    tx.take(aid, "wood", wood)
    tx.transfer(aid, None, cash)
    tx.agent_inc(aid, "spent_today", cash)
    tx.inc(["homes", hid, "level"], 1)
    remember(tx, aid, f"把家翻修到了{lvl + 1}级", topic="home", importance=3)
    return {"home": hid, "level": lvl + 1, "cash": -cash, "costs": {"wood": wood}}


def sleep_multiplier(w: dict, a: dict) -> float:
    hid = owned_home(w, a)
    return balance.homes.sleep_multipliers[w["homes"][hid]["level"] - 1] if hid else balance.homes.bench_sleep_multiplier


def begin_sleep(tx: Tx, aid: str) -> None:
    w = tx.state
    a = w["agents"][aid]
    spot = home_spot(w, a)
    need((a["x"], a["z"]) == (spot["x"], spot["z"]), "请先回到家中再睡觉")
    hid = claim_home(tx, aid)
    tx.agent_set(aid, "sleeping", {"since": w["tick"], "phase": "light"})
    tx.agent_set(aid, "path", [])
    tx.agent_set(aid, "task", None)
    activity(tx, aid, "在家中安睡" if hid else "在广场长椅上打盹")
    tx.emit("sleep", aid, f"{a['name']}{'回家' if hid else '在长椅上'}睡下了", home=hid)


def wake(tx: Tx, aid: str, reason: str) -> None:
    a = tx.state["agents"][aid]
    tx.agent_set(aid, "sleeping", None)
    tx.agent_set(aid, "next_think", tx.state["tick"] + 1)
    activity(tx, aid, "醒来，准备新的一天")
    tx.emit("wake", aid, f"{a['name']}醒了", reason=reason)


def advance_sleep(tx: Tx, aid: str) -> None:
    w = tx.state
    a = w["agents"][aid]
    s = a["sleeping"]
    slept = w["tick"] - s["since"]
    tx.set(["agents", aid, "slept", 1], a["slept"][1] + 1)
    if s["phase"] == "light" and slept >= S.light_ticks:
        tx.set(["agents", aid, "sleeping", "phase"], "deep")
    gain = S.deep_gain if a["sleeping"]["phase"] == "deep" else S.light_gain
    gain = max(1, int(gain * sleep_multiplier(w, a)))
    hungry = a["hunger"] >= balance.needs.starving_hunger
    if hungry:
        gain = max(1, gain // 2)
    tx.stat(aid, "energy", gain, hi=energy_cap(a))
    rested = a["energy"] >= min(S.wake_energy, energy_cap(a))
    if slept >= S.max_ticks or (rested and not at_bedtime(w, a)):
        wake(tx, aid, "rested")


def disturb(tx: Tx, sleeper: str, visitor: str) -> bool:
    """A visitor wakes a sleeping resident; relationship dips slightly."""
    a = tx.state["agents"][sleeper]
    if not a["sleeping"]:
        return False
    change_relation(tx, sleeper, visitor, -1)
    wake(tx, sleeper, "disturbed")
    return True


def tick_needs(tx: Tx, aid: str) -> None:
    w = tx.state
    a = w["agents"][aid]
    n = balance.needs
    if w["tick"] % n.hunger_interval_ticks == 0:
        gain = n.summer_hunger_gain if w["season"] == "summer" else n.hunger_gain
        gain += famine.hunger_extra(w)
        tx.stat(aid, "hunger", gain)
    if w["tick"] % n.mood_interval_ticks == 3:
        drift = 0
        if a["hunger"] >= 70:
            drift -= 2
        if a["energy"] < 20:
            drift -= 1
        if a["fatigue"]:
            drift -= 1
        if not drift and a["mood"] < 50:
            drift = 1
        elif not drift and a["mood"] > 70:
            drift = -1
        if w["weather"] in ("rain", "storm") and a["mood"] > 40:
            drift -= 1
        tx.stat(aid, "mood", drift)
    if a["bubble"] and a["bubble"]["until"] <= w["tick"]:
        tx.agent_set(aid, "bubble", None)


def midnight(tx: Tx, aid: str) -> None:
    """Daily rollover for one resident: fatigue check, sleep log, budgets."""
    w = tx.state
    a = w["agents"][aid]
    tx.set(["agents", aid, "slept"], [a["slept"][1], 0])
    fatigued = a["slept"][0] < S.minimum_daily_ticks and w["tick"] > balance.time.ticks_per_day
    if fatigued != a["fatigue"]:
        tx.agent_set(aid, "fatigue", fatigued)
        if fatigued:
            tx.stat(aid, "energy", 0, hi=S.fatigue_energy_cap)
            tx.emit("fatigue", aid, f"{a['name']}昨晚没睡够，有些疲惫")
    tx.agent_set(aid, "spent_today", 0)
    tx.agent_set(aid, "rep_today", 0)
    hid = owned_home(w, a)
    if hid and w["homes"][hid]["level"] == 3:
        tx.stat(aid, "hunger", -balance.homes.dawn_hunger_relief)
