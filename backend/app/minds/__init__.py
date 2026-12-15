"""Minds and society: installs behaviour into the kernel's hooks.

Called once by `kernel.engine` before the first command.  Everything here is
deterministic: it only reads the world and the per-tick `Rand`.
"""

from __future__ import annotations

from ..kernel import clock
from ..kernel.errors import need
from ..kernel.hooks import hooks
from ..kernel.rules import book, director, famine, hall, population, society, twin
from . import deliberation, reflex

_installed = False


def install() -> None:
    global _installed
    if _installed:
        return
    _installed = True
    hooks.idle = reflex.think
    hooks.small_talk = society.small_talk
    hooks.midnight = _midnight
    hooks.hourly = _hourly
    hooks.after_tick = _after_tick
    hooks.commands.update(COMMANDS)


def _midnight(tx, rand) -> None:
    for aid in sorted(tx.state["agents"]):
        society.reflect(tx, aid)
    director.midnight(tx, rand)
    if famine.active(tx.state):
        deliberation.request_thinking(tx, "famine")
    population.midnight(tx, rand)


def _hourly(tx, rand) -> None:
    h = int(clock.hour(tx.state["tick"]))
    if h == 7:
        deliberation.request_thinking(tx, "morning")
    if h == 10:
        deliberation.npc_proposals(tx, rand)
    if h in (10, 15):
        deliberation.market_making(tx, rand)
    if 8 <= h <= 20:
        deliberation.fill_bids(tx)
    if h == 19 and society.festival_tonight(tx.state):
        society.run_festival(tx)


def _after_tick(tx, rand) -> None:
    book.expire(tx)
    if any(p["opened"] == tx.state["tick"] - 1 for p in hall.open_proposals(tx.state)):
        deliberation.request_thinking(tx, "vote")
    hall.resolve_due(tx, rand)
    deliberation.cleanup_intents(tx)
    # Families eat together whenever they are both home during the dinner window,
    # not only if they happen to be there on the hour.
    if 18 <= clock.hour(tx.state["tick"]) < 20:
        society.family_dinner(tx)


# --- commands ------------------------------------------------------------------

def _agent(tx, cmd) -> str:
    aid = cmd.get("agent")
    need(isinstance(aid, str) and aid in tx.state["agents"], "居民不存在")
    return aid


def _post(tx, cmd):
    aid = _agent(tx, cmd)
    source = cmd.get("source", "manual")
    need(source in ("manual", "ai"), "挂单来源不正确")
    return book.post(tx, aid, cmd.get("side"), cmd.get("item"), cmd.get("price"), cmd.get("qty"), source=source)


def _cancel_order(tx, cmd):
    book.cancel(tx, _agent(tx, cmd), cmd.get("order"))


def _propose(tx, cmd):
    return hall.propose(tx, _agent(tx, cmd), cmd.get("proposal"))


def _vote(tx, cmd):
    hall.vote(tx, _agent(tx, cmd), cmd.get("proposal"), cmd.get("choice"))


def _approve(tx, cmd):
    twin.approve(tx, _agent(tx, cmd), cmd.get("pending"))


def _reject(tx, cmd):
    twin.reject(tx, _agent(tx, cmd), cmd.get("pending"))


def _undo(tx, cmd):
    return twin.undo(tx, _agent(tx, cmd), cmd.get("entry"))


COMMANDS = {
    "book.post": _post,
    "book.cancel": _cancel_order,
    "propose": _propose,
    "vote": _vote,
    "twin.approve": _approve,
    "twin.reject": _reject,
    "twin.undo": _undo,
    "intent": deliberation.intent,
    "say": deliberation.say,
}
