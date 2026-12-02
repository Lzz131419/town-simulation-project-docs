#!/usr/bin/env python3
"""Rehearse backup/repeated migration against generated course data only."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix='town-course-migration-') as directory:
    source = Path(directory)/'seeded.db'
    env = os.environ.copy()
    env.update(TOWN_DATABASE_URL='sqlite:///'+str(source), PYTHONPATH=str(ROOT/'backend'), TOWN_TOWN_MODEL_BASE_URL='', TOWN_TOWN_MODEL_KEY='', TOWN_TOWN_MODEL_NAME='')
    subprocess.run([sys.executable, '-c', 'from app.bootstrap import initialize; initialize()'], cwd=ROOT, env=env, check=True)
    result = subprocess.run([sys.executable, 'scripts/verify_sqlite_migration.py', '--source', str(source), '--output-dir', directory], cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout.replace(directory,'<temporary-course-migration>'))
    raise SystemExit(result.returncode)
