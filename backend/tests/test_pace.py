"""Slow shared calendar, responsive walking, and existing log compatibility."""
from __future__ import annotations

import asyncio

import pytest

from app.domain import copy_world, execute, new_world, replay
from app.domain.balance import balance
from app.domain.grid import RIVER_BRIDGE_TILES
from app.domain.rules.actions import work_ticks


@pytest.mark.parametrize("minutes", [20, 30, 45])
def test_day_setting_does_not_scale_network_timers(minutes):
    from app.infra.config import Settings
    s = Settings(_env_file=None, day_minutes=minutes, tick_seconds=None,
                 heartbeat_timeout=20, command_timeout=6, session_hours=168)
    assert s.effective_tick_seconds * balance.time.ticks_per_day == minutes * 60
    assert (s.heartbeat_timeout, s.command_timeout, s.session_hours, s.stride_seconds) == (20, 6, 168, 0.5)
    assert Settings(_env_file=None, tick_seconds=2).effective_tick_seconds == 2


def walking_world(place="fishery"):
    w = new_world(2026)
    execute(w, {"type": "presence", "agent": "wangjue", "away": False})
    execute(w, {"type": "act", "agent": "wangjue", "action": {"type": "go", "place": place}})
    return w


def test_strides_move_on_the_route_without_advancing_needs_or_calendar():
    w = walking_world()
    start = copy_world(w)
    expected = [tuple(p) for p in w["agents"]["wangjue"]["path"]]
    assert len(expected) > 4
    events = []
    for tile in expected:
        events.extend(execute(w, {"type": "stride"}).events)
        a = w["agents"]["wangjue"]
        assert (a["x"], a["z"]) == tile
        assert w["tick"] == start["tick"]
        assert a["hunger"] == start["agents"]["wangjue"]["hunger"]
        assert w["market"] == start["market"]
    assert w["agents"]["wangjue"]["task"] is None
    assert replay(start, events) == w


def test_cancel_stops_strides_and_work_only_settles_once_per_tick():
    w = walking_world()
    execute(w, {"type": "stride"})
    execute(w, {"type": "cancel", "agent": "wangjue"})
    before = copy_world(w)
    for _ in range(10):
        execute(w, {"type": "stride"})
    assert w == before
    execute(w, {"type": "act", "agent": "wangjue", "action": {"type": "fish"}})
    inv = copy_world(w)["agents"]["wangjue"]["inventory"]
    for _ in range(100):
        execute(w, {"type": "stride"})
    assert w["agents"]["wangjue"]["inventory"] == inv
    # Arriving starts the work phase at once; the catch lands only when it ends, exactly once.
    task = w["agents"]["wangjue"]["task"]
    assert task["work_from"] == w["tick"] and task["stay_until"] == w["tick"] + work_ticks("fish")
    done = 0
    for _ in range(work_ticks("fish")):
        result = execute(w, {"type": "tick", "walk": False})
        done += sum(e["type"] == "action.done" and e["actor"] == "wangjue" for e in result.events)
    assert done == 1
    assert w["agents"]["wangjue"]["inventory"] != inv
    settled = copy_world(w)["agents"]["wangjue"]
    for _ in range(10):
        execute(w, {"type": "stride"})
    assert w["agents"]["wangjue"] == settled


def test_host_tick_does_not_double_move_and_bridge_closure_is_respected():
    w = walking_world("herb_garden")
    path = w["agents"]["wangjue"]["path"]
    assert any(tuple(p) in RIVER_BRIDGE_TILES for p in path)
    old = copy_world(w)["agents"]["wangjue"]
    execute(w, {"type": "tick", "walk": False})
    a = w["agents"]["wangjue"]
    assert (a["x"], a["z"], a["path"]) == (old["x"], old["z"], old["path"])
    w["director"]["bridge_closed_until"] = w["tick"] + 24
    for _ in range(100):
        execute(w, {"type": "stride"})
        a = w["agents"]["wangjue"]
        assert (a["x"], a["z"]) not in RIVER_BRIDGE_TILES


def test_simhost_processes_commands_between_slow_ticks_and_replays_sqlite(tmp_path, monkeypatch):
    from app.infra import db
    from app.infra.config import settings
    from app.infra.models import Base
    from app.repositories import event_store
    from app.workers.command_worker import CommandWorker
    import app.workers.command_worker as host_module

    monkeypatch.setattr(settings, "database_url", f"sqlite:///{tmp_path}/pace.db")
    monkeypatch.setattr(settings, "stride_seconds", 0.5)
    db.reset_engine()
    Base.metadata.create_all(db.engine())
    now = [100.0]
    # Replace only the host's time binding, not asyncio's monotonic clock.
    from types import SimpleNamespace
    monkeypatch.setattr(host_module, "time", SimpleNamespace(monotonic=lambda: now[0]))

    async def scenario():
        host = CommandWorker(tick_seconds=12.5)
        await host.start()
        event_store.submit({"type": "presence", "agent": "wangjue", "away": False})
        cid = event_store.submit({"type": "act", "agent": "wangjue", "action": {"type": "go", "place": "fishery"}})
        await host.step()
        assert event_store.command(cid).status == "applied"
        assert host.world["tick"] == 0
        a = copy_world(host.world)["agents"]["wangjue"]
        now[0] += 0.5
        await host.step()
        assert host.world["tick"] == 0
        assert len(host.world["agents"]["wangjue"]["path"]) == len(a["path"]) - 1
        host.paused = True
        before = copy_world(host.world)
        now[0] += 20
        await host.step()
        assert host.world == before
        host.paused = False
        await host.step()
        assert host.world["tick"] == 1  # no backlog burst
        # A whole day of scheduled ticks, with real SQLite event persistence.
        for _ in range(143):
            now[0] += 12.5
            await host.step()
        assert host.world["tick"] == 144
        restored, seq = event_store.load_world()
        assert restored == host.world and seq == host.seq
        before = copy_world(host.world)
        await host.stop()
        now[0] += 86400
        restarted = CommandWorker(tick_seconds=12.5)
        await restarted.start()
        await restarted.step()
        assert restarted.world == before  # downtime is not simulated
        await restarted.stop()

    try:
        asyncio.run(scenario())
    finally:
        db.reset_engine()
