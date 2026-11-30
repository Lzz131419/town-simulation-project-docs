#!/usr/bin/env python3
"""Write backend/config/balance.json with every tunable number and its current value."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.kernel.balance import CONFIG, Balance, load  # noqa: E402

current = load() if CONFIG.exists() else Balance()
CONFIG.parent.mkdir(parents=True, exist_ok=True)
CONFIG.write_text(json.dumps(current.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n")
print(f"wrote {CONFIG.relative_to(ROOT)}")
