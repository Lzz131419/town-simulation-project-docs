"""HTTP + WebSocket integration: a real app, a temporary database, manual ticks."""

from __future__ import annotations

import json
import os
import tempfile

import httpx
import pytest

_tmp = tempfile.mkdtemp(prefix="town-api-")
os.environ.update({
    "TOWN_DATABASE_URL": f"sqlite:///{_tmp}/town.db",
    "TOWN_TICK_SECONDS": "3600",  # tests advance time explicitly
    "TOWN_ALLOW_PRIVATE_MODEL_HOSTS": "true",
    "TOWN_MODEL_MIN_INTERVAL": "0",
    "TOWN_ENCRYPTION_KEY": "Zy0DwQ7l6P7Z8mJxKq1oQd7c6x4sR3mT2bN1vY8wE0A=",
})

from fastapi.testclient import TestClient  # noqa: E402

from app.ai import provider  # noqa: E402
from app.main import app  # noqa: E402
from app.runtime import rt  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(c: TestClient, user: str = "wangjue") -> None:
    r = c.post("/api/auth/login", json={"username": user, "password": user})
    assert r.status_code == 200, r.text


def tick(c: TestClient, n: int = 1) -> None:
    for _ in range(n):
        c.portal.call(lambda: rt.host.step(force_tick=True))
    c.portal.call(rt.mirror.refresh)


def test_login_and_profile(client):
    assert client.get("/api/world").status_code == 401
    assert client.post("/api/auth/login", json={"username": "wangjue", "password": "nope"}).status_code == 401
    login(client)
    me = client.get("/api/me").json()
    assert me["name"] == "王崛"
    assert client.put("/api/me", json={"bio": "爱钓鱼", "goal": "攒钱翻修住宅"}).json()["goal"] == "攒钱翻修住宅"


def test_catalog_map_and_world(client):
    cat = client.get("/api/catalog").json()
    assert "farm" in cat["actions"] and "plaza" in cat["places"] and cat["params"]["levy_pct"]["max"] == 10
    m = client.get("/api/map").json()
    assert m["width"] == 64 and len(m["terrain"]) == 48
    login(client)
    w = client.get("/api/world").json()
    assert len(w["world"]["agents"]) == 12 and w["me"]["contract"]["reserve"] == 20
    assert "quotes" in w["world"]["market"]


def test_commands_go_through_the_inbox(client):
    login(client)
    with client.websocket_connect("/api/ws") as ws:
        hello = json.loads(ws.receive_text())
        assert hello["type"] == "hello" and hello["me"]["id"] == "wangjue"
        tick(client)  # presence command is applied
        w = client.get("/api/world").json()["world"]
        assert w["agents"]["wangjue"]["away"] is False
        if w["agents"]["wangjue"]["sleeping"]:
            client.post("/api/command", json={"type": "wake"})
        r = client.post("/api/command", json={"type": "act", "action": {"type": "fish"}})
        assert r.status_code == 200 and r.json()["status"] == "applied"
        bad = client.post("/api/command", json={"type": "act", "action": {"type": "fly"}})
        assert bad.status_code == 409
        assert client.post("/api/command", json={"type": "tick"}).status_code == 400  # not a player command
        tick(client, 2)
        frame = None
        for _ in range(10):
            msg = json.loads(ws.receive_text())
            if msg["type"] == "frame" and msg["events"]:
                frame = msg
                break
        assert frame and "wangjue" in json.dumps(frame["agents"]) or frame["events"]


def test_market_hall_and_letters(client):
    login(client)
    r = client.post("/api/command", json={"type": "book.post", "side": "bid", "item": "wood", "price": 3, "qty": 2})
    assert r.status_code == 200
    r = client.post("/api/command", json={"type": "propose",
                                          "proposal": {"kind": "param", "param": "levy_pct", "value": 6}})
    assert r.status_code == 200, r.text
    w = client.get("/api/world").json()
    assert w["world"]["proposals"]["items"][-1]["by"] == "wangjue"
    r = client.post("/api/messages", json={"to": "zhangguo", "text": "明早一起去钓鱼？"})
    assert r.status_code == 200
    assert client.post("/api/messages", json={"to": "npc-1", "text": "hi"}).status_code == 404
    login(client, "zhangguo")
    letters = client.get("/api/messages").json()["messages"]
    assert letters[0]["text"] == "明早一起去钓鱼？"


def test_archives_roundtrip(client):
    login(client)
    a = client.post("/api/archives", json={"name": "第一份"}).json()
    assert client.get("/api/archives").json()["archives"][0]["id"] == a["id"]
    assert client.post(f"/api/archives/{a['id']}/restore").json()["ok"]
    assert client.delete(f"/api/archives/{a['id']}").json()["ok"]
    assert client.get(f"/api/archives/{a['id']}").status_code == 404


def test_newspaper_history_report_digest(client):
    login(client)
    w = client.get("/api/world").json()["world"]
    to_midnight = (1440 - w["minute"]) // 10
    tick(client, to_midnight + 1)
    for _ in range(50):
        r = client.get("/api/newspapers/0")
        if r.status_code == 200:
            break
        client.portal.call(lambda: __import__("asyncio").sleep(0.05))
    paper = r.json()
    assert paper["source"] == "template" and paper["articles"] and paper["headline"]
    rng = client.get("/api/history/range").json()
    assert rng["last"] > 0 and len(rng["snapshots"]) >= 2
    old = client.get("/api/history/state", params={"tick": 3}).json()["world"]
    assert old["tick"] <= 3
    assert client.get("/api/report").json()["days"]
    d = client.get("/api/twin/digest").json()
    assert d["story"].startswith("你离开的")
    assert client.get("/api/events", params={"mine": "true"}).json()["events"]
    assert client.get("/api/health/ready").json()["ok"]


def _mock_model(content: dict) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["authorization"] == "Bearer sk-test"
        body = json.loads(request.content)
        assert body["model"] == "demo-model"
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
                                         "usage": {"prompt_tokens": 120, "completion_tokens": 40}})
    return httpx.MockTransport(handler)


def test_model_config_and_ai_plan(client):
    login(client)
    assert client.put("/api/model", json={"base_url": "http://insecure.test/v1", "model": "m", "api_key": "k"}).status_code == 400
    r = client.put("/api/model", json={"base_url": "https://model.test/v1", "model": "demo-model", "api_key": "sk-test"})
    assert r.status_code == 200
    cfg = client.get("/api/model").json()
    assert cfg["configured"] and cfg["model"] == "demo-model" and "sk-test" not in json.dumps(cfg)
    provider.transport = _mock_model({"summary": "先钓鱼再烤鱼，晚上回家", "steps": [{"type": "fish"}, {"type": "grill"}, {"type": "rest"}]})
    try:
        from app.api import commands
        client.portal.call(commands.submit, {"type": "presence", "agent": "wangjue", "away": True}, "wangjue")
        assert client.post("/api/agent/plan", json={"instruction": "多赚点钱"}).status_code == 409  # offline
        with client.websocket_connect("/api/ws") as ws:
            ws.receive_text()
            r = client.post("/api/agent/plan", json={"instruction": "多赚点钱"})
            assert r.status_code == 200, r.text
            assert [s["type"] for s in r.json()["steps"]] == ["fish", "grill", "rest"]
            me = client.get("/api/world").json()["me"]
            assert [s["type"] for s in me["plan"]] == ["fish", "grill", "rest"]
            provider.transport = _mock_model({"summary": "乱来", "steps": [{"type": "steal"}]})
            bad = client.post("/api/agent/plan", json={"instruction": "x"})
            assert bad.status_code == 409 and "不合规" in bad.json()["detail"]
        usage = client.get("/api/model").json()["usage"]
        assert usage["today"] >= 2 and usage["recent"][0]["tokens"] in (0, 160)
    finally:
        provider.transport = None


def test_logout(client):
    login(client)
    assert client.post("/api/auth/logout").json()["ok"]
    assert client.get("/api/me").status_code == 401


def test_log_rebuilds_the_live_world(client):
    from app.sim import store

    tick(client, 3)
    rebuilt, seq = store.load_world()
    assert seq == rt.host.seq
    assert rebuilt == rt.host.world
    assert rt.mirror.world == rt.host.world


def test_town_model_deliberation_becomes_an_intent(client):
    from app.ai.town import TownMind
    from app.infra.config import settings

    settings.town_model_base_url, settings.town_model_key, settings.town_model_name = (
        "https://model.test/v1", "sk-test", "demo-model")
    provider.transport = _mock_model({"summary": "今天多砍些木头，给码头出把力",
                                      "calls": [{"tool": "focus", "args": {"action": "chop", "hours": 6}},
                                                {"tool": "say", "args": {"text": "上山砍柴去！"}}]})
    try:
        from app.api import commands
        mind = TownMind(lambda: rt.host.world, lambda p: commands.submit(p, None, wait=False))
        client.portal.call(mind.deliberate, "npc-2", "morning")
        tick(client)
        npc = rt.mirror.world["agents"]["npc-2"]
        assert npc["intent"]["focus"] == "chop"
        assert npc["thinks"]["n"] == 1
    finally:
        provider.transport = None
        settings.town_model_base_url = settings.town_model_key = settings.town_model_name = ""


def test_http_payloads_match_protocol(client):
    from app import protocol

    login(client)
    w = client.get("/api/world").json()
    protocol.World.model_validate(w["world"])
    protocol.Me.model_validate(w["me"])
    for letter in client.get("/api/messages").json()["messages"]:
        protocol.Letter.model_validate(letter)
    paper = client.get("/api/newspapers/0")
    if paper.status_code == 200:
        protocol.Newspaper.model_validate(paper.json())
    with client.websocket_connect("/api/ws") as ws:
        protocol.Hello.model_validate(json.loads(ws.receive_text()))
        tick(client)
        for _ in range(5):
            msg = json.loads(ws.receive_text())
            if msg["type"] == "frame":
                protocol.Frame.model_validate(msg)
                break


def test_password_change_and_login_throttle(client):
    login(client, "sunxiang")
    assert client.get("/api/me").json()["default_password"] is True
    assert client.post("/api/me/password", json={"old": "nope", "new": "river-mist-2026"}).status_code == 400
    assert client.post("/api/me/password", json={"old": "sunxiang", "new": "sunxiang"}).status_code == 400
    assert client.post("/api/me/password", json={"old": "sunxiang", "new": "river-mist-2026"}).json()["ok"]
    assert client.get("/api/me").json()["default_password"] is False
    for _ in range(8):
        client.post("/api/auth/login", json={"username": "sunxiang", "password": "wrong"})
    assert client.post("/api/auth/login", json={"username": "sunxiang", "password": "river-mist-2026"}).status_code == 429


def test_static_fallback_cannot_escape_dist(tmp_path):
    """The SPA fallback must never serve files outside the built frontend."""
    from app.main import spa_file

    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "assets" / "a.js").write_text("ok")
    (tmp_path / "secret.key").write_text("TOP-SECRET")
    assert spa_file("assets/a.js", dist).name == "a.js"
    for evil in ("../secret.key", "assets/../../secret.key", "%2e%2e/secret.key", "/etc/passwd"):
        assert spa_file(evil, dist) == dist.resolve() / "index.html"


def test_private_events_stay_private(client):
    login(client, "wangjue")
    client.post("/api/command", json={"type": "plan", "steps": [{"type": "farm"}], "summary": "我的私人打算"})
    tick(client)
    login(client, "zhangguo")
    texts = [e["text"] for e in client.get("/api/events?limit=200").json()["events"]]
    assert not any("王崛" in t and "计划" in t for t in texts)
    login(client, "wangjue")
    mine = [e["text"] for e in client.get("/api/events?limit=200").json()["events"]]
    assert any("计划" in t for t in mine)


def test_fast_forward_advances_time_and_logs_done(client):
    login(client)
    before = client.get("/api/world").json()["world"]["tick"]
    r = client.post("/api/command", json={"type": "fast_forward", "days": 1})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "applied"
    after = client.get("/api/world").json()["world"]["tick"]
    assert after == before + 144
    feed = client.get("/api/events", params={"types": "fast_forward.done"}).json()["events"]
    assert any(e["type"] == "fast_forward.done" for e in feed)


def test_fast_forward_rejects_out_of_range_days(client):
    login(client)
    before = client.get("/api/world").json()["world"]["tick"]
    r = client.post("/api/command", json={"type": "fast_forward", "days": 999})
    assert r.status_code == 409
    r = client.post("/api/command", json={"type": "fast_forward", "days": 0})
    assert r.status_code == 409
    assert client.get("/api/world").json()["world"]["tick"] == before


def test_chronicle_lists_notable_events_only(client):
    login(client)
    client.post("/api/command", json={"type": "fast_forward", "days": 1})
    r = client.get("/api/chronicle")
    assert r.status_code == 200
    events = r.json()["events"]
    types = {e["type"] for e in events}
    assert "fast_forward.done" in types
    assert not (types & {"tick", "action.done", "sleep", "say"})


def test_chronicle_skips_rejected_proposals_and_daily_noise(client):
    login(client)
    client.post("/api/command", json={"type": "fast_forward", "days": 2})
    events = client.get("/api/chronicle").json()["events"]
    for e in events:
        assert not (e["type"] == "hall.closed" and "未通过" in e["text"])
        assert e["type"] != "card" or e["data"].get("card") in {
            "drought", "fire", "flood", "festival", "newcomer", "flood_chain", "plague", "snow", "locust"}


def test_god_hand_commands_work(client):
    login(client)
    # Earlier fast-forwards may have drawn a natural disaster card; the god
    # hand clears the stage before staging its own.
    client.post("/api/command", json={"type": "god.clear_disaster"})
    client.post("/api/command", json={"type": "god.end_famine"})
    r = client.post("/api/command", json={"type": "god.disaster", "kind": "locust"})
    assert r.status_code == 200, r.text
    world = client.get("/api/world").json()["world"]
    assert world["director"]["disaster"] and world["director"]["disaster"]["kind"] == "locust"
    client.post("/api/command", json={"type": "god.weather", "weather": "rain"})
    assert client.get("/api/world").json()["world"]["weather"] == "rain"
    client.post("/api/command", json={"type": "god.climate", "year": "bad"})
    world = client.get("/api/world").json()["world"]
    assert world["director"]["climate_year"] == "bad"
    r = client.post("/api/command", json={"type": "god.disaster", "kind": "plague"})
    assert r.status_code == 409  # one chain at a time
    r = client.post("/api/command", json={"type": "god.climate", "year": "worse"})
    assert r.status_code == 409


def test_reset_archives_and_starts_a_new_town(client):
    login(client)
    before_seq = client.get("/api/world").json()["seq"]
    client.post("/api/command", json={"type": "fast_forward", "days": 1})
    r = client.post("/api/command", json={"type": "reset"})
    assert r.status_code == 200, r.text
    body = client.get("/api/world").json()
    assert body["seq"] > before_seq  # seq keeps growing, never backwards
    world = body["world"]
    assert world["tick"] == 0
    assert len(world["agents"]) == 12
    assert set(world["agents"]) == {"wangjue", "zhangguo", "lizhanbo", "sunxiang", "qianjunhao", "yaofuen",
                                    "npc-1", "npc-2", "npc-3", "npc-4", "npc-5", "npc-6"}
    assert client.get("/api/chronicle").json()["events"] == []
    import glob
    import os
    db_path = os.environ["TOWN_DATABASE_URL"].split("///")[1]
    archives = glob.glob(os.path.join(os.path.dirname(db_path), "archive", "*.db"))
    assert archives, "expected an archived database copy"
