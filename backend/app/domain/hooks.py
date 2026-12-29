"""Extension points filled in by higher layers (minds, society).

The kernel calls these at fixed moments.  Implementations must be
deterministic functions of the world and the provided `Rand`; they may only
change the world through `Tx`.  `engine.py` installs the real implementations,
so every process that runs the kernel uses the same behaviour.
"""

from __future__ import annotations

from typing import Callable

SMALL_TALK = ("今天河上的雾真好看。", "有空一起去河边走走吧。", "希望明天也是个好天气。", "集市上的菜又涨价了。")


class Hooks:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.small_talk: Callable = _small_talk
        self.idle: Callable = _idle
        self.midnight: Callable = _noop
        self.hourly: Callable = _noop
        self.after_tick: Callable = _noop
        self.commands: dict[str, Callable] = {}


def _noop(*_args, **_kwargs) -> None:
    return None


def _small_talk(tx, aid: str, oid: str) -> str:
    return SMALL_TALK[(tx.state["tick"] + len(aid) + len(oid)) % len(SMALL_TALK)]


def _idle(tx, rand, aid: str) -> None:
    """Minimal behaviour: run the next plan step, otherwise wait."""
    from .rules import plans

    plans.run_next(tx, aid)


hooks = Hooks()
