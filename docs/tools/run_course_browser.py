#!/usr/bin/env python3
"""Isolated legacy + v3 browser checks; never touches the normal town database."""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument('--output', required=True)
parser.add_argument('--channel', default='', help='chrome for installed Chrome, empty for Playwright Chromium')
args = parser.parse_args()
out = (ROOT/args.output).resolve(); out.mkdir(parents=True, exist_ok=True)
if (out/'browser-checks.json').exists():
    raise SystemExit('Choose a new output directory to preserve existing evidence')
for port in (18011, 18111, 15173):
    with socket.socket() as s:
        s.bind(('127.0.0.1', port))
env = os.environ.copy()
env.update(TOWN_TICK_SECONDS='12.5', TOWN_DAY_MINUTES='30', TOWN_STRIDE_SECONDS='0.5', TOWN_SIM_MODE='embedded', TOWN_TOWN_MODEL_BASE_URL='', TOWN_TOWN_MODEL_KEY='', TOWN_TOWN_MODEL_NAME='', TOWN_TOWN_MODEL_DAILY_CALLS='0', TOWN_MODEL_DAILY_CALLS='0', TOWN_COOKIE_SECURE='false', TOWN_E2E_CHANNEL=args.channel, TOWN_E2E_BASE_URL='http://127.0.0.1:15173', TOWN_API_PROXY='http://127.0.0.1:18111', TOWN_COURSE_DEMO_URL='http://127.0.0.1:18011', NO_COLOR='1')
processes=[];handles=[];results=[]
def start(command, name):
    handle=(out/f'{name}.txt').open('w'); handles.append(handle)
    p=subprocess.Popen(command, cwd=ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True); processes.append(p)
def ready(url):
    for _ in range(60):
        if any(p.poll() is not None for p in processes):
            raise RuntimeError('A demo server exited; inspect logs')
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status==200:return
        except OSError:time.sleep(1)
    raise RuntimeError(f'Server not ready: {url}')
def run(command,name):
    print('RUN',name,flush=True)
    with (out/f'{name}.txt').open('w') as log:
        p=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        processes.append(p)
        try:
            p.wait(timeout=900)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGTERM)
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
            log.write('\nTIMEOUT after 900 seconds\n')
            p.returncode=124
    text=(out/f'{name}.txt').read_text().replace(str(ROOT),'<repo>').replace(str(Path.home()),'<home>')
    (out/f'{name}.txt').write_text(text)
    results.append({'name':name,'command':[part.replace(str(ROOT), '<repo>') for part in command],'exitCode':p.returncode})
    print('RESULT',name,p.returncode,text[-1000:],flush=True)
with tempfile.TemporaryDirectory(prefix='town-course-v3-') as directory:
    env['TOWN_DATABASE_URL']='sqlite:///'+str(Path(directory)/'browser.db')
    env['TOWN_VITE_CACHE_DIR']=str(Path(directory)/'vite-cache')
    try:
        start(['python3','docs/tools/serve_mvp1.py'],'legacy-server');ready('http://127.0.0.1:18011/src/index.html')
        run(['node','docs/tools/verify_mvp1_browser.mjs',str(out)],'mvp1-browser')
        start(['.venv/bin/python','-m','uvicorn','app.main:app','--app-dir','backend','--host','127.0.0.1','--port','18111'],'v3-api')
        start(['npm','--prefix','frontend','run','dev','--','--port','15173','--strictPort'],'v3-vite')
        ready('http://127.0.0.1:18111/api/health/live');ready('http://127.0.0.1:15173/')
        run(['npm','run','test:browser','--','--reporter=line'],'v3-browser')
    finally:
        for p in reversed(processes):
            if p.poll() is None:os.killpg(p.pid,signal.SIGTERM)
        for p in processes:
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
        for h in handles:h.close()
        for name in ('legacy-server','v3-api','v3-vite'):
            p=out/f'{name}.txt'
            if p.exists():p.write_text(p.read_text().replace(str(ROOT),'<repo>').replace(str(Path.home()),'<home>').replace(directory,'<temporary-test-directory>'))
        (out/'browser-checks.json').write_text(json.dumps({'checks':results,'channel':args.channel or 'chromium','database':'fresh temporary SQLite; removed after server shutdown','normalSaveTouched':False,'externalModelsEnabled':False,'humanAcceptance':'pending'},ensure_ascii=False,indent=2)+'\n')
raise SystemExit(int(len(results)!=2 or any(r['exitCode'] for r in results)))
