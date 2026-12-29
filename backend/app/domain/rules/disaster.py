"""Disaster chains: flood, plague, snow and locust templates.

One chain lives at a time in ``world["director"]["disaster"]`` (None when
inactive).  Each template is a phase machine — onset -> peak -> recovery ->
end — evaluated once per midnight.  Every number comes from
``balance.disaster``; every change goes through ``Tx``, so chains replay
exactly.  Effects stack with the famine chain (both can be active).

``balance.disaster.enabled = False`` disables the chains; the original daily
event cards keep working.
"""

from __future__ import annotations

from ..balance import balance
from ..rand import Rand
from ..tx import Tx
from ..world import residents
from .common import bubble, remember

TEMPLATES = ("flood_chain", "plague", "snow", "locust")
NAMES = {"flood_chain": "洪涝", "plague": "瘟疫", "snow": "雪灾", "locust": "蝗灾"}
PHASES = ("onset", "peak", "recovery")


def disaster(w: dict) -> dict | None:
    return w["director"].get("disaster")


def active(w: dict) -> bool:
    return disaster(w) is not None


def template(w: dict, kind: str) -> dict:
    cfg = balance.disaster
    tpl = dict(cfg.templates.get(kind, {}))
    shift = cfg.severity_days_shift.get(cfg.severity, 0)
    for key in ("onset_days", "peak_days"):
        tpl[key] = max(1, tpl.get(key, 1) + shift)
    return tpl


def yield_multiplier(w: dict, kind: str) -> float | None:
    """Production factor for an action category while a disaster is active."""
    d = disaster(w)
    if not balance.disaster.enabled or not d:
        return None
    tpl = template(w, d["kind"])
    if d["phase"] == "recovery":
        return None
    if d["kind"] == "locust" and kind in balance.season.farm_actions:
        return tpl["yield_multiplier"]
    if d["kind"] == "snow" and kind in ("farm", "gather", "chop", "fish"):
        return tpl["yield_multiplier"] if d["phase"] == "peak" else None
    return None


def start(tx: Tx, kind: str) -> str:
    """Begin a chain (called by the director's daily card); returns the card text."""
    w = tx.state
    tx.set(["director", "disaster"], {
        "kind": kind, "severity": balance.disaster.severity,
        "since": w["tick"], "phase": "onset", "days_in_phase": 0,
        "risk": 0, "recovery_since": None,
    })
    text = _onset_text(kind)
    tx.emit("disaster.start", None, text, kind=kind)
    for a in residents(w):
        remember(tx, a["id"], f"镇上起了{NAMES[kind]}，人心不安", topic="disaster", importance=4)
    return text


def _onset_text(kind: str) -> str:
    return {
        "flood_chain": "连日的雨让河水漫上了岸，洪涝逼近雾河镇",
        "plague": "镇子里有人病倒了，郎中说是时疫",
        "snow": "大雪封了路，今年的冬天格外难熬",
        "locust": "蝗虫铺天盖地而来，田里的庄稼危在旦夕",
    }[kind]


def midnight(tx: Tx, rand: Rand) -> None:
    """Advance the active chain once per midnight.

    When the system is disabled mid-run, an active chain ends cleanly instead
    of freezing with its effects permanently on.
    """
    w = tx.state
    if not balance.disaster.enabled:
        d = disaster(w)
        if d:
            kind = d["kind"]
            tx.set(["director", "disaster"], None)
            tx.emit("disaster.end", None, "灾害规则停用，事件结束", kind=kind)
        return
    d = disaster(w)
    if not d:
        return
    tpl = template(w, d["kind"])
    tx.inc(["director", "disaster", "days_in_phase"], 1)

    if d["phase"] == "onset" and d["days_in_phase"] > tpl["onset_days"]:
        tx.set(["director", "disaster", "phase"], "peak")
        tx.set(["director", "disaster", "days_in_phase"], 0)
        if d["kind"] == "flood_chain" and tpl.get("bridge_days"):
            tx.set(["director", "bridge_closed_until"],
                   w["tick"] + tpl["bridge_days"] * balance.time.ticks_per_day)
        tx.emit("disaster.peak", None, _peak_text(d["kind"]), kind=d["kind"])
    elif d["phase"] == "peak" and d["days_in_phase"] > tpl["peak_days"]:
        tx.set(["director", "disaster", "phase"], "recovery")
        tx.set(["director", "disaster", "recovery_since"], w["tick"])
        tx.emit("disaster.recovery", None, _recovery_text(d["kind"]), kind=d["kind"])
    elif d["phase"] == "recovery" and \
            w["tick"] - d["recovery_since"] >= tpl["recovery_days"] * balance.time.ticks_per_day:
        _end(tx)
        return

    # Per-day effects while active.
    if d["phase"] in ("onset", "peak"):
        _effects(tx, rand, tpl)
    elif d["phase"] == "recovery":
        for a in residents(w):
            tx.stat(a["id"], "mood", 1)  # slow return to normal


def _peak_text(kind: str) -> str:
    return {
        "flood_chain": "洪水冲上了街道，桥断了，货物泡了水",
        "plague": "疫病在镇上传开了，不少人卧床不起",
        "snow": "积雪齐膝，出门成了一件苦差事",
        "locust": "蝗虫过境，庄稼被啃得七零八落",
    }[kind]


def _recovery_text(kind: str) -> str:
    return {
        "flood_chain": "洪水退了，大家开始收拾被泡坏的家当",
        "plague": "病人陆续好转，疫情平息了下去",
        "snow": "雪开始化了，道路慢慢通了",
        "locust": "蝗群散去，田里又冒出了新苗",
    }[kind]


def _effects(tx: Tx, rand: Rand, tpl: dict) -> None:
    w = tx.state
    d = w["director"]["disaster"]
    kind = d["kind"]
    if kind == "flood_chain":
        # market stock soaks away a share each day; mood sags
        for item in sorted(w["market"]["stock"]):
            if item == "spoiled":
                continue
            qty = w["market"]["stock"][item]
            loss = max(1, int(qty * tpl["market_loss_rate"]))
            if qty >= 2:
                tx.stock(item, -min(loss, qty - 1))
        for a in residents(w):
            tx.stat(a["id"], "mood", -tpl["mood_drain"])
        tx.emit("disaster.flood.loss", None, "河水漫进仓库，商行有些货物泡了水")
    elif kind == "plague":
        before = d["risk"]
        risk = min(100, before + tpl["risk_gain_per_day"])
        tx.set(["director", "disaster", "risk"], risk)
        if before < tpl["risk_threshold"] <= risk:  # announce once, on crossing
            tx.emit("disaster.plague.risk", None, "时疫越来越凶，坊间人心惶惶")
        sick = [a for a in residents(w) if a["kind"] == "npc" and a["mood"] <= 40]
        for a in sick:
            tx.stat(a["id"], "energy", -tpl["energy_drain"])
            tx.stat(a["id"], "mood", -tpl["mood_drain"])
        if sick and rand.chance("disaster.plague.bubble", 0.5):
            victim = rand.choice("disaster.plague.victim", sick)
            bubble(tx, victim["id"], "咳咳……", 6)
    elif kind == "snow":
        for a in residents(w):
            tx.stat(a["id"], "mood", -tpl["mood_drain"])
            tx.stat(a["id"], "energy", -tpl["energy_extra"])
        tx.emit("disaster.snow.cold", None, "天寒地冻，大家的心情都沉沉的")
    elif kind == "locust":
        tx.emit("disaster.locust.swarm", None, "蝗虫又啃掉了一片庄稼")


def _end(tx: Tx) -> None:
    w = tx.state
    d = w["director"]["disaster"]
    days = max(1, (w["tick"] - d["since"]) // balance.time.ticks_per_day)
    tx.set(["director", "disaster"], None)
    tx.emit("disaster.end", None,
            f"{NAMES[d['kind']]}过去了。这场持续约{days}天的{NAMES[d['kind']]}给雾河镇留下了伤痕，也留下了教训",
            kind=d["kind"], days=days)
    for a in residents(w):
        remember(tx, a["id"], f"{NAMES[d['kind']]}总算过去了", topic="disaster", importance=4)


__all__ = ["disaster", "active", "template", "yield_multiplier", "start", "midnight",
           "TEMPLATES", "NAMES"]
