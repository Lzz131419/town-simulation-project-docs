"""PostgreSQL commit notifications reduce idle polling. SQL rows remain authoritative."""
import asyncio
import logging
from contextlib import asynccontextmanager

import psycopg
from sqlalchemy import text

from .config import settings

OUTBOX = "town_outbox_ready"
EVENTS = "town_events_committed"
log = logging.getLogger("town.db_events")


def notify(session, topic):
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("select pg_notify(:topic, '')"), {"topic": topic})


@asynccontextmanager
async def wakeups(topic):
    """Coalesce bursts and still recover missed notifications or broker downtime."""
    event = asyncio.Event()
    connected = False

    async def listen():
        nonlocal connected
        dsn = settings.database_url.replace("postgresql+psycopg://", "postgresql://", 1)
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(dsn, autocommit=True, connect_timeout=4) as conn:
                    await conn.execute(psycopg.sql.SQL("LISTEN {}").format(psycopg.sql.Identifier(topic)))
                    connected = True
                    event.set()
                    async for _ in conn.notifies():
                        event.set()
            except (OSError, psycopg.Error) as error:
                log.warning("Notification channel %s reconnecting (%s)", topic, type(error).__name__)
            finally:
                connected = False
            await asyncio.sleep(2)

    async def wait():
        try:
            await asyncio.wait_for(event.wait(), timeout=2 if connected else .15)
        except TimeoutError:
            pass
        event.clear()

    listener = asyncio.create_task(listen()) if settings.database_url.startswith("postgresql") else None
    try:
        yield wait
    finally:
        if listener:
            listener.cancel()
            await asyncio.gather(listener, return_exceptions=True)
