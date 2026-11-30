"""FastAPI application: API routes, realtime hub, embedded simulation, built frontend."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import bootstrap
from .ai.town import TownMind
from .api import commands
from .api.live import Hub, WorldMirror
from .api.routes import agent, archives, auth, realtime, social, world
from .infra.aio import blocking
from .infra.config import ROOT, settings
from .kernel.errors import RuleError
from .runtime import rt
from .sim.host import SimHost

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("town")


async def _follow_log() -> None:
    """Mirror the event log and push frames to connected players."""
    while True:
        try:
            events = await rt.mirror.refresh()
            await asyncio.sleep(0.05 if events else 0.1)
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover
            log.exception("mirror refresh failed")
            await asyncio.sleep(1)


async def _reaper() -> None:
    while True:
        await asyncio.sleep(5)
        try:
            await rt.hub.reap()
        except Exception:  # pragma: no cover
            log.exception("reaper failed")


async def start_runtime() -> None:
    await blocking(bootstrap.initialize)
    if settings.sim_mode == "embedded":
        rt.host = SimHost()
        await rt.host.start()
        mind = TownMind(lambda: rt.host.world, lambda payload: commands.submit(payload, None, wait=False))
        rt.host.listeners.append(mind.on_events)
        rt.tasks.append(asyncio.create_task(rt.host.run()))
    rt.mirror = WorldMirror()
    await rt.mirror.load()
    rt.hub = Hub(rt.mirror)
    rt.mirror.listeners.append(rt.hub.broadcast)
    rt.tasks += [asyncio.create_task(_follow_log()), asyncio.create_task(_reaper())]


async def stop_runtime() -> None:
    if rt.host:
        await rt.host.stop()
    for task in rt.tasks:
        task.cancel()
    await asyncio.gather(*rt.tasks, return_exceptions=True)
    rt.tasks.clear()
    rt.host = rt.mirror = rt.hub = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await start_runtime()
    try:
        yield
    finally:
        await stop_runtime()


app = FastAPI(title="雾河镇 v3", version="3.0.0", lifespan=lifespan)
for module in (auth, world, social, agent, archives, realtime):
    app.include_router(module.router)


@app.exception_handler(RuleError)
async def rule_error(_request: Request, error: RuleError) -> JSONResponse:
    return JSONResponse({"detail": str(error), "code": error.code}, status_code=409)


DIST = ROOT / "frontend" / "dist"


def spa_file(path: str, dist=None):
    """File to serve for a frontend path; never anything outside the built frontend."""
    root = (dist or DIST).resolve()
    target = (root / path).resolve()
    if path and target.is_file() and target.is_relative_to(root):
        return target
    return root / "index.html"


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(404)
        return FileResponse(spa_file(path))
