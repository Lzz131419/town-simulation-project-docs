"""Run from the checkout. Default checks are read-only except for logging in and out.

--isolated starts a unique disposable Compose project for order, retry and queue tests.
Its volumes are removed in finally. No requests are made to a nonlocal service.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def check(value, note):
    if not value:
        raise RuntimeError(note)


def request_until(client, path, predicate, timeout=12):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        reply = client.get(path)
        reply.raise_for_status()
        data = reply.json()
        if predicate(data):
            return data
        time.sleep(.16)
    raise RuntimeError(f"Timeout: {path}")


def verify(full):
    import httpx
    from websockets.sync.client import connect

    people = {"wangjue": "王崛", "lizhanbo": "李展博", "sunxiang": "孙祥", "zhangguo": "张果",
              "qianjunhao": "钱俊昊", "yaofuen": "姚富恩"}

    def login(client, user):
        r = client.post("/api/auth/login", json={"username": user, "password": user})
        r.raise_for_status()
        check(r.json()["name"] == people[user], "组员姓名不匹配")

    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=16, trust_env=False) as c:
        check(c.get("/api/jobs/1").status_code == 401, "任务接口需要登录")
        check(c.get("/ops").status_code == 404 and c.get("/api/ops").status_code == 404,
              "退役页面或接口仍在提供服务")
        for uid in people:
            login(c, uid)
            c.post("/api/auth/logout").raise_for_status()
        login(c, "wangjue")
        residents = c.get("/api/world").json()["world"]["agents"]
        check({k: v["name"] for k, v in residents.items() if v["kind"] == "player"} == people, "组员不匹配")
        npcs = sum(v["kind"] == "npc" for v in residents.values())
        check(npcs >= 6, "初始化 NPC 数量不足")
        print("登录与居民核对通过", list(people.values()), "NPC", npcs)
        from app.infra.db import engine
        health = request_until(c, "/api/health/ready", lambda d: d["ok"] and d["worker"]["running"])
        check(engine().dialect.name == "postgresql" and health["worker"]["mode"] == "external",
              "需要独立 Worker 和 PostgreSQL")
        print("PostgreSQL 与独立 Worker 已就绪，事件序号", health["seq"])
        versions = [c.get("/api/report").headers.get("X-History-Cache") for _ in range(3)]
        check("HIT" in versions, "未命中 Redis 报表缓存")
        print("Redis", versions)
        if not full:
            c.post("/api/auth/logout").raise_for_status()
            return

        def send_many(path, payload, key, n=10):
            with ThreadPoolExecutor(max_workers=n) as pool:
                calls = [pool.submit(c.post, path, json=payload, headers={"Idempotency-Key": key}) for _ in range(n)]
                return [f.result() for f in calls]

        cookies = {"Cookie": "; ".join(f"{n}={v}" for n, v in c.cookies.items())}
        with connect("ws://127.0.0.1:8000/api/ws", additional_headers=cookies, proxy=None) as ws:
            check(json.loads(ws.recv(timeout=8))["type"] == "hello", "未收到初始世界")
            world = request_until(c, "/api/world", lambda d: not d["world"]["agents"]["wangjue"]["away"])
            before = world["world"]["agents"]["wangjue"]["cash"]
            payload = {"type": "book.post", "side": "bid", "price": 1, "qty": 5, "item": "bread"}
            key = uuid.uuid4().hex
            group = send_many("/api/command", payload, key)
            check(all(x.status_code == 200 for x in group), "挂单未成功")
            check(len({x.json()["id"] for x in group}) == 1, "同一请求产生多条命令")
            response = group[0].json()
            cid, oid = response["id"], response["result"]["id"]
            check(c.get(f"/api/commands/{cid}").json()["duplicates"] == 9, "请求去重数量不符")
            for _ in range(40):
                f = json.loads(ws.recv(timeout=8))
                if f["type"] == "frame" and f["seq"] >= response["seq"]:
                    check(f["agents"]["wangjue"]["cash"] == before - 5, "实时余额不正确")
                    break
            else:
                raise RuntimeError("未接收到挂单推送")
            check(send_many("/api/command", dict(payload, qty=4), key, 1)[0].status_code == 409, "同键冲突未拒绝")
            cancel = {"type": "book.cancel", "order": oid}
            with ThreadPoolExecutor(max_workers=2) as pool:
                calls = [pool.submit(c.post, "/api/command", json=cancel) for _ in range(2)]
                check(sorted(f.result().status_code for f in calls) == [200, 409], "撤单只应退款一次")
            repeat = send_many("/api/command", payload, key, 1)[0]
            check(repeat.json()["id"] == cid, "撤单后的网络重试不应再创建订单")
            after = c.get("/api/world").json()["world"]["agents"]["wangjue"]["cash"]
            check(after == before, "退款金额不匹配")
            print(f"10 个并发请求 → 一笔订单，余额 {before} → {before-5} → {after}，WS 推送与退款一致")
            check(c.get("/api/model").json()["configured"] is False, "隔离环境不应有真实模型")
            # Exercise the task queue with an offline fixture; never call a real provider.
            jobs = send_many("/api/agent/plan?background=true", {"instruction": "测试未配置模型时的拒绝路径"},
                             uuid.uuid4().hex)
            check(all(r.status_code == 200 for r in jobs), "后台任务接口请求失败")
            ids = {r.json()["job_id"] for r in jobs}
            check(len(ids) == 1, "后台任务重复入队")
            jid = ids.pop()
            finished = request_until(c, f"/api/jobs/{jid}", lambda d: d["status"] == "rejected")
            check(finished["attempts"] == 1 and finished["duplicates"] == 9, "任务幂等验证失败")
            check("模型连接" in finished["error"], "未配置模型时没有拒绝")
            print("后台队列去重 9 次，消费 1 次，未配置模型时已拒绝")
        c.post("/api/auth/logout").raise_for_status()
        login(c, "lizhanbo")
        check(c.get(f"/api/commands/{cid}").status_code == 404, "命令结果跨用户可见")
        check(c.get(f"/api/jobs/{jid}").status_code == 404, "任务结果跨用户可见")
        c.post("/api/auth/logout").raise_for_status()
        print("结果隔离检查通过")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated", action="store_true")
    opts = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    cmd = ["docker", "compose"]
    env = os.environ.copy()
    if opts.isolated:
        cmd += ["-p", "town-check-" + uuid.uuid4().hex[:10]]
        env.update(TOWN_HTTP_PORT="0", TOWN_TICK_SECONDS="3600", TOWN_TOWN_MODEL_BASE_URL="",
                   TOWN_TOWN_MODEL_NAME="", TOWN_TOWN_MODEL_KEY="")

    def run(*args, **kwargs):
        subprocess.run([*cmd, *args], cwd=root, env=env, check=True, **kwargs)
    try:
        if opts.isolated:
            run("up", "-d", "--build", "--wait", "--wait-timeout", "180")
        run("exec", "-T", "api", "python", "-u", "-", "full" if opts.isolated else "read",
            input=Path(__file__).read_bytes())
    finally:
        if opts.isolated:
            run("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    if sys.argv[0] == "-":
        verify(sys.argv[1] == "full")
    else:
        main()
