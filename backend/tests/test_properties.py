"""Property-based tests: random command sequences can never break the world.

For any interleaving of player commands (valid or not) and clock ticks:
  * a rejected command leaves the world byte-for-byte unchanged;
  * every invariant holds after every command (money conserved, nothing negative,
    stats in range, sleepers idle);
  * replaying the recorded events from the start rebuilds the identical world;
  * running the same sequence twice produces the identical event log.
"""

from __future__ import annotations

import json

from hypothesis import HealthCheck, event, given, settings, strategies as st

from app.kernel import RuleError, copy_world, execute, new_world, replay
from app.kernel import invariants
from app.kernel.content import ACTIONS, ITEMS, PLAYERS, PROJECTS, REQUESTS

BASE = new_world(42)
PLAYER_IDS = [p for p, _ in PLAYERS]
AGENTS = PLAYER_IDS + [f"npc-{i}" for i in range(1, 7)]
ITEM_KEYS = sorted(ITEMS)

agent = st.sampled_from(AGENTS)
player = st.sampled_from(PLAYER_IDS)
item = st.sampled_from(ITEM_KEYS + ["gold"])
simple_action = st.sampled_from(sorted(ACTIONS) + ["fly"]).map(lambda k: {"type": k})
trade_action = st.builds(lambda kind, i, q: {"type": kind, "item": i, "qty": q},
                         st.sampled_from(["buy", "sell"]), item, st.integers(0, 12))
deliver_action = st.builds(lambda i: {"type": "deliver", "item": i}, st.sampled_from(sorted(REQUESTS) + ["ore"]))
contribute_action = st.builds(lambda p, i, q: {"type": "contribute", "project": p, "item": i, "qty": q},
                              st.sampled_from(sorted(PROJECTS)), st.sampled_from(["wood", "cash", "cloth", "ore"]),
                              st.integers(1, 10))
social_action = st.builds(lambda k, t: {"type": k, "target": t}, st.sampled_from(["talk", "gift", "visit"]), agent)
go_action = st.builds(lambda p: {"type": "go", "place": p}, st.sampled_from(["plaza", "market", "dock", "nowhere"]))
action = st.one_of(simple_action, trade_action, deliver_action, contribute_action, social_action, go_action)

ticks = st.builds(lambda n: {"type": "tick", "_repeat": n}, st.integers(1, 24))
commands = st.one_of(
    ticks, ticks, ticks, ticks, ticks,
    st.builds(lambda a, act, src: {"type": "act", "agent": a, "action": act, "source": src},
              agent, action, st.sampled_from(["manual", "twin", "bogus"])),
    st.builds(lambda a, side, i, p, q: {"type": "book.post", "agent": a, "side": side, "item": i, "price": p, "qty": q},
              agent, st.sampled_from(["bid", "ask", "x"]), item, st.integers(0, 30), st.integers(0, 6)),
    st.builds(lambda a, o: {"type": "book.cancel", "agent": a, "order": o}, agent, st.integers(1, 6)),
    st.builds(lambda a, v: {"type": "propose", "agent": a, "proposal": {"kind": "param", "param": "market_tax_pct", "value": v}},
              agent, st.integers(-1, 12)),
    st.builds(lambda a, p, amt: {"type": "propose", "agent": a, "proposal": {"kind": "fund", "project": p, "amount": amt}},
              agent, st.sampled_from(sorted(PROJECTS)), st.integers(0, 600)),
    st.builds(lambda a, p, c: {"type": "vote", "agent": a, "proposal": p, "choice": c},
              agent, st.integers(1, 3), st.sampled_from(["yes", "no", "maybe"])),
    st.builds(lambda a, away: {"type": "presence", "agent": a, "away": away}, agent, st.booleans()),
    st.builds(lambda a, m: {"type": "control", "agent": a, "mode": m}, player, st.sampled_from(["manual", "plan", "auto", "x"])),
    st.builds(lambda a, steps: {"type": "plan", "agent": a, "steps": steps}, player, st.lists(action, max_size=9)),
    st.builds(lambda a, r, b: {"type": "contract", "agent": a, "contract": {"reserve": r, "daily_budget": b}},
              player, st.integers(-5, 200), st.integers(0, 300)),
    st.builds(lambda a, e: {"type": "twin.undo", "agent": a, "entry": e}, player, st.integers(0, 10_000)),
    st.builds(lambda a, t: {"type": "say", "agent": a, "text": t}, agent, st.text(max_size=50)),
    st.just({"type": "unknown"}),
)


def run(sequence: list[dict]) -> tuple[dict, list[dict]]:
    world = copy_world(BASE)
    log: list[dict] = []
    for cmd in sequence:
        repeat = cmd.get("_repeat", 1)
        clean = {k: v for k, v in cmd.items() if k != "_repeat"}
        for _ in range(repeat):
            before = json.dumps(world, sort_keys=True)
            try:
                log.extend(execute(world, clean).events)
                event(f"applied {clean['type']}")
            except RuleError:
                event(f"rejected {clean['type']}")
                assert json.dumps(world, sort_keys=True) == before, f"rejected {clean} changed the world"
            assert not list(invariants.find(world)), clean
    return world, log


@settings(max_examples=80, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(commands, min_size=8, max_size=40))
def test_random_commands_keep_the_world_sound(sequence):
    world, log = run(sequence)
    assert replay(copy_world(BASE), log) == world


@settings(max_examples=15, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(commands, min_size=1, max_size=15))
def test_same_sequence_same_log(sequence):
    assert run(sequence)[1] == run(sequence)[1]


@settings(max_examples=40, deadline=None)
@given(st.dictionaries(st.text(max_size=8), st.one_of(st.integers(), st.text(max_size=8), st.none()), max_size=5))
def test_garbage_actions_are_rejected_cleanly(raw):
    world = copy_world(BASE)
    before = json.dumps(world, sort_keys=True)
    try:
        execute(world, {"type": "act", "agent": "wangjue", "action": raw})
    except RuleError:
        assert json.dumps(world, sort_keys=True) == before
