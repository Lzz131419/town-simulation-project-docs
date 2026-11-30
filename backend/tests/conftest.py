"""Shared fixtures: fresh worlds and helpers to drive the kernel."""

from __future__ import annotations

import pytest

from app.kernel import copy_world, execute, new_world


class Sim:
    """A world plus the full event log, so tests can check replay."""

    def __init__(self, seed: int = 7) -> None:
        self.world = new_world(seed)
        self.start = copy_world(self.world)
        self.events: list[dict] = []

    def run(self, command: dict):
        result = execute(self.world, command)
        self.events.extend(result.events)
        return result

    def act(self, agent: str, action: dict, source: str = "manual"):
        return self.run({"type": "act", "agent": agent, "action": action, "source": source})

    def ticks(self, n: int) -> None:
        for _ in range(n):
            self.run({"type": "tick"})

    def until(self, predicate, limit: int = 400) -> int:
        for i in range(limit):
            if predicate(self.world):
                return i
            self.run({"type": "tick"})
        raise AssertionError("condition not reached")

    def agent(self, aid: str) -> dict:
        return self.world["agents"][aid]

    def texts(self, type_: str | None = None) -> list[str]:
        return [e["text"] for e in self.events if e["text"] and (type_ is None or e["type"] == type_)]

    def online(self, aid: str) -> None:
        self.run({"type": "presence", "agent": aid, "away": False})


@pytest.fixture
def sim() -> Sim:
    return Sim()


@pytest.fixture
def player(sim: Sim) -> str:
    """A player who is online and in manual control."""
    sim.online("wangjue")
    return "wangjue"
