"""Run blocking database work off the event loop."""

from __future__ import annotations

import asyncio
import functools
from typing import Callable, TypeVar

T = TypeVar("T")


async def blocking(fn: Callable[..., T], *args, **kwargs) -> T:
    return await asyncio.to_thread(functools.partial(fn, *args, **kwargs))
