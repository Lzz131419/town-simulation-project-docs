"""Social life: gossip, nightly reflection, family dinners and lantern festivals."""

from __future__ import annotations

from .. import clock
from ..balance import balance
from ..content import BUILDINGS, PLACES
from ..grid import distance
from ..rand import Rand
from ..tx import Tx
from ..world import is_market_day, owned_home, project_done, relation, residents, same_family
from . import progress
from .common import bubble, change_relation, remember

S = balance.social
POSITIVE = ("gift", "civic", "visit", "trade")
NEGATIVE = ("dispute",)
OPINIONS = ((85, "挚友"), (70, "好朋友"), (50, "熟人"), (25, "点头之交"), (0, "合不来"))


def opinion_word(value: int) -> str:
    for threshold, word in OPINIONS:
        if value >= threshold:
            return word
    return OPINIONS[-1][1]


def small_talk(tx: Tx, aid: str, oid: str) -> str:
    """What `oid` says to `aid`: fresh gossip about a third person if any, else chit-chat."""
    w = tx.state
    speaker, listener = w["agents"][oid], w["agents"][aid]
    recent = [m for m in speaker["memories"]
              if w["tick"] - m["tick"] <= 2 * balance.time.ticks_per_day
              and any(x not in (aid, oid) for x in m["about"]) and m["topic"] in POSITIVE + NEGATIVE]
    if recent:
        memory = max(recent, key=lambda m: (m["importance"], m["tick"]))
        subject = next(x for x in memory["about"] if x not in (aid, oid))
        name = w["agents"][subject]["name"]
        shift = S.gossip_shift if memory["topic"] in POSITIVE else -S.gossip_shift
        change_relation(tx, aid, subject, shift)
        tone = "人真不错" if shift > 0 else "最近和我闹得不太愉快"
        return f"{name}{tone}——{memory['text'][:18]}"
    lines = []
    if w["weather"] in ("rain", "storm"):
        lines.append("这雨下得，河水又涨了。")
    elif w["weather"] == "fog":
        lines.append("雾这么大，对岸都看不见了。")
    else:
        lines.append("今天河上的雾散得早，真舒服。")
    if is_market_day(w):
        lines.append("集市日人真多，你备好货了吗？")
    unfinished = [pid for pid, s in sorted(w["projects"].items()) if not s["done"]]
    if unfinished:
        from ..content import PROJECTS
        lines.append(f"听说{PROJECTS[unfinished[0]]['name']}还差些材料。")
    if speaker["hunger"] > 60:
        lines.append("肚子有点饿了，等会儿去吃点东西。")
    rel = relation(speaker, aid)
    lines.append(f"能遇到你真好，{listener['name']}。" if rel >= 70 else "有空一起去河边走走吧。")
    return lines[(w["tick"] + len(aid) * 7 + len(oid)) % len(lines)]


def reflect(tx: Tx, aid: str) -> None:
    """Nightly reflection: turn the day's memories into one summary line."""
    w = tx.state
    a = w["agents"][aid]
    start = w["tick"] - balance.time.ticks_per_day
    today = [m for m in a["memories"] if m["tick"] > start and m["topic"] != "reflection"]
    if not today:
        return
    people = sorted({x for m in today for x in m["about"] if x in w["agents"]})
    topics = {m["topic"] for m in today}
    parts = []
    if "work" in topics or "civic" in topics:
        parts.append("忙了一整天")
    if "trade" in topics:
        parts.append("做了几笔买卖")
    if people:
        names = "、".join(w["agents"][p]["name"] for p in people[:3])
        best = max(people, key=lambda p: relation(a, p))
        parts.append(f"见了{names}，觉得{w['agents'][best]['name']}是{opinion_word(relation(a, best))}")
    if a["mood"] >= 70:
        parts.append("心里挺满足")
    elif a["mood"] < 35:
        parts.append("有些闷闷不乐")
    if parts:
        remember(tx, aid, "回想今天：" + "，".join(parts) + "。", topic="reflection", about=people[:3])


def dined_today(w: dict, a: dict) -> bool:
    return bool(a["family"]) and w["town"].get("dinners", {}).get(a["family"]["group"]) == clock.day(w["tick"])


def family_dinner(tx: Tx) -> None:
    w = tx.state
    groups: dict[str, list[dict]] = {}
    for a in residents(w):
        if a["family"] and not a["sleeping"] and not dined_today(w, a):
            groups.setdefault(a["family"]["group"], []).append(a)
    for group, members in sorted(groups.items()):
        home = owned_home(w, members[0])
        if not home or len(members) < 2:
            continue
        door = BUILDINGS[home]["door_tile"]
        present = [m for m in members if max(abs(m["x"] - door[0]), abs(m["z"] - door[1])) <= 2]
        if len(present) < 2:
            continue
        for m in present:
            tx.stat(m["id"], "hunger", -S.family_meal_hunger_relief)
            tx.stat(m["id"], "mood", 5)
            for other in present:
                if other is not m and same_family(m, other):
                    change_relation(tx, m["id"], other["id"], S.family_meal_relation_gain)
        if "dinners" not in w["town"]:
            tx.set(["town", "dinners"], {})
        tx.set(["town", "dinners", group], clock.day(w["tick"]))
        names = "和".join(m["name"] for m in present)
        tx.emit("family.dinner", present[0]["id"], f"{names}在家里一起吃了晚饭",
                members=[m["id"] for m in present])


def schedule_festival(tx: Tx) -> str:
    w = tx.state
    d = clock.day(w["tick"])
    day = d if clock.hour(w["tick"]) < 17 else d + 1
    cost = min(balance.governance.festival_cost, max(0, w["treasury"]))
    npcs = [a["id"] for a in residents(w) if a["kind"] == "npc"]
    share = cost // max(1, len(npcs))
    for aid in npcs:  # performers and stall keepers are paid; money stays in town
        tx.transfer(None, aid, share)
    tx.set(["director", "festival_day"], day)
    tx.emit("festival.scheduled", None, f"灯会定在第{day}日晚上七点，广场见！", day=day)
    return f"灯会定在第{day}日晚上"


def run_festival(tx: Tx) -> None:
    w = tx.state
    plaza = PLACES["plaza"]
    near = [a for a in residents(w) if not a["sleeping"] and distance(a, plaza) <= 8]
    for a in near:
        tx.stat(a["id"], "mood", balance.governance.festival_mood)
        progress.record(tx, a["id"], "festival", 10)
        for b in near:
            if b is not a:
                change_relation(tx, a["id"], b["id"], balance.governance.festival_relation_gain)
        remember(tx, a["id"], "在灯会上看满河灯火", topic="festival", about=[b["id"] for b in near if b is not a][:4],
                 importance=4)
        bubble(tx, a["id"], "好美的灯！", 6)
    tx.inc(["town", "festivals"], 1)
    tx.emit("festival", None, f"灯会开始了！{len(near)}位居民在广场看灯", participants=[a["id"] for a in near])


def festival_tonight(w: dict) -> bool:
    return w["director"]["festival_day"] == clock.day(w["tick"]) and project_done(w, "lantern_street")


def dispute(tx: Tx, rand: Rand) -> str:
    w = tx.state
    npcs = [a["id"] for a in residents(w) if a["kind"] == "npc"]
    pairs = [(x, y) for i, x in enumerate(npcs) for y in npcs[i + 1:]]
    if not pairs:
        return "街坊有些小争执，很快就平息了"
    x, y = rand.choice("dispute", pairs)
    loss = balance.director.dispute_loss
    change_relation(tx, x, y, -loss)
    change_relation(tx, y, x, -loss)
    ax, ay = w["agents"][x], w["agents"][y]
    remember(tx, x, f"和{ay['name']}吵了一架", topic="dispute", about=[y], importance=3)
    remember(tx, y, f"和{ax['name']}吵了一架", topic="dispute", about=[x], importance=3)
    return f"邻里纠纷：{ax['name']}和{ay['name']}闹了些不愉快"
