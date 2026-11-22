from pathlib import Path
import hashlib
import json
import os
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output'
LOCK = ROOT.parents[1] / 'routecache-performance-runtime.lock.json'
RECEIPT = OUT / 'l3-complete-v2-validation.json'
owner = {'pid': os.getpid(), 'root': str(OUT), 'created_unix': time.time(),
         'request': 'l3 complete v2 narrow/full Go validation, build and structure; no running services'}
with LOCK.open('x', encoding='utf-8') as f:
    json.dump(owner, f)
data = json.loads(RECEIPT.read_text('utf-8')) if RECEIPT.exists() else {'checks': [], 'leases': []}
lease = dict(owner, released_unix=None)
data['leases'].append(lease)

def save():
    RECEIPT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

def check(name, cmd):
    log = OUT / (name+'.log')
    serial = 2
    while log.exists():
        log = OUT / (name+'-'+str(serial)+'.log')
        serial += 1
    started = time.time()
    print(json.dumps({'check': name, 'start_unix': started}), flush=True)
    with log.open('xb') as f:
        p = subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, timeout=420)
    ended = time.time()
    data['checks'].append({'command':cmd, 'started_unix':started, 'ended_unix':ended,
                           'seconds':ended-started, 'exit_code':p.returncode,
                           'log':str(log.relative_to(ROOT))})
    save()
    print(json.dumps({'check':name, 'exit_code':p.returncode, 'seconds':ended-started}), flush=True)
    if p.returncode:
        raise RuntimeError(name+' failed; original log preserved')

try:
    save()
    print(json.dumps({'lease':owner}), flush=True)
    check('v2-narrow', ['go','test','./internal/config','./internal/cache','./internal/api','-run','CompleteLookup','-count=1','-timeout','3m'])
    check('v2-all', ['go','test','./...','-count=1','-timeout','5m'])
    check('v2-build-all', ['go','build','./...'])
    check('v2-build-candidate', ['go','build','-trimpath','-o','bin/gateway-l3-complete-v2.exe','./cmd/gateway'])
    check('v2-structure', ['go','run','./tools/structurecheck','-root',str(ROOT)])
    check('v2-diff-check', ['git','diff','--check'])
    data['binary_sha256'] = hashlib.sha256((ROOT/'bin/gateway-l3-complete-v2.exe').read_bytes()).hexdigest()
    data['status'] = 'PASS'
except BaseException as exc:
    data['status'] = 'FAILED'
    data['error'] = str(exc)
    raise
finally:
    lease['released_unix'] = time.time()
    save()
    if LOCK.exists() and json.loads(LOCK.read_text('utf-8-sig')) == owner:
        LOCK.unlink()
    print(json.dumps({'status':data.get('status'), 'released_unix':lease['released_unix']}), flush=True)
