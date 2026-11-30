"""Run the simulation as its own process: `python -m app.sim` (set TOWN_SIM_MODE=external for the API)."""

from __future__ import annotations

import asyncio
import logging
import signal

from .. import bootstrap
from ..ai.town import TownMind
from ..infra.aio import blocking
from . import store
from .host import SimHost

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


async def main() -> None:
    await blocking(bootstrap.initialize)
    host = SimHost()
    await host.start()

    async def submit(payload: dict) -> None:
        await blocking(store.submit, payload, None)

    host.listeners.append(TownMind(lambda: host.world, submit).on_events)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, lambda: asyncio.ensure_future(host.stop()))
    await host.run()


if __name__ == "__main__":
    asyncio.run(main())
