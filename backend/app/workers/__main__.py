"""One worker process, one publisher and two independent queue consumers."""
import asyncio
import logging
import signal

from .. import bootstrap
from ..services.ai.town import TownMind
from ..api.realtime_service import WorldReadModel
from ..infra.aio import blocking
from ..repositories import event_store
from ..runtime import rt
from . import broker, health, outbox_publisher, task_worker
from .command_worker import CommandWorker


async def main():
    health.READY_FILE.unlink(missing_ok=True)
    await blocking(bootstrap.initialize)
    worker = CommandWorker()
    await worker.start()
    rt.read_model = WorldReadModel()  # Private input snapshot for personal AI planning.
    ready = set()

    async def submit(payload):
        await blocking(event_store.submit, payload, None)

    mind = TownMind(lambda: worker.world, submit)
    worker.listeners.append(mind.on_events)
    stopping = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stopping.set)
    tasks = [
        asyncio.create_task(worker.run()),
        asyncio.create_task(broker.serve(worker.consume, task_worker.consume, outbox_publisher.run, ready)),
        asyncio.create_task(health.heartbeat(lambda: worker.running and len(ready) == 3)),
        asyncio.create_task(stopping.wait()),
    ]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
        if not stopping.is_set():
            raise RuntimeError("Worker stopped unexpectedly")
    finally:
        pending = tasks + list(mind.tasks)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        await worker.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("aio_pika").setLevel(logging.WARNING)
    logging.getLogger("aiormq").setLevel(logging.WARNING)
    asyncio.run(main())
