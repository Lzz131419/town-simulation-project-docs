#!/usr/bin/env python3
"""Start this project's backend and frontend; never kill other listeners.

    python3 scripts/dev.py            # simulation embedded in the API process
    python3 scripts/dev.py --split    # separate simulation process + 2 API workers
"""

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
split = "--split" in sys.argv
for port in (8000, 5173, 8765):
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            sys.exit(f"端口 {port} 已被占用。请先关闭本项目的旧进程，或直接使用已经在运行的页面。")
python = ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
if not python.exists() or not (ROOT / "frontend" / "node_modules").exists():
    sys.exit("请先运行 npm run setup")
children: list[subprocess.Popen] = []


def reap() -> None:
    for p in children:
        if p.poll() is None:
            p.terminate()
    for p in children:
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()


def stop(*_):
    reap()
    raise SystemExit(0)


signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)
try:
    if split:
        env = {**os.environ, "TOWN_SIM_MODE": "external"}
        children.append(subprocess.Popen([str(python), "-m", "app.sim"], cwd=ROOT / "backend", env=env))
        children.append(subprocess.Popen(
            [str(python), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--workers", "2"],
            cwd=ROOT / "backend", env=env))
    else:
        children.append(subprocess.Popen([str(python), "run.py"], cwd=ROOT / "backend"))
    npm = "npm.cmd" if os.name == "nt" else "npm"
    children.append(subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "frontend"))
    print("\n雾河镇：http://127.0.0.1:5173\n接口文档：http://127.0.0.1:8000/docs\n按 Ctrl+C 关闭。", flush=True)
    while all(p.poll() is None for p in children):
        time.sleep(0.5)
except SystemExit:
    raise
finally:
    reap()
