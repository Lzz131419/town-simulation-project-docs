#!/usr/bin/env python3
"""Serve only the retained MVP1 demo in an isolated temporary directory."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument('--port', type=int, default=18011)
args = parser.parse_args()
with tempfile.TemporaryDirectory(prefix='town-course-demo-') as directory:
    target = Path(directory)
    shutil.copytree(ROOT/'src', target/'src')
    shutil.copytree(ROOT/'docs/fixtures', target/'docs/fixtures')
    for name in ('browser-verification.html', 'browser-verification.mjs'):
        (target/'docs/test').mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT/'docs/test'/name, target/'docs/test'/name)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), partial(SimpleHTTPRequestHandler, directory=directory))
    print(f'MVP1: http://127.0.0.1:{args.port}/src/index.html', flush=True)
    print('Refresh the page to reset in-memory demo data. Ctrl+C stops this server.', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
