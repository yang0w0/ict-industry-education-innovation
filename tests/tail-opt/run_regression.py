#!/usr/bin/env python3
"""Isolated legacy HTTP suite: owned local services, explicit proxy fixture, no production config edits."""
from pathlib import Path
import importlib.util
import json
import os
import socket
import subprocess
import time

P=Path(__file__).resolve().parents[2]
W=P.parent
import datetime
root=Path(os.environ.get('MAAS_GATEWAY_ARTIFACTS_ROOT',str(W)))
if not root.is_absolute():raise RuntimeError('Artifacts root must be absolute')
O=root/('tail-regression-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'));O.mkdir()
spec=importlib.util.spec_from_file_location('tailbase',P/'tests/tail-opt/reproduce.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
checks=[];owned=[]
env=os.environ.copy();env['PSExecutionPolicyPreference']='Bypass';env.update(MAAS_GATEWAY_PROJECT_ROOT=str(P),MAAS_GATEWAY_ARTIFACTS_ROOT=str(O))
def run(label,args):
    with (O/(label+'.log')).open('wb') as log:
        result=subprocess.run(args,cwd=P,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900)
    checks.append(dict(name=label,command=args,exit_code=result.returncode))
    (O/'results.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),'utf-8')
    print(label,result.returncode,flush=True)
    if result.returncode:raise RuntimeError(label+' failed; inspect '+str(O/(label+'.log')))
try:
    run('build',['go','build','./...'])
    for name,target in [('gateway','./cmd/gateway'),('mock','./services/mock-backend')]:run('build-'+name,['go','build','-o',str(O/(name+'.exe')),target])
    for port in [8080,9001,9002,9003]:
        with socket.socket() as s:
            try:s.bind(('127.0.0.1',port))
            except OSError:raise RuntimeError('Required regression port already in use: '+str(port))
    cfg=(P/'config/config.dev.yaml').read_text('utf-8').replace('  l3:\n    enabled: true','  l3:\n    enabled: false',1).replace('allow_admin_with_api_key: false','allow_admin_with_api_key: true',1)
    cfg=cfg.replace('  api_keys:\n','  trusted_proxies: ["127.0.0.1", "::1"]\n  api_keys:\n',1)
    config=O/'regression.yaml';config.write_text(cfg,'utf-8')
    for i,port in enumerate([9001,9002,9003]):
        args=[str(O/'mock.exe'),'-addr',f'127.0.0.1:{port}','-node-id',['mock-a','mock-b','mock-c'][i],'-model-name','mock',
              '-base-latency-ms',str(120 if i!=1 else 260),'-tpot-ms',str(8 if i!=1 else 14),'-queue-threshold','16','-queue-slope-ms','40','-max-inflight','200']
        proc=base.spawn(args,O/f'mock-{port}.log',env);owned.append(proc);base.wait_http(f'http://127.0.0.1:{port}/health',proc,20)
    proc=base.spawn([str(O/'gateway.exe'),'-config',str(config),'-routing','dynamic'],O/'gateway.log',env);owned.append(proc);base.wait_http('http://127.0.0.1:8080/readyz',proc,30)
    run('run-all',['pwsh','-NoProfile','-ExecutionPolicy','Bypass','-File',str(P/'tests/run-all.ps1')])
finally:
    for proc in reversed(owned):
        base.stop(proc)
        try:proc.wait(timeout=10)
        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)
    (O/'cleanup.json').write_text(json.dumps(dict(all_exited=all(p.poll() is not None for p in owned),processes=[dict(pid=p.pid,exit_code=p.poll()) for p in owned]),indent=2),'utf-8')
