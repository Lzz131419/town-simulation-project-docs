"""Insert the command/job and its outbox state atomically. One ID per user action."""

import json
import re
import time
import uuid

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError

from ..domain.errors import RuleError
from . import db_events
from .db import Session
from .models import Command, Job


def payload_text(payload):
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def enqueue(db, model, user_id, payload, request_key=None, *, kind=None):
    if request_key is not None:
        if not user_id or not re.fullmatch(r"[A-Za-z0-9._:-]{1,100}", request_key):
            raise RuleError("请求编号格式不正确", "invalid_request_key")
    if db.get_bind().dialect.name == "postgresql":
        # Sequence allocation alone does not order the commits of concurrent producers.
        db.execute(text("SELECT pg_advisory_xact_lock(:lane)"), {"lane": 1701 if model is Command else 1702})
    if request_key is not None:
        row = db.scalar(select(model).where(model.user_id == user_id, model.request_key == request_key)
                        .with_for_update())
        if row:
            if (model is Job and row.kind != kind) or payload_text(row.payload) != payload_text(payload):
                raise RuleError("该请求编号已用于不同内容，请为新操作生成新编号", "key_conflict")
            row.duplicates += 1
            return row
    if model is Job and kind in ("plan", "test"):
        if db.scalar(select(Job.id).where(Job.user_id == user_id, Job.kind.in_(("plan", "test")),
                                         Job.status.in_(("pending", "running", "submitted"))).limit(1)):
            raise RuleError("已有一个模型请求正在进行")
    row = model(payload=payload, user_id=user_id, request_key=request_key)
    if model is Job:
        row.kind = kind
    db.add(row)
    db.flush()
    db_events.notify(db, db_events.OUTBOX)
    return row


def submit(model, uid, payload, key=None, *, kind=None):
    try:
        with Session.begin() as db:
            return enqueue(db, model, uid, payload, key, kind=kind).id
    except IntegrityError:
        # SQLite tests use the same unique index without PostgreSQL's transaction lock.
        if key is None:
            raise
        with Session.begin() as db:
            return enqueue(db, model, uid, payload, key, kind=kind).id


def due(model, limit=50, *, recover=True):
    now = time.time()
    with Session.begin() as db:
        if model is Job and recover:
            # Do not automatically repeat potentially billable model requests.
            db.execute(update(Job).where(Job.status == "running", Job.lease_until < now)
                       .values(status="failed", error="后台处理已中断，请核对结果后重试", finished=now, token=None))
        return list(db.scalars(select(model.id).where(model.status == "pending", model.next_publish <= now)
                               .order_by(model.id).limit(limit)))


def confirmed(model, ids):
    now = time.time()
    with Session.begin() as db:
        db.execute(update(model).where(model.id.in_(ids)).values(
            published=now, next_publish=now + 30, deliveries=model.deliveries + 1))


def claim_job(job_id):
    with Session.begin() as db:
        job = db.get(Job, job_id, with_for_update=True)
        if not job or job.status != "pending":
            return None
        job.status = "running"
        job.token = uuid.uuid4().hex
        job.attempts += 1
        job.lease_until = time.time() + 100
        return job


def job(job_id):
    with Session() as db:
        return db.get(Job, job_id)


def finish(task, status, result=None, error=None):
    with Session.begin() as db:
        row = db.get(Job, task.id, with_for_update=True)
        if not row or row.token != task.token or row.status != "running":
            return False
        row.token, row.result, row.error = None, result, error
        row.status = status
        row.finished = time.time()
        return True


def active_model_job(uid):
    with Session() as db:
        return db.scalar(select(Job.id).where(Job.user_id == uid, Job.kind.in_(("plan", "test")),
                                             Job.status.in_(("pending", "running", "submitted"))).limit(1))


def cancel_model_job(uid):
    with Session.begin() as db:
        result = db.execute(update(Job).where(Job.user_id == uid, Job.kind.in_(("plan", "test")),
                                              Job.status.in_(("pending", "running"))).values(
            status="cancelled", token=None, error="已取消规划", finished=time.time()))
        return result.rowcount > 0


def submit_plan(task, result, previous_plan):
    """Fence cancellation and produce precisely one plan command in the same transaction."""
    with Session.begin() as db:
        row = db.get(Job, task.id, with_for_update=True)
        if not row or row.token != task.token or row.status != "running":
            return
        command = {"type": "plan", "agent": task.user_id, "steps": result["steps"],
                   "source": "ai", "summary": result["summary"], "_job": task.id, "_expected": previous_plan}
        enqueue(db, Command, task.user_id, command)
        row.status, row.token, row.result = "submitted", None, result
