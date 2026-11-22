"""Reopen the preserved local bank; never reinitialize storage or stop discovered PIDs."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import httpx
import harness as h

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true');parser.add_argument('--serve',action='store_true')
    args=parser.parse_args()
    commands=json.loads((h.OUT/'dependencies/processes.json').read_text(encoding='utf-8'))
    if not args.run:
        print('Prepared only. --run reopens preserved dependencies; add --serve for the selected read-only test gateway.');return
    ports=[28333,28334,28181,28182,29101]+([28090] if args.serve else [])
    for port in ports:
        with socket.socket() as check:check.bind(('127.0.0.1',port))
    folder=h.OUT/('reopened-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));folder.mkdir()
    processes=[];closed=[]
    env=os.environ.copy();env.update(GOMAXPROCS='4',MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0',MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0')
    health={'qdrant':(28333,'/healthz'),'embedding':(28181,'/health'),'reranker':(28182,'/health'),'mock':(29101,'/health')}
    if args.serve:
        commands.append(dict(role='gateway',command=[str(h.OUT/'bin/candidate-gateway.exe'),'-config',str(h.OUT/'best-config-v3.json')]))
        health['gateway']=(28090,'/readyz')
    try:
        for item in commands:
            role=item['role'];assert role in health
            log=(folder/(role+'.log')).open('xb');command=item['command']
            proc=subprocess.Popen(command,cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,**h.owned.hidden_console())
            processes.append((role,proc,log));port,path=health[role];deadline=time.monotonic()+120
            h.save(folder/'started.json',[dict(role=r,pid=p.pid) for r,p,_ in processes])
            with httpx.Client(trust_env=False,timeout=2) as client:
                while time.monotonic()<deadline:
                    if proc.poll() is not None:raise RuntimeError(role+' exited')
                    try:
                        if client.get(f'http://127.0.0.1:{port}{path}').status_code==200:break
                    except httpx.HTTPError:pass
                    time.sleep(.2)
                else:raise TimeoutError(role+' not ready')
        h.save(folder/'ready.json',dict(status='READY',preserved_bank=True,serve=args.serve,stop_file=str(folder/'stop.json')))
        print('READY; stop with Ctrl+C or create '+str(folder/'stop.json'),flush=True)
        while not (folder/'stop.json').exists():
            if any(p.poll() is not None for _,p,_ in processes):raise RuntimeError('owned child exited')
            time.sleep(.5)
    finally:
        for role,proc,log in reversed(processes):
            forced=False
            if proc.poll() is None:
                h.owned.interrupt_owned_console(proc.pid)
                try:proc.wait(timeout=18)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5);forced=True
            log.close();closed.append(dict(role=role,pid=proc.pid,exit_code=proc.returncode,forced=forced))
        h.save(folder/'closed.json',closed)

if __name__=='__main__':main()
