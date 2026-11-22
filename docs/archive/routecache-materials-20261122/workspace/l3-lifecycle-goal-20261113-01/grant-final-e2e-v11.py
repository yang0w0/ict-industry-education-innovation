"""Issue one exact E2E ticket only after actual global process/port checks."""
import json
from pathlib import Path
import socket
import time
import psutil
import benchlib as b

r=b.ROOT
v=r.parent/'routecache-parallel-20261113/e2e/versions/final-minimal-v11-05'
b.require_no_parallel_jobs()
assert b.a.read(r/'performance-window.json')['state']=='RELEASED'
assert b.a.read(r.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json')['state']=='RELEASED'
busy=[]
for p in psutil.process_iter():
    try:
        if p.name().lower() in {'go.exe','compile.exe','link.exe','gateway.exe','qdrant.exe','llama-server.exe','cache.test.exe','mock-backend.exe'}:
            busy.append(dict(pid=p.pid,name=p.name(),cwd=p.cwd()))
    except psutil.NoSuchProcess: pass
assert not busy,json.dumps(busy,ensure_ascii=True)
template=v/'CACHE-TICKET-TEMPLATE.json'
assert b.a.sha(template)=='d48baa9f60f51a9abd72ccc300f64ea1f1cb9a9f4cad1be4f0df05eeda92d3f1'
x=b.a.read(template)
assert b.a.sha(Path(x['request_path']))==x['request_sha256']=='a1212c47d07b3674dd3cea237d1406f2d238a217e2adfbd09d4bcb4382762fc3'
mapping=b.a.read(v/'FILES-SHA256.json')
assert b.a.sha(v/'FILES-SHA256.json')==x['source_manifest_sha256']
assert mapping==b.a.read(r.parent/'routecache-origin-routing-goal-20261113-01/handoff/qualified-minimal-v11-01/FILES-SHA256.json')
assert all(b.a.sha(v/'source'/n)==h for n,h in mapping.items())
assert all(b.a.sha(v/'bin'/n)==h for n,h in x['binaries'].items())
for port in [48090,9001,9002,9003]:
    with socket.socket() as s:s.bind(('127.0.0.1',port))
now=time.time()
x.update(state='GRANTED',not_before_unix=now,expires_unix=now+1800,expected_seconds=600,max_seconds=1500,
    return_rule='One original run-all only; no separate build/race/performance/replay24. Actual4service closure, Go/test terminal, source/binary/ports post audit and failures retained before return.')
ticket=r/'analysis/window-e2e-final-minimal-v11-01.json'
b.save(ticket,x)
state=dict(state='GRANTED',owner='e2e-final-minimal-v11',grant=str(ticket),grant_sha256=b.a.sha(ticket),timestamp_unix=now,
    rule='Root no Go/native/heavy until actual E2E return; text only.')
(r/'delegated-window.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
print(json.dumps(dict(grant=str(ticket),sha256=b.a.sha(ticket)),ensure_ascii=True))
