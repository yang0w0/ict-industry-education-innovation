"""Owned, isolated CPU retrieval dependencies; stop only these Popen children."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.request

OUT=Path(__file__).resolve().parent
ROOT=OUT.parent/'routecache-final-engineering-20261106'
ASSETS=OUT.parent/'tools/l3'
spec=importlib.util.spec_from_file_location('owned',ROOT/'deploy/final/local_stack.py')
owned=importlib.util.module_from_spec(spec);spec.loader.exec_module(owned)
HTTP=urllib.request.build_opener(urllib.request.ProxyHandler({}))
PROCS=[];LOGS=[]

def save(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def start(role,args,env,folder):
    log=(folder/(role+'.log')).open('xb');LOGS.append(log)
    proc=subprocess.Popen([str(x) for x in args],cwd=folder,env=env,stdin=subprocess.DEVNULL,
        stdout=log,stderr=subprocess.STDOUT,**owned.hidden_console())
    PROCS.append((role,proc,[str(x) for x in args]))
    save(folder/'processes.json',[dict(role=r,pid=p.pid,command=c) for r,p,c in PROCS])
    return proc

def ready(port,path,proc):
    deadline=time.monotonic()+120
    while time.monotonic()<deadline:
        if proc.poll() is not None:raise RuntimeError(f'{port} exited: {proc.returncode}')
        try:
            with HTTP.open(f'http://127.0.0.1:{port}{path}',timeout=2) as response:
                if response.status==200:return
        except OSError:pass
        time.sleep(.2)
    raise TimeoutError(f'not ready: {port}{path}')

def main():
    folder=OUT/'dependencies';folder.mkdir()
    for port in (28333,28334,28181,28182,29101):
        with socket.socket() as probe:probe.bind(('127.0.0.1',port))
    manifest=json.loads((ROOT/'deploy/final/assets.json').read_text())
    assets={}
    for name,item in manifest['assets'].items():
        path=ASSETS/item['path'].replace('llamacpp/','llamacpp-cuda/')
        assert sha(path)==item['sha256'],name
        assets[name]=dict(path=str(path),sha256=item['sha256'])
    for name,digest in manifest['llama_dll_sha256'].items():
        assert sha(ASSETS/name.replace('llamacpp/','llamacpp-cuda/'))==digest
    save(folder/'assets-verified.json',assets)
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('QDRANT__','LLAMA_ARG_'))}
    temp=folder/'temp';temp.mkdir()
    env.update(RUN_MODE='development',GOMAXPROCS='4',TEMP=str(temp),TMP=str(temp))
    cfg=dict(log_level='WARN',telemetry_disabled=True,
        service=dict(host='127.0.0.1',http_port=28333,grpc_port=28334,enable_cors=False),
        storage=dict(performance=dict(max_optimization_threads=4,max_search_threads=8),wal=dict(wal_capacity_mb=1,wal_segments_ahead=0)))
    for name in ('storage_path','snapshots_path','temp_path'):
        path=folder/name;path.mkdir();cfg['storage'][name]=str(path)
    save(folder/'qdrant.yaml',cfg)
    q=start('qdrant',[ASSETS/'qdrant/qdrant.exe','--config-path',folder/'qdrant.yaml','--disable-telemetry'],env,folder)
    ready(28333,'/healthz',q)
    for role,port,model,flags in [('embedding',28181,'bge-small-zh-v1.5-f16.gguf',['--embedding','-c','4096','-np','8']),
                                ('reranker',28182,'bge-reranker-base-q4_k_m.gguf',['--reranking','-c','2048','-np','4'])]:
        proc=start(role,[ASSETS/'llamacpp-cuda/llama-server.exe','-m',ASSETS/'models'/model,'--host','127.0.0.1',
            '--port',port,'--no-webui','-t','4','-ngl','0',*flags],env,folder)
        ready(port,'/health',proc)
    proc=start('mock',[OUT.parent/'routecache-audit-opt-20261111-01/build/mock-backend.exe','-addr','127.0.0.1:29101',
        '-node-id','lookup-screen-origin','-model-name','test-retrieval-opt','-base-latency-ms','1','-tpot-ms','1',
        '-tokens-min','1','-tokens-max','1','-prefix-cache-capacity','0','-rng-seed','20261111'],env,folder)
    ready(29101,'/health',proc)
    save(folder/'ready.json',dict(status='READY',qdrant=28333,embedding=28181,reranker=28182,screen_origin=29101,
        real_gpu=False,backend_note='one-work-unit synthetic origin only for retrieval screening; not a model performance test'))
    print('dependencies READY',flush=True)
    while not (OUT/'stop-services.json').exists():
        if any(p.poll() is not None for _,p,_ in PROCS):raise RuntimeError('owned dependency exited')
        time.sleep(.5)

if __name__=='__main__':
    status='FAIL';closed=[]
    try:main();status='PASS'
    finally:
        for role,proc,_ in reversed(PROCS):
            row=dict(role=role,pid=proc.pid,forced=False)
            if proc.poll() is None:
                row['interrupt_helper_exit']=owned.interrupt_owned_console(proc.pid)
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5);row['forced']=True
            row['exit_code']=proc.returncode;closed.append(row)
        for log in LOGS:log.close()
        save(OUT/'services-closed.json',dict(status=status,closed=closed))
