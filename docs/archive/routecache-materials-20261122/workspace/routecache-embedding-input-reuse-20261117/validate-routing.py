"""Recheck the existing routing test with caching disabled in its own fixture."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import yaml

root=Path(__file__).resolve().parent
repo=Path(sys.argv[1]).resolve()
out=root/'routing-functional'
out.mkdir(exist_ok=False)
for port in [9001,9002,9003]:
    with socket.socket() as sock:sock.bind(('127.0.0.1',port))
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
cfg=yaml.safe_load((root/'functional'/'gateway.yaml').read_text(encoding='utf-8'))
cfg['cache']['enabled']=False
(out/'gateway.json').write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf-8')
env=dict(os.environ,MAAS_GATEWAY_PROJECT_ROOT=str(repo),GATEWAY_BASE=f'http://127.0.0.1:{port}',GATEWAY_KEY='sk-dev-local-only')
owned=[];handles=[]
def spawn(command,name):
    handle=(out/(name+'.log')).open('wb');handles.append(handle)
    process=subprocess.Popen(command,cwd=repo,env=env,stdout=handle,stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    owned.append(process)
    return process
def wait(url,process):
    deadline=time.monotonic()+20
    while True:
        if process.poll() is not None:raise RuntimeError('service exited')
        try:
            with urllib.request.urlopen(url,timeout=1) as response:
                if response.status==200:return
        except Exception:
            if time.monotonic()>deadline:raise
        time.sleep(.1)
result={'scope':'Unmodified p1-routing.ps1; dedicated fresh Mock services, equal initial node latency, cache disabled only in this fixture'}
try:
    for i in range(3):
        p=spawn([str(root/'mock.exe'),'-addr',f'127.0.0.1:{9001+i}','-node-id','mock-'+chr(97+i),
                 '-model-name','mock','-base-latency-ms','120','-tpot-ms','8','-queue-threshold','16','-max-inflight','200'],f'mock-{i}')
        wait(f'http://127.0.0.1:{9001+i}/health',p)
    with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:9003/admin/down',method='POST'),timeout=2) as response:response.read()
    p=spawn([str(root/'gateway.exe'),'-config',str(out/'gateway.json'),'-listen',f'127.0.0.1:{port}'],'gateway')
    wait(env['GATEWAY_BASE']+'/readyz',p)
    with (out/'p1-routing.log').open('wb') as handle:
        check=subprocess.run(['pwsh','-NoProfile','-File',str(repo/'tests/p1-routing.ps1')],cwd=repo,env=env,
            stdout=handle,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=180)
    result['exit_code']=check.returncode
finally:
    for process in reversed(owned):
        if process.poll() is None:process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
    for handle in handles:handle.close()
    result['owned_processes_exited']=all(p.poll() is not None for p in owned)
    (out/'status.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
raise SystemExit(result.get('exit_code',1))
