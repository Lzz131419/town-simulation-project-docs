"""Run the Docker command and job state machines without requiring a live model or broker."""
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.services.ai import provider
from app.api.realtime_service import WorldReadModel
from app.infra import report_cache, db, delivery
from app.infra.config import settings
from app.infra.models import Command, Job, WorkerLease, User
from app.domain import RuleError
from app.runtime import rt
from app.repositories import event_store
from app.workers.command_worker import CommandWorker
from app.workers import task_worker

UID = "wangjue"
BID = {"type": "book.post", "agent": UID, "price": 1, "qty": 5, "side": "bid", "item": "bread"}


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    db.reset_engine()
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{tmp_path}/clean.db")
    monkeypatch.setattr(settings, "amqp_url", "amqp://test.invalid")
    monkeypatch.setattr(settings, "redis_url", "")
    monkeypatch.setattr(settings, "allow_private_model_hosts", True)
    monkeypatch.setattr(settings, "model_min_interval", 0)
    monkeypatch.setattr(settings, "tick_seconds", 3600)
    monkeypatch.setattr(settings, "town_model_base_url", "")
    monkeypatch.setattr(rt, "read_model", WorldReadModel())
    from app.infra.models import Base
    Base.metadata.create_all(db.engine())
    event_store.ensure_world(settings.seed)
    with db.Session.begin() as session:
        session.add(User(id=UID, name="王崛", password_hash="test"))
    yield
    db.reset_engine()


@pytest.mark.asyncio
async def test_durable_command_delivery_and_replay(isolated):
    host = CommandWorker()
    await host.start()
    try:
        cmd = event_store.submit(BID, UID, "intent1")
        assert delivery.due(Command) == [cmd]
        await host.step()
        assert event_store.command(cmd).status == "pending"  # no delivery, no execution
        delivery.confirmed(Command, [cmd])
        assert not delivery.due(Command)
        await host.consume(cmd)
        await host.consume(cmd)
        assert host.world["agents"][UID]["cash"] == 75
        assert event_store.submit(dict(reversed(list(BID.items()))), UID, "intent1") == cmd
        assert event_store.command(cmd).duplicates == 1
        assert event_store.command(cmd).deliveries == 1
        with pytest.raises(RuleError, match="不同内容"):
            event_store.submit(dict(BID, qty=2), UID, "intent1")
        with pytest.raises(RuleError, match="格式"):
            event_store.submit(BID, UID, "wrong id")
        cid = event_store.submit(dict(BID, agent="zhangguo"), "zhangguo", "intent1")
        assert cid != cmd
        await host.consume(cid)
        assert event_store.load_world() == (host.world, host.seq)
        with pytest.raises(RuntimeError, match="租约"):
            event_store.commit([], [], "obsolete")
        assert not event_store.acquire_lease("second")
        with db.Session.begin() as session:
            session.get(WorkerLease, 1).expires = time.time() - 1
        with pytest.raises(RuntimeError, match="租约"):
            event_store.commit([], [], host.owner)
    finally:
        await host.stop()


@pytest.mark.asyncio
async def test_worker_restart_resumes_fast_forward(isolated):
    h = CommandWorker()
    await h.start()
    cid = event_store.submit({"type": "fast_forward", "days": 1}, UID, "forward")
    await h.consume(cid)
    assert event_store.progress() == (144, 1)
    await h.step()
    assert event_store.progress() == (120, 1)
    await h.stop()
    other = CommandWorker()
    await other.start()
    assert other.fast_forward_ticks == 120
    for _ in range(5):
        await other.step()
    assert other.world["tick"] == 144 and event_store.progress() == (0, 0)
    assert event_store.load_world() == (other.world, other.seq)
    with db.Session() as session:
        job = session.scalar(select(Job).where(Job.kind == "paper"))
    await task_worker.consume(job.id)
    assert delivery.job(job.id).status == "done"
    await other.stop()


@pytest.mark.asyncio
async def test_deferred_plan_rechecks_and_rejects_invalid_actions(isolated, monkeypatch):
    from app.services.ai import planner
    h = CommandWorker()
    await h.start()
    await h.consume(event_store.submit({"type": "presence", "agent": UID, "away": False}, UID))
    monkeypatch.setattr(planner, "_endpoint", lambda uid: provider.Endpoint("https://model.test/v1", "fake", "demo"))
    steps = [{"type": "fish"}]

    def respond(request):
        result = {"summary": "自主规划测试", "steps": steps}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

    monkeypatch.setattr(provider, "transport", httpx.MockTransport(respond))

    async def produce(key):
        jid = delivery.submit(Job, UID, {"instruction": "测试"}, key, kind="plan")
        assert delivery.active_model_job(UID) == jid
        with pytest.raises(RuleError, match="正在进行"):
            delivery.submit(Job, UID, {"instruction": "另一项"}, None, kind="plan")
        await task_worker.consume(jid)
        await task_worker.consume(jid)
        return delivery.job(jid)

    task = await produce("a")
    assert task.status == "submitted" and task.attempts == 1
    await h.consume(event_store.pending()[0][0])
    assert delivery.job(task.id).status == "done"
    assert h.world["agents"][UID]["plan"] == steps
    steps[:] = [{"type": "steal"}]
    refused = await produce("b")
    assert refused.status == "rejected" and "不合规" in refused.error
    assert h.world["agents"][UID]["plan"] == [{"type": "fish"}]
    assert not event_store.pending()

    steps[:] = [{"type": "farm"}]
    manual = {"type": "plan", "agent": UID, "steps": [{"type": "rest"}]}
    event_store.submit(manual, UID)
    late = await produce("c")
    await h.consume(event_store.pending()[-1][0])
    assert delivery.job(late.id).status == "rejected"
    assert h.world["agents"][UID]["plan"] == manual["steps"]
    await h.stop()


@pytest.mark.asyncio
async def test_job_cancel_expiry_and_cache(isolated):
    jid = delivery.submit(Job, UID, {}, "id", kind="test")
    attempt = delivery.claim_job(jid)
    assert not delivery.claim_job(jid)
    assert delivery.finish(attempt, "done")
    assert not delivery.due(Job)
    await task_worker.consume(jid)
    assert delivery.job(jid).status == "done"
    assert not delivery.finish(attempt, "failed")
    expired = delivery.submit(Job, UID, {}, None, kind="test")
    claimed = delivery.claim_job(expired)
    with db.Session.begin() as session:
        session.get(Job, expired).lease_until = 0
    delivery.due(Job)
    assert delivery.job(expired).status == "failed"
    assert not delivery.finish(claimed, "done")
    cancelled = delivery.submit(Job, UID, {}, None, kind="plan")
    assert delivery.cancel_model_job(UID)
    await task_worker.consume(cancelled)
    assert delivery.job(cancelled).status == "cancelled"
    assert report_cache.report_days()[1] == "BYPASS"


def test_task_authorization_and_legacy_client(isolated, monkeypatch):
    from app.main import app
    monkeypatch.setattr(settings, "amqp_url", "")
    monkeypatch.setattr(settings, "worker_mode", "embedded")
    # Let the real migration path build a clean database.
    from app.infra.models import Base
    Base.metadata.drop_all(db.engine())
    with TestClient(app) as client:
        assert client.get("/api/jobs/1").status_code == 401
        assert client.post("/api/auth/login", json={"username": UID, "password": UID}).status_code == 200
        res = client.post("/api/command", json=BID)
        assert res.status_code == 200
        assert client.get(f"/api/commands/{res.json()['id']}").json()["status"] == "applied"
        assert client.get("/api/commands/999").status_code == 404
        assert client.get("/api/jobs/999").status_code == 404
        assert client.get("/api/report").headers["X-History-Cache"] == "BYPASS"
        jid = delivery.submit(Job, UID, {}, "auth-test", kind="test")
        assert client.get(f"/api/jobs/{jid}").json()["status"] == "pending"
        assert client.get("/ops").status_code == 404
        assert client.get("/api/ops").status_code == 404
        assert client.post("/api/ops/report").status_code == 404
        assert all("ops" not in path for path in app.openapi()["paths"])


@pytest.mark.asyncio
@pytest.mark.parametrize("start", [1, 11, 23])
async def test_fast_forward_snapshots_replay_inside_a_batch(isolated, start):
    from app.infra.models import Snapshot, EventRow
    from app.domain import replay

    worker = CommandWorker()
    await worker.start()
    try:
        for _ in range(start):
            await worker.step(force_tick=True)
        cid = event_store.submit({"type": "fast_forward", "days": 1}, UID)
        await worker.consume(cid)
        while worker.fast_forward_ticks:
            await worker.step()
            assert event_store.load_world() == (worker.world, worker.seq)
        assert worker.world["tick"] == start + 144
        with db.Session() as session:
            for snap in session.scalars(select(Snapshot).where(Snapshot.seq > 0)):
                assert snap.tick == session.get(EventRow, snap.seq).tick
                assert event_store.state_at_tick(snap.tick)[0] == snap.state
        initial, _ = event_store.load_world(0)
        assert replay(initial, event_store.events_after(0)) == worker.world
    finally:
        await worker.stop()
    fresh = CommandWorker()
    await fresh.start()
    assert (fresh.world, fresh.seq) == (worker.world, worker.seq)
    await fresh.stop()
