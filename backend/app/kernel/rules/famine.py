"""Famine: a multi-day event chain that turns a persistent drought into a crisis.

The chain lives in ``world["director"]["famine"]`` (None when inactive) and is
evaluated once per midnight.  Every number comes from ``balance.famine``
(merged with the per-severity overrides); every change goes through ``Tx`` so
the whole chain replays exactly like any other rule.

Phases: ``dry`` (drought day 1+, crops suffer) -> ``shortage`` (stocks thin,
food prices climb) -> ``crisis`` (hunger, clashes, refugees, plague risk) ->
``recovery`` (rain, relief or restocked markets) -> chain ends.

``balance.famine.enabled = False`` restores the plain single-day drought
behaviour of the original rules.
"""

from __future__ import annotations

from .. import clock
from ..balance import balance
from ..rand import Rand
from ..tx import Tx
from ..world import residents
from .common import bubble, change_relation, remember


def famine(w: dict) -> dict | None:
    return w["director"].get("famine")


def active(w: dict) -> bool:
    return famine(w) is not None


def phase(w: dict) -> str | None:
    f = famine(w)
    return f["phase"] if f else None


def effective(w: dict) -> dict:
    """Base famine config merged with the active severity level's overrides."""
    cfg = balance.famine
    sev = (famine(w) or {}).get("severity", cfg.severity)
    return {**cfg.model_dump(), **cfg.severity_levels.get(sev, {})}


def yield_multiplier(w: dict) -> float:
    """Crop yield factor while a drought/famine is active (farm actions)."""
    f = famine(w)
    if not balance.famine.enabled or not f:
        return balance.director.drought_multiplier
    return effective(w)["yield_multipliers"].get(f["phase"], balance.director.drought_multiplier)


def yield_hint(w: dict) -> str:
    f = famine(w)
    if not f:
        return "干旱减产"
    return {"dry": "久旱减产", "shortage": "饥荒减产", "crisis": "饥荒重创收成",
            "recovery": "旱后恢复中"}.get(f["phase"], "干旱减产")


def hunger_extra(w: dict) -> int:
    """Extra hunger per interval while the town is starving."""
    f = famine(w)
    if not balance.famine.enabled or not f or f["phase"] not in ("shortage", "crisis"):
        return 0
    return effective(w)["hunger_extra"]


def midnight(tx: Tx, rand: Rand) -> None:
    """Advance the chain once per midnight; also ends the plain drought flag.

    When the chain is disabled mid-run, an active chain ends cleanly instead
    of freezing with its effects permanently on.
    """
    if not balance.famine.enabled:
        if famine(tx.state):
            _end(tx, "荒年规则停用，饥荒事件结束")
        return
    w = tx.state
    d = w["director"]
    f = famine(w)

    # Rain ends the dry spell.  A bare drought simply ends (original behaviour);
    # a famine already past the dry phase moves into recovery instead.
    if d["drought"] and w["weather"] in ("rain", "storm"):
        tx.set(["director", "drought"], False)
        tx.emit("drought.end", None, "一场雨解了旱情，田里又绿了")
        if f and f["phase"] in ("shortage", "crisis"):
            _to_recovery(tx, "雨来了，饥荒进入恢复期")
        elif f:
            _end(tx, "一场雨解了旱情，饥荒结束")
        return

    # A chain in recovery finishes on its own clock, whether or not the
    # drought has broken (relief can start recovery while the dry spell lasts).
    if f and f["phase"] == "recovery":
        if d["drought"]:
            _end(tx, "旱情未解，上一场饥荒的恢复无以为继")
        else:
            _maybe_end(tx)
        return

    if not d["drought"]:
        return

    # Drought is still on: start or extend the chain.
    if f is None:
        if w["tick"] < d.get("famine_cooldown_until", 0):
            return  # a famine just ended in this drought; give the town a breather
        tx.set(["director", "famine"], {
            "phase": "dry", "severity": balance.famine.severity, "since": w["tick"],
            "dry_days": 1, "plague_risk": 0, "refugee_day": None, "relief_day": None,
            "recovery_since": None, "refugees": [],
        })
        tx.emit("famine.begin", None, "久旱少雨，田里的庄稼开始发黄")
        f = tx.state["director"]["famine"]
    else:
        tx.inc(["director", "famine", "dry_days"], 1)
        f = tx.state["director"]["famine"]

    cfg = effective(w)
    tx.inc(["director", "tension"], cfg["tension_per_day"])

    # Phase progression: days of drought, or thinning stocks, can tip the town.
    if f["phase"] == "dry" and (f["dry_days"] >= cfg["shortage_days"]
                                or _stocks_below(w, cfg["shortage_stock"])):
        tx.set(["director", "famine", "phase"], "shortage")
        tx.emit("famine.shortage", None, "存粮见底，粮价开始上涨，雾河镇陷入饥荒")
    elif f["phase"] == "shortage" and (f["dry_days"] >= cfg["crisis_days"] or _stocks_below(w, cfg["crisis_stock"])):
        tx.set(["director", "famine", "phase"], "crisis")
        tx.emit("famine.crisis", None, "粮仓空了，饥荒爆发，街上开始有人为口粮争吵")

    if f["phase"] == "crisis":
        _crisis(tx, rand, cfg)


def _stocks_below(w: dict, limit: int) -> bool:
    stock = w["market"]["stock"]
    return stock.get("grain", 0) + stock.get("bread", 0) <= limit


def _crisis(tx: Tx, rand: Rand, cfg: dict) -> None:
    w = tx.state
    f = w["director"]["famine"]

    before = f["plague_risk"]
    plague = min(100, before + cfg["plague_gain_per_day"])
    tx.set(["director", "famine", "plague_risk"], plague)
    if before < cfg["plague_threshold"] <= plague:  # announce once, on crossing
        tx.emit("famine.plague", None, "饥饿的人群里开始流传疫病的传闻，人心惶惶")

    # Hunger-driven clashes among the starving.
    hungry = [a for a in residents(w) if a["kind"] == "npc" and a["hunger"] >= 70]
    if len(hungry) >= 2:
        x = rand.choice("famine.conflict", hungry)
        others = [a for a in hungry if a is not x]
        y = rand.choice("famine.conflict.other", others)
        loss = balance.director.dispute_loss
        change_relation(tx, x["id"], y["id"], -loss)
        change_relation(tx, y["id"], x["id"], -loss)
        remember(tx, x["id"], f"饥荒里和{y['name']}为口粮起了争执", topic="dispute", about=[y["id"]], importance=3)
        remember(tx, y["id"], f"饥荒里和{x['name']}为口粮起了争执", topic="dispute", about=[x["id"]], importance=3)
        tx.emit("famine.conflict", None, f"饥肠辘辘的{x['name']}和{y['name']}为最后一点粮食争执起来")

    # Once per chain, someone despairs and plans to leave (no one is removed).
    if f["refugee_day"] is None:
        desperate = [a for a in residents(w) if a["kind"] == "npc" and (a["hunger"] >= 80 or a["mood"] <= 25)]
        if desperate:
            leaver = rand.choice("famine.refugee", desperate)
            tx.set(["director", "famine", "refugee_day"], clock.day(w["tick"]))
            tx.set(["director", "famine", "refugees"], [leaver["id"]])
            bubble(tx, leaver["id"], "这里待不下去了……", 8)
            remember(tx, leaver["id"], "动了离开雾河镇的念头", topic="famine", importance=4)
            tx.emit("famine.refugee", leaver["id"], f"{leaver['name']}收拾行囊，打算离开雾河镇另寻生路")


def _to_recovery(tx: Tx, text: str) -> None:
    w = tx.state
    tx.set(["director", "famine", "phase"], "recovery")
    tx.set(["director", "famine", "recovery_since"], w["tick"])
    tx.emit("famine.recovery", None, text)
    for a in residents(w):
        remember(tx, a["id"], "饥荒总算熬过去了", topic="famine", importance=4)


def _maybe_end(tx: Tx) -> None:
    """Recovery ends when enough time has passed or the market is restocked."""
    w = tx.state
    f = w["director"]["famine"]
    cfg = effective(w)
    restocked = _stocks_below(w, cfg["recover_stock"]) is False
    elapsed = f["recovery_since"] is not None and \
        w["tick"] - f["recovery_since"] >= cfg["recovery_days"] * balance.time.ticks_per_day
    if not (restocked or elapsed):
        return
    _end(tx, "饥荒结束")


def _end(tx: Tx, text: str) -> None:
    w = tx.state
    f = w["director"]["famine"]
    survived = len(w["agents"])
    days = max(1, (w["tick"] - f["since"]) // balance.time.ticks_per_day)
    tx.set(["director", "famine"], None)
    if w["director"]["drought"]:
        # The dry spell outlived this famine; pause before the next chain,
        # so a stubborn drought cannot churn famine/relief cycles back to back.
        tx.set(["director", "famine_cooldown_until"],
               w["tick"] + balance.famine.restart_cooldown_days * balance.time.ticks_per_day)
    tx.emit("famine.end", None,
            f"{text}。这场持续约{days}天的荒年考验了雾河镇的每一个人，如今{survived}位居民继续生活",
            days=days, survivors=survived)


def force_end(tx: Tx, text: str) -> None:
    """End an active chain immediately (god hand)."""
    if famine(tx.state):
        _end(tx, text)


def relief(tx: Tx, proposer: str) -> dict:
    """Execute a passed relief proposal: the merchant opens the granary.

    Grain is drawn from the shared market stock and shared among residents;
    hunger drops a little for everyone.  The chain eases into recovery.

    Defensive: the vote window is a whole day, so the famine may have ended
    or the stock may have run out since the proposal was made.  In those
    cases nothing is distributed and the close result explains why — this
    function must never raise, or the hall's after-tick hook would stall.
    """
    w = tx.state
    f = famine(w)
    if f is None:
        return {"given": 0, "note": "饥荒已经结束，无需再开仓"}
    cfg = effective(w)
    budget = cfg["relief_stock_cost"]
    per = cfg["relief_grain_per_person"]
    given = 0
    for a in residents(w):
        qty = min(per, w["market"]["stock"].get("grain", 0), max(0, budget - given))
        if qty < 1:
            break
        tx.stock("grain", -qty)
        tx.give(a["id"], "grain", qty)
        tx.stat(a["id"], "hunger", -cfg["relief_hunger_relief"])
        given += qty
    if not given:
        return {"given": 0, "note": "商行存粮不足，开仓无粮可分"}
    tx.set(["director", "famine", "relief_day"], clock.day(w["tick"]))
    if f["phase"] in ("shortage", "crisis"):
        _to_recovery(tx, "开仓赈济，饥荒进入恢复期")
    tx.emit("famine.relief", None, f"商行开仓放粮{given}份，每户分得粮食，饥饿稍解", given=given)
    return {"given": given}


__all__ = ["famine", "active", "phase", "effective", "yield_multiplier", "yield_hint",
           "hunger_extra", "midnight", "relief", "force_end"]
