"""RabbitMQ transport. A single connection multiplexes independent AMQP channels."""
from __future__ import annotations

import asyncio
import logging

import aio_pika
from aio_pika import DeliveryMode, Message

from ..infra.config import settings

COMMANDS = "town.commands"
JOBS = "town.jobs"
log = logging.getLogger("town.rabbitmq")


async def declare(channel, name):
    return await channel.declare_queue(name, durable=True, arguments={"x-queue-type": "quorum"})


async def publish(channel, queue, identifier):
    await channel.default_exchange.publish(
        Message(str(identifier).encode(), message_id=f"{queue}:{identifier}",
                delivery_mode=DeliveryMode.PERSISTENT, content_type="text/plain"),
        routing_key=queue, mandatory=True, timeout=5)


async def consume(connection, name, handler, ready):
    async with connection.channel() as channel:
        await channel.set_qos(prefetch_count=1)
        queue = await declare(channel, name)
        async with queue.iterator() as messages:
            ready.add(name)
            try:
                async for message in messages:
                    if not message.body.isdigit() or len(message.body) > 10:
                        await message.reject(requeue=False)
                        continue
                    try:
                        await handler(int(message.body))
                    except Exception:
                        log.exception("Delivery failed on %s", name)
                        await message.nack(requeue=True)
                        raise
                    await message.ack()
            finally:
                ready.discard(name)
    raise ConnectionError("RabbitMQ consumer closed")


async def serve(command_handler, job_handler, publisher, ready):
    """Recreate all channels after a disconnect. Unacknowledged deliveries can be retried."""
    while True:
        try:
            connection = await aio_pika.connect(settings.amqp_url, timeout=6, heartbeat=20)
            async with connection:
                async with asyncio.TaskGroup() as group:
                    group.create_task(consume(connection, COMMANDS, command_handler, ready))
                    group.create_task(consume(connection, JOBS, job_handler, ready))
                    group.create_task(publisher(connection, ready))
        except Exception as error:
            log.warning("Reconnecting the message broker after %s", type(error).__name__)
        finally:
            ready.clear()
        await asyncio.sleep(2)
