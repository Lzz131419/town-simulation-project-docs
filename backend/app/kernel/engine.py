"""Kernel entry point: execute commands, replay events.

    world = new_world(seed)
    result = execute(world, {"type": "tick"})      # mutates world on success
    replay(snapshot, result.events)               # rebuilds the same world

`execute` works on a copy and only swaps it in when the command and the
invariant checks succeed, so a rejected command leaves the world untouched.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from . import invariants
from .commands import dispatch
from .tx import Tx, apply_event
from .world import new_world

__all__ = ["Result", "execute", "replay", "new_world", "copy_world"]


@dataclass
class Result:
    events: list[dict] = field(default_factory=list)
    value: object = None


def copy_world(world: dict) -> dict:
    return json.loads(json.dumps(world))


def execute(world: dict, command: dict) -> Result:
    _install()
    working = copy_world(world)
    tx = Tx(working)
    value = dispatch(tx, command)
    tx.flush()
    invariants.check(working)
    world.clear()
    world.update(working)
    return Result(tx.events, value)


def replay(world: dict, events: list[dict]) -> dict:
    """Apply recorded events in order (mutates and returns `world`)."""
    for event in events:
        apply_event(world, event)
    return world


_installed = False


def _install() -> None:
    """Install minds/society behaviour into the kernel hooks exactly once."""
    global _installed
    if _installed:
        return
    _installed = True
    try:
        from ..minds import install
    except ImportError:  # pragma: no cover - minds package is optional during bring-up
        return
    install()
