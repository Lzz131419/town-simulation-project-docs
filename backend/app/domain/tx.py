"""Event construction and replay.

Rules never mutate the world directly.  They call methods on `Tx`, which
applies each change to the working state *and* records it as an op.  When a
rule calls `tx.emit(...)`, the ops recorded since the previous emit become
that event's `ops`.  Replay (`apply_event`) runs exactly the same op
functions, so a world rebuilt from the log is identical to the live one.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from copy import deepcopy
from typing import Any

from . import inventory as inv
from .errors import RuleError

Path = list  # list of str | int keys


def _parent(state: dict, path: Path):
    node = state
    for key in path[:-1]:
        node = node[key]
    return node, path[-1]


def _get(state: dict, path: Path):
    node = state
    for key in path:
        node = node[key]
    return node


def _own(value: Any) -> Any:
    """Insert a private copy so events never share objects with any world."""
    return deepcopy(value) if isinstance(value, (dict, list)) else value


def op_set(state: dict, path: Path, value: Any) -> None:
    parent, key = _parent(state, path)
    parent[key] = _own(value)


def op_inc(state: dict, path: Path, delta: int) -> None:
    parent, key = _parent(state, path)
    parent[key] = parent.get(key, 0) + delta if isinstance(parent, dict) else parent[key] + delta


def op_push(state: dict, path: Path, value: Any) -> None:
    _get(state, path).append(_own(value))


def op_del(state: dict, path: Path) -> None:
    parent, key = _parent(state, path)
    if isinstance(parent, dict):
        parent.pop(key, None)
    else:
        del parent[key]


def op_trim(state: dict, path: Path, keep: int) -> None:
    """Keep only the last `keep` entries of a list."""
    node = _get(state, path)
    if len(node) > keep:
        del node[: len(node) - keep]


def op_inv_add(state: dict, owner: Path, item: str, qty: int, fresh: int) -> None:
    inv.add(_get(state, owner), item, qty, fresh)


def op_inv_take(state: dict, owner: Path, item: str, qty: int) -> None:
    inv.take(_get(state, owner), item, qty)


def op_inv_take_fresh(state: dict, owner: Path, item: str, qty: int) -> None:
    inv.take_freshest(_get(state, owner), item, qty)


def op_walk(state: dict, agent_id: str, steps: int) -> None:
    agent = state["agents"][agent_id]
    path = agent["path"]
    last = path[steps - 1]
    del path[:steps]
    agent["x"], agent["z"] = last[0], last[1]


def op_decay(state: dict, owner: Path, amount: int) -> None:
    inv.decay(_get(state, owner), amount)


OPS = {
    "set": op_set,
    "inc": op_inc,
    "push": op_push,
    "del": op_del,
    "trim": op_trim,
    "inv+": op_inv_add,
    "inv-": op_inv_take,
    "inv-fresh": op_inv_take_fresh,
    "walk": op_walk,
    "decay": op_decay,
}


def apply_op(state: dict, op: list) -> None:
    OPS[op[0]](state, *op[1:])


def apply_event(state: dict, event: dict) -> None:
    for op in event["ops"]:
        apply_op(state, op)


class Tx:
    """Records state changes as ops and groups them into events."""

    def __init__(self, state: dict) -> None:
        self.state = state
        self.events: list[dict] = []
        self._ops: list[list] = []

    # -- primitive ops --------------------------------------------------------
    def _do(self, *op: Any) -> None:
        op = [_own(part) for part in op]
        apply_op(self.state, op)
        self._ops.append(op)

    def set(self, path: Path, value: Any) -> None:
        self._do("set", list(path), value)

    def inc(self, path: Path, delta: int) -> None:
        if delta:
            self._do("inc", list(path), delta)

    def push(self, path: Path, value: Any) -> None:
        self._do("push", list(path), value)

    def delete(self, path: Path) -> None:
        self._do("del", list(path))

    def trim(self, path: Path, keep: int) -> None:
        if len(_get(self.state, path)) > keep:
            self._do("trim", list(path), keep)

    def walk(self, agent_id: str, steps: int) -> None:
        if steps:
            self._do("walk", agent_id, steps)

    # -- agent helpers --------------------------------------------------------
    def agent_set(self, aid: str, key: str, value: Any) -> None:
        if self.state["agents"][aid].get(key, _MISSING) != value:
            self.set(["agents", aid, key], value)

    def agent_inc(self, aid: str, key: str, delta: int) -> None:
        self.inc(["agents", aid, key], delta)

    def stat(self, aid: str, key: str, delta: int, lo: int = 0, hi: int = 100) -> int:
        """Change a clamped 0-100 stat; returns the actual change."""
        current = self.state["agents"][aid][key]
        target = max(lo, min(hi, current + delta))
        if target != current:
            self.inc(["agents", aid, key], target - current)
        return target - current

    def cash(self, aid: str, delta: int) -> None:
        if self.state["agents"][aid]["cash"] + delta < 0:
            raise RuleError("余额不足")
        self.inc(["agents", aid, "cash"], delta)

    def treasury(self, delta: int) -> None:
        if self.state["treasury"] + delta < 0:
            raise RuleError("公库资金不足")
        self.inc(["treasury"], delta)

    def transfer(self, payer: str | None, payee: str | None, amount: int) -> None:
        """Move cash between agents and/or the treasury (None)."""
        if amount <= 0:
            return
        self.cash(payer, -amount) if payer else self.treasury(-amount)
        self.cash(payee, amount) if payee else self.treasury(amount)

    def give(self, aid: str, item: str, qty: int, fresh: int = 100) -> None:
        if qty:
            self._do("inv+", ["agents", aid, "inventory"], item, qty, fresh)

    def take(self, aid: str, item: str, qty: int) -> list[dict]:
        """Remove least-fresh units first; returns the removed batches."""
        if not qty:
            return []
        owner = self.state["agents"][aid]["inventory"]
        if inv.qty(owner, item) < qty:
            raise RuleError("物资不足")
        batches = inv.peek(owner, item, qty)
        self._do("inv-", ["agents", aid, "inventory"], item, qty)
        return batches

    def take_freshest(self, aid: str, item: str, qty: int) -> None:
        if qty:
            self._do("inv-fresh", ["agents", aid, "inventory"], item, qty)

    def serial(self) -> int:
        """A world-wide increasing id (pending requests, twin log entries)."""
        self.inc(["serial"], 1)
        return self.state["serial"]

    def stock(self, item: str, delta: int) -> None:
        if self.state["market"]["stock"][item] + delta < 0:
            raise RuleError("商行库存不足")
        self.inc(["market", "stock", item], delta)

    def decay(self, aid: str, amount: int) -> None:
        self._do("decay", ["agents", aid, "inventory"], amount)

    # -- savepoints -------------------------------------------------------------
    @contextmanager
    def attempt(self):
        """Run a sub-step; on RuleError restore the state, ops and events exactly.

        Callers must re-read any references into `self.state` after a failure,
        because the restored sub-dicts are new objects.
        """
        snapshot = json.dumps(self.state)
        n_events, ops = len(self.events), list(self._ops)
        try:
            yield
        except RuleError:
            restored = json.loads(snapshot)
            self.state.clear()
            self.state.update(restored)
            del self.events[n_events:]
            self._ops = ops
            raise

    # -- events ---------------------------------------------------------------
    def emit(self, type_: str, actor: str | None, text: str = "", **data: Any) -> dict:
        event = {
            "type": type_,
            "tick": self.state["tick"],
            "actor": actor,
            "text": text,
            "data": data,
            "ops": self._ops,
        }
        self._ops = []
        self.events.append(event)
        return event

    def flush(self, type_: str = "sys") -> None:
        """Attach stray ops (if any) to a silent event so nothing is lost."""
        if self._ops:
            self.emit(type_, None)


class _Missing:
    pass


_MISSING = _Missing()
