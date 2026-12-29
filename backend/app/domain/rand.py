"""Counter-based randomness: no mutable RNG state to persist or replay.

A draw is a pure function of (world seed, tick, key, n).  Rules pass a key
that names *what* is being decided ("weather", "leisure:npc-3"), so adding a
new random decision never shifts the sequence of existing ones.
"""

from __future__ import annotations

import hashlib
from typing import Sequence, TypeVar

T = TypeVar("T")


def u64(seed: int, tick: int, key: str, n: int = 0) -> int:
    digest = hashlib.blake2b(f"{seed}:{tick}:{key}:{n}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big")


def unit(seed: int, tick: int, key: str, n: int = 0) -> float:
    """Uniform float in [0, 1)."""
    return u64(seed, tick, key, n) / 2**64


class Rand:
    """Draws for one command; repeated keys get successive independent values."""

    def __init__(self, seed: int, tick: int) -> None:
        self.seed, self.tick = seed, tick
        self._counts: dict[str, int] = {}

    def random(self, key: str) -> float:
        n = self._counts.get(key, 0)
        self._counts[key] = n + 1
        return unit(self.seed, self.tick, key, n)

    def chance(self, key: str, p: float) -> bool:
        return self.random(key) < p

    def choice(self, key: str, options: Sequence[T]) -> T:
        return options[int(self.random(key) * len(options)) % len(options)]

    def weighted(self, key: str, weights: dict[str, float]) -> str:
        items = [(k, w) for k, w in sorted(weights.items()) if w > 0]
        total = sum(w for _, w in items)
        cursor = self.random(key) * total
        for k, w in items:
            cursor -= w
            if cursor < 0:
                return k
        return items[-1][0]
