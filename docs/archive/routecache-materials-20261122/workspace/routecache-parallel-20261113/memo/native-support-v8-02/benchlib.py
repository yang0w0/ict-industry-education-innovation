"""Owned benchmark utilities; the frozen comparison harness remains immutable."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
import psutil

ROOT=Path(__file__).resolve().parents[3]/'l3-lifecycle-goal-20261113-01'
OLD=ROOT.parent/'l3-retrieval-opt-20261111-01'
PRIOR=OLD/'aiperf-full-c32-2round-20261113-03'
sys.path.insert(0,str(OLD))
spec=importlib.util.spec_from_file_location('lifecycle_compare',PRIOR/'local_compare.py')
a=importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)
from console_control_v5 import interrupt_owned_console
a.h.owned.interrupt_owned_console=interrupt_owned_console
a.GATEWAY=ROOT/'gateway.exe'
PROFILE=a.read(PRIOR/'full-profile.json')
assert a.sha(PRIOR/'full-profile.json')=='99e678278777885614efff9c8c44ca184c635ecdf1fdfea98de1fd69ff202fd1'
a.REQUIRED_ENVIRONMENT={key:str(value) for key,value in PROFILE['required_environment'].items()}
QURL='http://127.0.0.1:28333'
a.h.Q=QURL
COLLECTION=PROFILE['collection']
OWNER='lifecycle-goal-20261113-exclusive'

def require_no_parallel_jobs():
    """Do not mistake released main files for a released delegated batch."""
    delegation=ROOT/'delegated-window.json'
    if delegation.exists() and a.read(delegation).get('state')!='RELEASED' and a.read(delegation).get('owner')!='memo':
        raise RuntimeError('root native window is explicitly delegated: '+str(delegation))
    parallel=ROOT.parent/'routecache-parallel-20261113'
    idle={'RELEASED','IDLE','NOT_RUN','REQUESTED','READY','WAITING_FOR_GRANTED_HANDOFF'}
    for name in ('answer','holdout','replicas','speculation','e2e','acceptance'):
        path=parallel/name/'performance-window.json'
        if path.exists():
            state=a.read(path)
            if state.get('state') not in idle or (state.get('state')=='WAITING_FOR_GRANTED_HANDOFF' and state.get('pid')):
                raise RuntimeError(f'parallel window still owned: {name}, {state.get("state")}, {path}')

def save(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2,ensure_ascii=False,allow_nan=False)

def start(folder,role,command,health,ports):
    a.free_ports(ports)
    log=(folder/(role+'.log')).open('xb')
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('QDRANT__','LLAMA_ARG_'))}
    env.update(a.REQUIRED_ENVIRONMENT,GOMAXPROCS='4')
    proc=subprocess.Popen(command,cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,**a.h.owned.hidden_console())
    save(folder/(role+'-started.json'),dict(pid=proc.pid,command=command,executable_sha256=a.sha(Path(command[0]))))
    try:
        deadline=time.monotonic()+120
        with httpx.Client(trust_env=False,timeout=2) as client:
            while time.monotonic()<deadline:
                if proc.poll() is not None:raise RuntimeError(f'{role} startup exit {proc.returncode}')
                try:
                    if client.get(health).status_code==200:return proc,log
                except httpx.HTTPError:pass
                time.sleep(.2)
        raise TimeoutError(role+' readiness')
    except BaseException:
        a.close_owned(proc,log,folder/(role+'-closed.json'))
        raise

def qconfig(folder):
    config=copy.deepcopy(a.read(OLD/'dependencies/qdrant.yaml'))
    for key in ('storage_path','snapshots_path','temp_path'):
        config['storage'][key]=str(folder/key)
        (folder/key).mkdir(exist_ok=True)
    save(folder/'qdrant.yaml',config)
    return config

def start_q(folder,logs=None):
    return start(logs or folder,'qdrant',[str(ROOT.parent/'tools/l3/qdrant/qdrant.exe'),'--config-path',str(folder/'qdrant.yaml'),'--disable-telemetry'],QURL+'/readyz',[28333,28334])

def qrequest(method,path,body=None):
    with httpx.Client(trust_env=False,timeout=120) as client:
        response=client.request(method,QURL+path,json=body)
        response.raise_for_status()
        return response.json()

def points(vectors=False):
    offset=None
    while True:
        body=dict(limit=256,with_payload=True,with_vector=vectors)
        if offset is not None:body['offset']=offset
        page=qrequest('POST',f'/collections/{COLLECTION}/points/scroll',body)['result']
        yield from page['points']
        offset=page.get('next_page_offset')
        if offset is None:break

def bound_config(config):
    if isinstance(config,dict):return {k:bound_config(v) for k,v in config.items()}
    if isinstance(config,list):return [bound_config(v) for v in config]
    return QURL if config=='__OWNED_QDRANT_URL__' else config
