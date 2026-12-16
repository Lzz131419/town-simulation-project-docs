#!/usr/bin/env python3
"""First-time setup: Python virtualenv, frontend packages, database and demo accounts."""

import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)

if sys.version_info < (3, 12):
    sys.exit("需要 Python 3.12 或更高版本（当前 %d.%d）" % sys.version_info[:2])

if not Path(".venv").exists():
    venv.create(".venv", with_pip=True)
env = os.environ.copy()
if os.name == "nt" and not (ROOT / ".venv" / "bin" / "python.exe").exists():
    # npm scripts call `.venv/bin/python`; on Windows the real interpreter
    # lives in Scripts/, so drop a small copy for them.
    import shutil
    (ROOT / ".venv" / "bin").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / ".venv" / "Scripts" / "python.exe", ROOT / ".venv" / "bin" / "python.exe")
if sys.platform == "darwin" and Path("/etc/ssl/cert.pem").exists():
    env.setdefault("PIP_CERT", "/etc/ssl/cert.pem")
python = str(ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python"))
subprocess.run([python, "-m", "pip", "install", "-q", "-r", "backend/requirements.lock"], check=True, env=env)
# A clean install also replaces packages left over from older versions of the frontend.
subprocess.run(["npm", "ci", "--prefix", "frontend"], check=True)
subprocess.run([python, "-c", "from app.bootstrap import initialize; initialize()"], check=True, cwd=ROOT / "backend")
print("本地环境已就绪：运行 npm start，然后打开 http://127.0.0.1:5173 。六个演示账号的初始密码与用户名相同。")
