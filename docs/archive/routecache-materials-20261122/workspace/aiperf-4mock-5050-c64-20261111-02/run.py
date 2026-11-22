"""Owned loopback four-Mock comparison. This is not a GPU performance test."""
import importlib.util
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import hashlib
import psutil

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent/'routecache-final-engineering-20261106'
ASSETS = OUT.parent/'tools/l3'
ENVROOT = OUT.parent/'aiperf-mock-c200-60s-20261103-002925-0bb14c'
MODEL = 'Qwen3.8-27B'
PORTS = [19101,19102,19103,19104]
spec = importlib.util.spec_from_file_location('owned', ROOT/'deploy/final/local_stack.py')
owned = importlib.util.module_from_spec(spec); spec.loader.exec_module(owned)
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))
PROCESSES, LOGS, CLOSED = [], [], []
ENV = {key:value for key,value in os.environ.items() if not key.upper().startswith(('QDRANT__','LLAMA_ARG_'))}
(OUT/'temp').mkdir(exist_ok=True)
ENV.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8', NO_PROXY='127.0.0.1,localhost', no_proxy='127.0.0.1,localhost',
           TEMP=str(OUT/'temp'), TMP=str(OUT/'temp'), GOMAXPROCS='4', RUN_MODE='development',
           HF_HUB_OFFLINE='1', TOKENIZERS_PARALLELISM='false', TIKTOKEN_CACHE_DIR=str(ENVROOT/'tiktoken-cache'),
           AIPERF_HTTP_CONNECTION_LIMIT='128', AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD='24',
           AIPERF_DATASET_MMAP_CACHE_ENABLED='false', AIPERF_DATASET_MMAP_BASE_PATH=str(OUT/'mmap'))

def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def request(port, path, data=None, method=None, key=None, timeout=10):
    headers = {'Content-Type':'application/json'}
    if key: headers['Authorization']='Bearer '+key
    raw = None if data is None else json.dumps(data, ensure_ascii=False).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', raw, headers, method=method)
    with HTTP.open(req, timeout=timeout) as response:
        data = response.read()
        return response.status, dict(response.headers), data

def get(port, path, **kwargs):
    _, _, data = request(port, path, **kwargs)
    try: return json.loads(data)
    except ValueError: return data.decode('utf-8')

def start(role, args, folder):
    log=(folder/(role+'.log')).open('xb'); LOGS.append(log)
    proc=subprocess.Popen([str(x) for x in args], cwd=folder, env=ENV, stdin=subprocess.DEVNULL,
        stdout=log, stderr=subprocess.STDOUT, **owned.hidden_console())
    record=dict(role=role,pid=proc.pid,command=[str(x) for x in args])
    PROCESSES.append((proc,record)); save(OUT/'processes.json',[r for _,r in PROCESSES])
    return proc

def stop(proc):
    record=next(r for p,r in PROCESSES if p is proc)
    if record.get('closed'): return
    result=dict(role=record['role'],pid=proc.pid,forced=False)
    if proc.poll() is None:
        result['interrupt_helper_exit']=owned.interrupt_owned_console(proc.pid)
        try: proc.wait(timeout=18)
        except subprocess.TimeoutExpired:
            descendants=psutil.Process(proc.pid).children(recursive=True)
            for child in descendants:
                try: child.kill()
                except psutil.NoSuchProcess: pass
            proc.kill();proc.wait(timeout=5);result['forced']=True
    result['exit_code']=proc.returncode
    record['closed']=True;CLOSED.append(result);save(OUT/'closed.json',CLOSED)

def ready(port,path,proc,seconds=120):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        if proc.poll() is not None: raise RuntimeError(f'owned service exited: {proc.pid} {proc.returncode}')
        try: return get(port,path,timeout=2)
        except (OSError,ValueError): time.sleep(.2)
    raise TimeoutError(f'not ready :{port}{path}')

def verify_assets():
    manifest=json.loads((ROOT/'deploy/final/assets.json').read_text())
    result={}
    for name,item in manifest['assets'].items():
        relative=item['path'].replace('llamacpp/','llamacpp-cuda/')
        path=ASSETS/relative
        actual=sha(path);assert actual==item['sha256'],name
        result[name]=dict(path=str(path),sha256=actual)
    for relative,expected in manifest['llama_dll_sha256'].items():
        assert sha(ASSETS/relative.replace('llamacpp/','llamacpp-cuda/'))==expected,relative
    save(OUT/'asset-validation.json',result)

def start_dependencies():
    folder=OUT/'dependencies-v2';folder.mkdir()
    cfg=dict(log_level='WARN',telemetry_disabled=True,
        service=dict(host='127.0.0.1',http_port=16333,grpc_port=16334,enable_cors=False),
        storage=dict(performance=dict(max_optimization_threads=2,max_search_threads=8),wal=dict(wal_capacity_mb=1,wal_segments_ahead=0)))
    for name in ('storage_path','snapshots_path','temp_path'):
        directory=folder/name;directory.mkdir();cfg['storage'][name]=str(directory)
    save(folder/'qdrant.yaml',cfg)
    q=start('qdrant',[ASSETS/'qdrant/qdrant.exe','--config-path',folder/'qdrant.yaml','--disable-telemetry'],folder)
    ready(16333,'/healthz',q)
    for role,port,model,flags in [('embedding',18181,'bge-small-zh-v1.5-f16.gguf',['--embedding','-c','2048','-np','8']),
                                 ('reranker',18182,'bge-reranker-base-q4_k_m.gguf',['--reranking','-c','1024','-np','4'])]:
        p=start(role,[ASSETS/'llamacpp-cuda/llama-server.exe','-m',ASSETS/'models'/model,'--host','127.0.0.1',
            '--port',port,'--no-webui','-t','4','-ngl','0',*flags],folder)
        ready(port,'/health',p)
    vector=get(18181,'/v1/embeddings',data={'model':'BAAI/bge-small-zh-v1.5','input':['dependency readiness']})['data'][0]['embedding']
    assert len(vector)==512 and all(math.isfinite(x) for x in vector)
    get(16333,'/collections/short5050_20261111',data=dict(vectors=dict(size=512,distance='Cosine'),
        optimizers_config=dict(default_segment_number=1),wal_config=dict(wal_capacity_mb=1)),method='PUT')

def prime(face,port,folder):
    primes=json.loads((OUT/'primes.json').read_text(encoding='utf-8'))
    records=[]
    for row in primes:
        payload=dict(model=MODEL,messages=[dict(role='user',content=row['prompt'])],temperature=0,max_tokens=128,stream=True)
        status,headers,body=request(port,'/v1/chat/completions',payload,key='sk-bench-local',timeout=120)
        assert status==200 and b'[DONE]' in body
        records.append(dict(intent_id=row['intent_id'],status=status,headers=headers,body_sha256=hashlib.sha256(body).hexdigest()))
    save(folder/'prime-http.json',records)
    if face=='gateway':
        deadline=time.monotonic()+75
        while time.monotonic()<deadline:
            data=get(16333,'/collections/short5050_20261111/points/scroll',data=dict(limit=64,with_payload=True,with_vector=True))
            points=data['result']['points']
            text=json.dumps(points,ensure_ascii=False)
            cache=get(port,'/debug/cache',key='sk-bench-local')
            if all(row['prompt'] in text for row in primes) and len(points)>=4:
                save(folder/'prime-qdrant-points.json',points);save(folder/'cache-before.json',cache)
                time.sleep(3.5)
                save(folder/'cache-ready.json',get(port,'/debug/cache',key='sk-bench-local'))
                return
            time.sleep(.5)
        save(folder/'prime-failed-points.json',data)
        raise RuntimeError('four prime semantic profiles not visible')

def face_run(face):
    folder=OUT/face;folder.mkdir();services=[]
    receipt=dict(face=face,started_unix=time.time(),duration_s=60,concurrency=64,measured_traffic=False)
    try:
        for i,port in enumerate(PORTS):
            fast=i<2
            args=[OUT/'bin/mock-backend.exe','-addr',f'127.0.0.1:{port}','-node-id',f'mock-{i+1}',
                '-model-name',MODEL,'-base-latency-ms','120' if fast else '260','-tpot-ms','8' if fast else '14',
                '-tokens-min','128','-tokens-max','128','-queue-threshold','16','-queue-slope-ms','40',
                '-max-queue-delay-ms','1500','-max-inflight','200','-prefix-cache-capacity','0',
                '-rng-seed',str(20261111+i),'-deterministic-request-seed']
            p=start(f'mock-{i+1}',args,folder);services.append(p);ready(port,'/health',p)
        port=19091 if face=='baseline' else 19090
        args=([OUT/'bin/baseline.exe','-addr',f'127.0.0.1:{port}','-backends',','.join(f'http://127.0.0.1:{p}' for p in PORTS)]
              if face=='baseline' else [OUT/'bin/gateway.exe','-config',OUT/'config.json','-semantic-shutdown-drain','8s'])
        proxy=start(face,args,folder);services.append(proxy);ready(port,'/healthz',proxy)
        prime(face,port,folder)
        time.sleep(2)
        receipt['initial_status']=[get(p,'/admin/status') for p in PORTS]
        command=[ENVROOT/'venv/Scripts/aiperf.exe','profile','--model',MODEL,'--url',f'http://127.0.0.1:{port}',
            '--endpoint-type','chat','--api-key','sk-bench-local','--streaming','--input-file',OUT/'inputs.jsonl',
            '--custom-dataset-type','mooncake_trace','--no-fixed-schedule','--dataset-sampling-strategy','sequential',
            '--concurrency','64','--request-count','65536','--benchmark-duration','60','--benchmark-grace-period','120',
            '--request-timeout-seconds','120','--wait-for-model-timeout','0','--tokenizer','builtin','--use-server-token-count',
            '--use-legacy-max-tokens','--random-seed','20261111','--workers-max','4','--record-processors','2',
            '--ui','none','--no-gpu-telemetry','--no-server-metrics','--export-level','raw','--export-http-trace','--artifact-dir',folder/'aiperf']
        receipt['command']=[str(x) for x in command];save(folder/'receipt.json',receipt)
        client=start('aiperf',command,folder)
        print(face+': AIPerf C64/60s started',flush=True)
        deadline=time.monotonic()+300;export_at=None;load_at=None
        with (folder/'telemetry.jsonl').open('x',encoding='utf-8') as telemetry:
            while client.poll() is None:
                if time.monotonic()>deadline: raise TimeoutError('AIPerf outer execution deadline')
                states=[get(p,'/admin/status') for p in PORTS]
                if load_at is None and any(x.get('inflight',0)>0 for x in states):
                    load_at=time.monotonic();print(face+': load observed',flush=True)
                sample=dict(unix=time.time(),load_elapsed_s=None if load_at is None else time.monotonic()-load_at,nodes=states,
                            available_memory=psutil.virtual_memory().available)
                telemetry.write(json.dumps(sample)+'\n');telemetry.flush()
                export=folder/'aiperf/profile_export_aiperf.json'
                if export.exists() and not any(x.get('inflight',0) for x in states):
                    export_at=export_at or time.monotonic()
                    if time.monotonic()-export_at>35:
                        receipt['client_shutdown_interrupted_after_export']=True;stop(client);break
                time.sleep(1)
        receipt['aiperf_exit_code']=client.returncode
        receipt['finished_unix']=time.time();receipt['final_status']=[get(p,'/admin/status') for p in PORTS]
        receipt['export_complete']=json.loads((folder/'aiperf/profile_export_aiperf.json').read_text())['is_complete']
        receipt['measured_traffic']=True
        if face=='gateway':
            save(folder/'cache-after.json',get(port,'/debug/cache',key='sk-bench-local'))
            (folder/'metrics-after.txt').write_text(get(port,'/metrics'),encoding='utf-8')
        save(folder/'receipt.json',receipt)
        print(face+': complete='+str(receipt['export_complete'])+' exit='+str(client.returncode),flush=True)
        if client.returncode != 0 or not receipt['export_complete']:
            raise RuntimeError('AIPerf did not exit successfully with a complete export')
    except BaseException as error:
        receipt.update(error=str(error),traceback=traceback.format_exc());save(folder/'receipt.json',receipt);raise
    finally:
        for p in reversed(services): stop(p)

def main():
    for port in [*PORTS,19090,19091,16333,16334,18181,18182]:
        with socket.socket() as probe: probe.bind(('127.0.0.1',port))
    manifest=json.loads((OUT/'manifest.json').read_text())
    for name,digest in manifest['binaries'].items(): assert sha(OUT/'bin'/name)==digest
    memory=psutil.virtual_memory().available;free=psutil.disk_usage(str(OUT)).free
    assert memory>4*(1<<30) and free>6*(1<<30), (memory,free)
    save(OUT/'resource-preflight.json',dict(memory_available=memory,disk_free=free))
    verify_assets()
    print('verified assets; starting owned CPU L3 dependencies',flush=True)
    start_dependencies()
    face_run('baseline');face_run('gateway')

status='FAIL'
try:
    main();status='PASS'
finally:
    for process,_ in reversed(PROCESSES): stop(process)
    for log in LOGS: log.close()
    save(OUT/'execution.json',dict(status=status,finished_unix=time.time(),cleanup=CLOSED))
