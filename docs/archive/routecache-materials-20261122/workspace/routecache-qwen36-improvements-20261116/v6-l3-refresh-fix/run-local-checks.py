"""Own an isolated local Mock pair and run the repository functional gate."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import yaml

ROOT=Path(__file__).resolve().parent
REPO=Path(sys.argv[1]).resolve()
rerun=len(sys.argv)>2 and sys.argv[2]=='rerun'
out=ROOT/('local-functional-rerun' if rerun else 'local-functional')
out.mkdir(exist_ok=True)
ports=(9001,9002,18097)
for port in ports:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',port))
cfg=yaml.safe_load((REPO/'config/config.review.yaml').read_text(encoding='utf-8'))
cfg['server']['listen']='127.0.0.1:18097'
cfg['auth'].update(api_keys=['sk-v6-local-test'],admin_api_keys=['sk-v6-local-admin'],allow_admin_with_api_key=False,trusted_proxies=['127.0.0.1','::1'])
for endpoint,port in zip(cfg['models'][0]['endpoints'],ports):
    endpoint['url']=f'http://127.0.0.1:{port}'
cfg['cache']['l2']={'driver':'memory','ttl_seconds':1800}
cfg['cache']['l3']={'enabled':False}
configpath=out/'gateway.json'
configpath.write_text(json.dumps(cfg,indent=2),encoding='utf-8')
gateway=ROOT/'gateway.exe'
subprocess.run([str(gateway),'-config',str(configpath),'-check-config'],check=True,cwd=REPO)
mock=out/'mock-backend.exe'
subprocess.run(['go','build','-o',str(mock),'./services/mock-backend'],cwd=REPO,check=True)
processes=[]
handles=[]
receipt={'purpose':'Mock functional regression only; no real-model performance claim','ports':ports,'processes':[]}
try:
    commands=[(f'mock-{i}',[str(mock),'-addr',f'127.0.0.1:{port}','-node-id',f'mock-{chr(97+i)}','-rng-seed',str(1701+i)]) for i,port in enumerate(ports[:2])]
    commands.append(('gateway',[str(gateway),'-config',str(configpath)]))
    for name,command in commands:
        log=(out/(name+'.log')).open('wb'); handles.append(log)
        process=subprocess.Popen(command,cwd=REPO,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        processes.append(process)
        receipt['processes'].append({'name':name,'pid':process.pid,'command':command})
    for port in ports:
        deadline=time.monotonic()+20
        path='/healthz' if port==18097 else '/health'
        while True:
            if any(p.poll() is not None for p in processes): raise RuntimeError('owned service exited')
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}',timeout=1) as response:
                    if response.status==200: break
            except Exception:
                if time.monotonic()>deadline: raise
                time.sleep(.1)
    env=dict(os.environ,GATEWAY_BASE='http://127.0.0.1:18097',GATEWAY_KEY='sk-v6-local-test',GATEWAY_ADMIN_KEY='sk-v6-local-admin',
             GATEWAY_MODEL='qwen2.5-14b-instruct',MAAS_GATEWAY_PROJECT_ROOT=str(REPO),MAAS_GATEWAY_ARTIFACTS_ROOT=str(out/'artifacts'),
             GOMAXPROCS='4',GOFLAGS='-p=1',PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1')
    receipt['suites']=[]
    for name in (['p3-prefix.ps1','p4-reliability.ps1'] if rerun else ['run-all.ps1']):
        with (out/(name.removesuffix('.ps1')+'.log')).open('wb') as log:
            result=subprocess.run(['pwsh','-NoProfile','-File',str(REPO/'tests'/name)],cwd=REPO,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=600)
        receipt['suites'].append({'name':name,'exit_code':result.returncode})
    receipt['exit_code']=int(any(s['exit_code'] for s in receipt['suites']))
finally:
    for process in reversed(processes):
        if process.poll() is None:
            process.terminate()
            try: process.wait(timeout=10)
            except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=10)
    for h in handles: h.close()
    receipt['owned_processes_exited']=all(p.poll() is not None for p in processes)
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps(receipt))
sys.exit(receipt.get('exit_code',1))
