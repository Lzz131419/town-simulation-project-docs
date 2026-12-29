"""Habit layer: a daily routine per personality, pure and stateless.

The routine is recomputed from (personality, day) whenever needed, so it costs
nothing to store and the API can show the same schedule the kernel uses.
"""

from __future__ import annotations

from ...domain import clock
from ...domain.world import bedtime

# focus weights: work, social, leisure, home
BASE = [
    # (from_hour, to_hour, focus)
    (0, 9, "work"),
    (9, 12, "work"),
    (12, 14, "social"),
    (14, 17, "work"),
    (17, 19, "leisure"),
    (19, 24, "home"),
]
TWEAKS = {
    "diligent": {"social": ("work", 12, 13), "leisure": ("work", 17, 18)},
    "sociable": {"work": ("social", 16, 17), "home": ("social", 19, 21)},
    "introvert": {"social": ("leisure", 12, 14)},
    "quiet": {"social": ("leisure", 13, 14)},
    "merchant": {"work": ("trade", 14, 17)},
    "generous": {"leisure": ("social", 17, 18)},
}
FOCUS_NAMES = {"work": "干活", "social": "串街聊天", "leisure": "消遣", "home": "回家", "trade": "做买卖", "sleep": "睡觉"}


def routine(personality: str, day: int) -> list[dict]:
    blocks = [list(b) for b in BASE]
    for _, (new_focus, start, end) in TWEAKS.get(personality, {}).items():
        blocks.append([start, end, new_focus])
    # Weekends of a sort: every 7th day everyone takes a long lunch.
    if day % 7 == 0:
        blocks.append([12, 15, "leisure" if personality in ("introvert", "quiet") else "social"])
    out = []
    for hour in range(24):
        focus = None
        for start, end, f in blocks:
            if start <= hour < end:
                focus = f  # later entries win
        out.append(focus)
    return out


def schedule(a: dict, day: int) -> list[dict]:
    """Compact blocks for the UI: [{from, to, focus, label}]."""
    hours = routine(a["personality"], day)
    wake, bed = bedtime(a)
    for h in range(24):
        if h < wake or h >= bed:
            hours[h] = "sleep"
    blocks: list[dict] = []
    for h, focus in enumerate(hours):
        if blocks and blocks[-1]["focus"] == focus:
            blocks[-1]["to"] = h + 1
        else:
            blocks.append({"from": h, "to": h + 1, "focus": focus, "label": FOCUS_NAMES[focus]})
    return blocks


def focus_now(w: dict, a: dict) -> str:
    h = int(clock.hour(w["tick"]))
    return routine(a["personality"], clock.day(w["tick"]))[h]
