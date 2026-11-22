"""Own one Qdrant at a time to test the failed long path against a short path."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
WS = ROOT.parent
OUT = ROOT / 'checks/qdrant-path01'
EXE = WS / 'tools/l3/qdrant/qdrant.exe'
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))
PORTS = (19433, 19434)

def sha(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()

def save(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def ports_free():
    try:
        for port in PORTS:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', port))
        return True
    except OSError:
        return False

def call(path, body=None):
    request = urllib.request.Request('http://127.0.0.1:19433'+path,
        data=None if body is None else json.dumps(body).encode(),
        headers={'Content-Type':'application/json'}, method=None if body is None else 'PUT')
    try:
        with HTTP.open(request, timeout=15) as response:
            return dict(status=response.status, body=response.read().decode('utf-8'))
    except urllib.error.HTTPError as error:
        return dict(status=error.code, body=error.read().decode('utf-8'))

def main():
    assert not OUT.exists(), 'diagnostic already exists'
    assert ports_free(), 'external ports occupied'
    OUT.mkdir(parents=True)
    helper_path = WS / 'routecache-stage-delivery-20261106/ch15-main/deploy/final/local_stack.py'
    spec = importlib.util.spec_from_file_location('owned_path_diagnostic', helper_path)
    owned = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(owned)
    lock = WS / 'routecache-performance-runtime.lock.json'
    owner = dict(pid=os.getpid(), root=str(OUT), request='Qdrant path diagnostic only; no AIPerf')
    results = []
    with lock.open('x', encoding='utf-8') as handle:
        json.dump(owner, handle)
    try:
        cases = dict(long=ROOT/'perf/campaigns/pathdiag01/runs/C32_ISO_CACHE_t16_s16_ABBA_W2_B/qdrant',
                     short=WS/'rc4030-path01/qdrant')
        for name, directory in cases.items():
            assert not directory.exists(), 'diagnostic storage already exists'
            directory.mkdir(parents=True)
            storage = {}
            for part in ('storage_path','snapshots_path','temp_path'):
                path = directory / part
                path.mkdir()
                storage[part] = str(path)
            storage.update(performance=dict(max_optimization_threads=2, max_search_threads=8),
                           wal=dict(wal_capacity_mb=1, wal_segments_ahead=0))
            config = dict(log_level='WARN', telemetry_disabled=True, storage=storage,
                          service=dict(host='127.0.0.1',http_port=19433,grpc_port=19434,enable_cors=False))
            cfg = OUT / (name+'.json')
            save(cfg, config)
            env = {k:v for k,v in os.environ.items() if not k.upper().startswith('QDRANT__')}
            record = dict(case=name, storage_path=storage['storage_path'],
                          storage_path_characters=len(storage['storage_path']), state='starting')
            started = time.monotonic()
            with (OUT/(name+'.log')).open('xb') as log:
                process = subprocess.Popen([str(EXE),'--config-path',str(cfg),'--disable-telemetry'],
                    cwd=directory, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                    **owned.hidden_console())
                record['pid'] = process.pid
                try:
                    deadline = time.monotonic()+30
                    while True:
                        assert process.poll() is None, 'owned Qdrant exited before ready'
                        try:
                            if call('/healthz')['status']==200:
                                break
                        except OSError:
                            pass
                        if time.monotonic()>deadline:
                            raise TimeoutError('Qdrant readiness')
                        time.sleep(.1)
                    record['create'] = call('/collections/module_ablation_c128_v1',
                        dict(vectors=dict(size=512,distance='Cosine'),
                             optimizers_config=dict(default_segment_number=1), wal_config=dict(wal_capacity_mb=1)))
                    record['state'] = 'observed'
                finally:
                    record['interrupt_helper_exit'] = owned.interrupt_owned_console(process.pid) if process.poll() is None else None
                    try:
                        process.wait(timeout=18)
                        record['forced'] = False
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
                        record['forced'] = True
                    record.update(exit_code=process.returncode, elapsed_seconds=time.monotonic()-started)
                    results.append(record)
                    save(OUT/'receipt.json',dict(binary=str(EXE),binary_sha256=sha(EXE),cases=results,ports_free=ports_free()))
            assert ports_free(), 'owned Qdrant ports did not close'
    finally:
        if lock.exists() and json.loads(lock.read_text(encoding='utf-8')).get('pid')==os.getpid():
            lock.unlink()
    print(json.dumps(dict(cases=results, ports_free=ports_free()),ensure_ascii=False))

if __name__ == '__main__':
    main()
