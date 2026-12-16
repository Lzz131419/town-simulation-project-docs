"""The clock command: advance one tick, run daily rollover and every resident."""

from __future__ import annotations

from . import clock, inventory as inv
from .balance import balance
from .content import ACTIONS
from .errors import RuleError
from .grid import RIVER_BRIDGE_TILES, distance, route
from .hooks import hooks
from .rand import Rand
from .rules import actions, body, civic, market, plans, weather
from .rules.common import activity
from .tx import Tx
from .world import bridges_closed, home_spot, param


def tick(tx: Tx, *, walk: bool = True) -> None:
    w = tx.state
    tx.inc(["tick"], 1)
    t = w["tick"]
    rand = Rand(w["seed"], t)
    tx.emit("tick", None, "", tick=t, clock=clock.label(t))
    if clock.is_midnight(t):
        rollover(tx, rand)
    weather.clear_fog(tx)
    if clock.minute_of_day(t) % 60 == 0:
        _guarded(tx, hooks.hourly, rand, "hourly")
    civic.settle_flood(tx)
    for aid in sorted(w["agents"]):
        agent_tick(tx, rand, aid, walk=walk)
    _guarded(tx, hooks.after_tick, rand, "after_tick")
    tx.flush("tick.end")


def _guarded(tx: Tx, hook, rand: Rand, name: str) -> None:
    """A failing society hook is rolled back and logged; it must never stop the clock."""
    try:
        with tx.attempt():
            hook(tx, rand)
    except RuleError as error:
        tx.emit("sys.error", None, "", hook=name, reason=str(error))


def rollover(tx: Tx, rand: Rand) -> None:
    """Midnight: close the day's books and set up the new day."""
    w = tx.state
    d = clock.day(w["tick"])
    market.roll_candles(tx)
    market.ship_surplus(tx)
    for aid in sorted(w["agents"]):
        a = w["agents"][aid]
        body.midnight(tx, aid)
        spoiling = inv.spoiling(a["inventory"], 25)
        tx.decay(aid, 25)
        if spoiling:
            tx.emit("spoilage", aid, f"{a['name']}有{spoiling}份食物放坏了", qty=spoiling)
    levy(tx)
    weather.advance_climate(tx, rand)
    if w["weather"] == "storm":
        civic.start_flood(tx)
    advance_market_day(tx, d)
    _guarded(tx, hooks.midnight, rand, "midnight")
    tx.emit("day", None, f"第{d}日开始了", day=d, season=w["season"], weather=w["weather"])


def levy(tx: Tx) -> None:
    w = tx.state
    rate = param(w, "levy_pct")
    total = 0
    for aid in sorted(w["agents"]):
        a = w["agents"][aid]
        protected = max(balance.economy.protected_cash, a["contract"]["reserve"])
        surplus = max(0, a["cash"] - protected)
        amount = min(surplus, -(-surplus * rate // 100))
        if amount:
            tx.transfer(aid, None, amount)
            total += amount
    if total:
        tx.emit("levy", None, f"今日公共维护金共{total}镇币入库", amount=total, rate=rate)


def advance_market_day(tx: Tx, d: int) -> None:
    w = tx.state
    md = w["market_day"]
    if md["active"]:
        tx.set(["market_day", "active"], False)
    if d >= md["next_day"]:
        tx.set(["market_day", "active"], True)
        tx.set(["market_day", "next_day"], d + param(w, "market_day_interval"))
        tx.emit("market_day", None, "今天是集市日！卖价上浮，委托酬劳与成长加倍，广场摆满了摊位", day=d)
    elif d == md["next_day"] - 1:
        tx.emit("market_day.soon", None, "明天是集市日，大家记得备好货物", day=d + 1)


def agent_tick(tx: Tx, rand: Rand, aid: str, *, walk: bool = True) -> None:
    w = tx.state
    if not w["agents"][aid].get("alive", True):
        return
    body.tick_needs(tx, aid)
    a = w["agents"][aid]
    if a["sleeping"]:
        body.advance_sleep(tx, aid)
        return
    if a["path"]:
        if not walk or not _walk(tx, aid):
            return
        a = w["agents"][aid]
        if a["path"]:
            return
    if a["task"]:
        _arrive(tx, rand, aid)
        return
    if w["tick"] < a["next_think"]:
        return
    try:
        with tx.attempt():
            hooks.idle(tx, rand, aid)
    except RuleError as error:
        a = w["agents"][aid]
        tx.agent_set(aid, "next_think", w["tick"] + balance.minds.retry_ticks)
        tx.emit("action.blocked", aid, f"{a['name']}：{error}", reason=str(error))


def _walk(tx: Tx, aid: str, limit: int | None = None) -> bool:
    """Advance along the path; returns False if the resident had to stop."""
    w = tx.state
    a = w["agents"][aid]
    steps = min(limit or balance.movement.tiles_per_tick, len(a["path"]))
    if bridges_closed(w) and any(tuple(p) in RIVER_BRIDGE_TILES for p in a["path"]):
        target = a["path"][-1]
        try:
            new_path = route(a["x"], a["z"], target[0], target[1], True)
        except RuleError:
            task = a["task"]
            tx.agent_set(aid, "path", [])
            tx.agent_set(aid, "task", None)
            tx.agent_set(aid, "dest", None)
            tx.agent_set(aid, "next_think", w["tick"] + balance.minds.retry_ticks)
            activity(tx, aid, "桥封了，只好折返")
            tx.emit("action.blocked", aid, f"{a['name']}：桥封闭了，过不去河", reason="bridge", step=task)
            return False
        tx.agent_set(aid, "path", new_path)
        a = w["agents"][aid]
        steps = min(limit or balance.movement.tiles_per_tick, len(a["path"]))
    tx.walk(aid, steps)
    return True


def stride(tx: Tx) -> None:
    """One path tile per resident, without changing game time or repeating production.

    Existing tick-only command replays retain their old semantics. Hosted simulation
    issues ticks with walk=False and separate strides. Existing saves need no migration.
    """
    w = tx.state
    rand = Rand(w["seed"], w["tick"])
    for aid in sorted(w["agents"]):
        a = w["agents"][aid]
        if a["sleeping"] or not a["path"]:
            continue
        if not _walk(tx, aid, limit=1):
            continue
        a = w["agents"][aid]
        # Travel and going to bed finish on arrival; other actions start their work phase
        # right away (so the figure gets to work as it arrives) and still settle on ticks.
        if not a["path"] and a["task"]:
            _arrive(tx, rand, aid)
    tx.flush("stride")


def _arrive(tx: Tx, rand: Rand, aid: str) -> None:
    w = tx.state
    a = w["agents"][aid]
    task = a["task"]
    kind = task["type"]
    if kind in ("talk", "gift") and task.get("target"):
        other = w["agents"].get(task["target"])
        if other and distance(a, other) > balance.social.talk_range and task.get("chase", 0) < 3:
            try:
                path = route(a["x"], a["z"], other["x"], other["z"], bridges_closed(w))
            except RuleError:
                path = []
            if path:
                tx.agent_set(aid, "path", path)
                tx.set(["agents", aid, "task", "chase"], task.get("chase", 0) + 1)
                return
    if kind in ("rest", "home", "upgrade_home") and task.get("chase", 0) < 5:
        spot = home_spot(w, a)
        if (a["x"], a["z"]) != (spot["x"], spot["z"]):
            try:
                path = route(a["x"], a["z"], spot["x"], spot["z"], bridges_closed(w))
            except RuleError:
                path = []
            if path:
                tx.agent_set(aid, "path", path)
                tx.set(["agents", aid, "task", "chase"], task.get("chase", 0) + 1)
                return
    clean = {k: v for k, v in task.items() if k not in actions.PHASE_KEYS}
    ticks = actions.work_ticks(kind)
    if ticks and "stay_until" not in task:
        # Work phase: check now that the action can succeed, so nobody toils for nothing,
        # then stay on the spot. Rewards are paid when the phase ends.
        try:
            actions.rehearse(tx, aid, clean)
        except RuleError as error:
            _fail(tx, aid, clean, error)
            return
        tx.set(["agents", aid, "task", "work_from"], w["tick"])
        tx.set(["agents", aid, "task", "stay_until"], w["tick"] + ticks)
        activity(tx, aid, f"正在{ACTIONS[kind]['name']}")
        return
    if ticks and w["tick"] < task["stay_until"]:
        return
    try:
        with tx.attempt():
            actions.settle(tx, aid, clean)
    except RuleError as error:
        _fail(tx, aid, clean, error)


def _fail(tx: Tx, aid: str, clean: dict, error: RuleError) -> None:
    tx.agent_set(aid, "task", None)
    tx.agent_set(aid, "dest", None)
    plans.fail(tx, aid, {k: v for k, v in clean.items() if k != "source"}, str(error))
