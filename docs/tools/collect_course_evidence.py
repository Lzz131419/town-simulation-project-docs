#!/usr/bin/env python3
"""Collect reproducible local checks. Never marks human acceptance as passed."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("--output", required=True, help="new evidence directory; existing logs are not overwritten")
parser.add_argument("--only", nargs="+", help="run only named checks")
args = parser.parse_args()
out = (ROOT / args.output).resolve()
out.mkdir(parents=True, exist_ok=True)
if (out / "checks.json").exists():
    raise SystemExit("Choose a new output directory to preserve earlier evidence")
env = os.environ.copy()
env.update(TOWN_TOWN_MODEL_BASE_URL="", TOWN_TOWN_MODEL_KEY="", TOWN_TOWN_MODEL_NAME="", TOWN_TOWN_MODEL_DAILY_CALLS="40", TOWN_MODEL_DAILY_CALLS="30")
def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
commands = [
    ("legacy", ["npm", "run", "test:legacy"]),
    ("spike", ["node", "--test", "docs/spike/atomic-replay-probe.mjs"]),
    ("backend", ["npm", "run", "test:coverage"]),
    ("types", [".venv/bin/python", "scripts/gen_types.py", "--check"]),
    ("lint", ["npm", "run", "lint"]),
    ("build", ["npm", "run", "build"]),
    ("planner", ["npm", "run", "eval:planner"]),
    ("economy", ["npm", "run", "eval:economy", "--", "--days", "1", "--seeds", "7"]),
    ("migration", [".venv/bin/python", "docs/tools/verify_course_migration.py"]),
]
unknown = set(args.only or []) - {name for name, _ in commands}
if unknown:
    parser.error("Unknown checks: " + ", ".join(sorted(unknown)))
manifest = {"date": dt.datetime.now(dt.timezone.utc).isoformat(), "baseCommit": git("rev-parse", "HEAD"), "branch": git("branch", "--show-current"), "workingTreeChanges": git("status", "--porcelain").splitlines(), "executor": "Codex automated local execution; not human sign-off", "environment": {"platform": platform.platform(), "node": subprocess.check_output(["node", "--version"], text=True).strip(), "python": subprocess.check_output([str(ROOT/".venv/bin/python"), "--version"], text=True).strip()}, "checks": [], "humanReview": "pending", "crossAcceptance": "pending"}
source = {}
for folder in ("src", "tests", "backend", "frontend/src", "frontend/tests", "shared"):
    for p in sorted((ROOT/folder).rglob("*")):
        if p.is_file() and not any(x in p.parts for x in ("__pycache__", ".pytest_cache", ".ruff_cache", ".local")) and p.suffix in (".py", ".mjs", ".ts", ".vue", ".json", ".css"):
            source[str(p.relative_to(ROOT))] = hashlib.sha256(p.read_bytes()).hexdigest()
(out/"source-sha256.json").write_text(json.dumps(source, indent=2)+"\n")
for name, command in commands:
    if args.only and name not in args.only:
        continue
    print("RUN", name, flush=True)
    start = time.monotonic()
    try:
        run = subprocess.run(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=900)
        code, output = run.returncode, run.stdout
    except subprocess.TimeoutExpired as exc:
        code, output = 124, str(exc.stdout or "") + "\nTIMEOUT"
    output = output.replace(str(ROOT), "<repo>").replace(str(Path.home()), "<home>")
    (out/f"{name}.txt").write_text(output)
    manifest["checks"].append({"name": name, "command": command, "exitCode": code, "seconds": round(time.monotonic()-start, 2), "log": f"{name}.txt", "sha256": hashlib.sha256(output.encode()).hexdigest()})
    (out/"checks.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n")
    print("RESULT", name, code, output[-700:], flush=True)
raise SystemExit(int(any(c["exitCode"] for c in manifest["checks"])))
