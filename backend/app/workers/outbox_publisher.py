"""Publish durable command and task IDs. Redelivery is guarded by database state."""
import time

from ..infra import db_events, delivery
from ..infra.aio import blocking
from ..infra.models import Command, Job
from . import broker


async def run(connection, ready):
    async with connection.channel(publisher_confirms=True, on_return_raises=True) as channel:
        lanes = [(Command, broker.COMMANDS), (Job, broker.JOBS)]
        for _, name in lanes:
            await broker.declare(channel, name)
        ready.add("publisher")
        async with db_events.wakeups(db_events.OUTBOX) as wait:
            checked = 0
            while not channel.is_closed:
                recover = time.monotonic() - checked >= 2
                more = False
                for table, name in lanes:
                    ids = await blocking(delivery.due, table, recover=recover)
                    if ids:
                        for identifier in ids:
                            await broker.publish(channel, name, identifier)
                        await blocking(delivery.confirmed, table, ids)
                        more |= len(ids) == 50
                if recover:
                    checked = time.monotonic()
                if not more:
                    await wait()
    raise ConnectionError("Publisher channel closed")
