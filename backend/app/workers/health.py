"""Docker liveness probes. The worker records only a local readiness timestamp."""
import asyncio
import json
from pathlib import Path
import sys
import time
from urllib.request import urlopen

READY_FILE = Path("/tmp/worker.ready")


async def heartbeat(ready):
    try:
        while True:
            if ready():
                READY_FILE.touch()
            else:
                READY_FILE.unlink(missing_ok=True)
            await asyncio.sleep(3)
    finally:
        READY_FILE.unlink(missing_ok=True)


def healthy(role):
    if role == "api":
        with urlopen("http://127.0.0.1:8000/api/health/ready", timeout=3) as response:
            return json.load(response)["ok"]
    try:
        return time.time() - READY_FILE.stat().st_mtime < 15
    except OSError:
        return False


if __name__ == "__main__":
    sys.exit(0 if healthy(sys.argv[1]) else 1)
