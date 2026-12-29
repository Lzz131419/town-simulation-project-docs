"""Out-of-band newspaper and player AI tasks. No authority to mutate the world."""
import asyncio
import logging
import time

from ..services.ai import provider
from ..services.ai.planner import get_planner
from ..services.ai.town import PAPER_SYSTEM, gather_facts, merge_written, template_paper
from ..infra import delivery
from ..infra.aio import blocking
from ..infra.config import settings
from ..infra.db import Session
from ..infra.models import Job, Newspaper
from ..domain.balance import balance
from ..domain.errors import RuleError
from ..runtime import rt
from ..repositories import event_store

log = logging.getLogger("town.task_worker")


def paper_facts(task):
    tick, day, seq = (task.payload[k] for k in ("tick", "day", "seq"))
    world, _ = event_store.load_world(seq)
    events = event_store.events_between(max(0, tick - balance.time.ticks_per_day), tick)
    return gather_facts(world, events, day)


def save_paper(task, data, source):
    with Session.begin() as db:
        row = db.get(Job, task.id, with_for_update=True)
        if not row or row.status != "running" or row.token != task.token:
            return
        day = task.payload["day"]
        if not db.get(Newspaper, day):
            db.add(Newspaper(day=day, tick=task.payload["tick"], source=source, payload=data))
        row.status, row.token, row.finished = "done", None, time.time()
        row.result = {"day": day, "source": source}


async def run(task):
    if task.kind == "paper":
        facts = await blocking(paper_facts, task)
        paper, source = template_paper(facts), "template"
        endpoint = provider.town_endpoint()
        if endpoint and await blocking(provider.calls_today, None) < settings.town_model_daily_calls:
            try:
                written = await provider.chat(endpoint, PAPER_SYSTEM, facts, purpose="newspaper",
                                              user_id=None, temperature=.9, max_tokens=1200)
                paper, source = merge_written(paper, written), "model"
            except provider.ModelError:
                log.info("Using newspaper template")
        await blocking(save_paper, task, paper, source)
    elif task.kind in ("plan", "test"):
        await rt.read_model.load()
        previous = rt.read_model.world["agents"][task.user_id]["plan"]
        outcome = await get_planner().run(task.user_id, task.payload["instruction"], task.kind, deferred=True)
        if task.kind == "plan":
            await blocking(delivery.submit_plan, task, outcome, previous)
        else:
            await blocking(delivery.finish, task, "done", outcome)
    else:
        raise RuleError("未知任务类型")


async def consume(identifier):
    task = await blocking(delivery.claim_job, identifier)
    if not task:
        return
    try:
        async with asyncio.timeout(70):
            running = asyncio.create_task(run(task))
            try:
                while not running.done():
                    done, _ = await asyncio.wait({running}, timeout=.5)
                    if not done and task.kind in ("plan", "test"):
                        row = await blocking(delivery.job, task.id)
                        if row is None or row.status == "cancelled":
                            return
                await running
            finally:
                if not running.done():
                    running.cancel()
                    await asyncio.gather(running, return_exceptions=True)
    except RuleError as error:
        await blocking(delivery.finish, task, "rejected", None, str(error))
    except (provider.ModelError, TimeoutError) as error:
        # Avoid automatically repeating a potentially billable model call.
        await blocking(delivery.finish, task, "failed", None, str(error) or "任务超时")
    except Exception:
        log.exception("Job %d failed", identifier)
        await blocking(delivery.finish, task, "failed", None, "后台任务中断，原计划保持不变")
