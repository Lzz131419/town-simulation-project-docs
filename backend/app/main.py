"""FastAPI application: API routes, WebSocket delivery, query model and static assets."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import bootstrap
from .services.ai.town import TownMind
from .services import command_service
from .api.realtime_service import WebSocketHub, WorldReadModel
from .api.routes import agent, archives, auth, jobs, realtime, social, world
from .infra import db_events
from .infra.aio import blocking
from .infra.config import ROOT, settings
from .domain.errors import RuleError
from .runtime import rt
from .workers.command_worker import CommandWorker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("town")


async def _follow_log() -> None:
    """Refresh on database commit and reconcile periodically if a signal is lost."""
    async with db_events.wakeups(db_events.EVENTS) as wait:
        while True:
            try:
                while await rt.read_model.refresh():
                    await asyncio.sleep(0)
                await wait()
            except Exception:
                log.exception("Read model refresh failed")
                await asyncio.sleep(1)


async def _reaper() -> None:
    while True:
        await asyncio.sleep(5)
        try:
            await rt.hub.reap()
        except Exception:  # pragma: no cover
            log.exception("reaper failed")


async def start_runtime() -> None:
    await blocking(bootstrap.connect)
    if settings.worker_mode == "embedded":
        rt.command_worker = CommandWorker()
        await rt.command_worker.start()
        mind = TownMind(lambda: rt.command_worker.world, lambda payload: command_service.submit(payload, None, wait=False))
        rt.command_worker.listeners.append(mind.on_events)
        rt.tasks.append(asyncio.create_task(rt.command_worker.run()))
    rt.read_model = WorldReadModel()
    await rt.read_model.load()
    rt.hub = WebSocketHub(rt.read_model)
    rt.read_model.listeners.append(rt.hub.broadcast)
    rt.tasks += [asyncio.create_task(_follow_log()), asyncio.create_task(_reaper())]


async def stop_runtime() -> None:
    if rt.command_worker:
        await rt.command_worker.stop()
    for task in rt.tasks:
        task.cancel()
    await asyncio.gather(*rt.tasks, return_exceptions=True)
    rt.tasks.clear()
    rt.command_worker = rt.read_model = rt.hub = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await start_runtime()
    try:
        yield
    finally:
        await stop_runtime()


app = FastAPI(title="雾河镇 v3", version="3.1.0", lifespan=lifespan)
for module in (auth, world, social, agent, archives, realtime, jobs):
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

    @app.get("/", include_in_schema=False)
    @app.get("/index.html", include_in_schema=False)
    def frontend() -> FileResponse:
        return FileResponse(spa_file("index.html"))
