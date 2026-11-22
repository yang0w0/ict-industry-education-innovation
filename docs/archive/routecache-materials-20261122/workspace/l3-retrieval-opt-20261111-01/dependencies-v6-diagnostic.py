"""Owned CPU-only dependencies with an explicit, bounded reranker thread choice."""
import argparse
import datetime as dt
import json
import os
import socket
import subprocess
import time
import httpx
import harness as h
from console_control_v5 import interrupt_owned_console

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--rerank-threads',type=int,choices=[4,8],default=4)
    parser.add_argument('--run',action='store_true');args=parser.parse_args()
    original=json.loads((h.OUT/'dependencies/processes.json').read_text(encoding='utf-8'))
    commands=[dict(role=item['role'],command=list(item['command'])) for item in original]
    for item in commands:
        if item['role'] in ('embedding','reranker'):
            count=args.rerank_threads if item['role']=='reranker' else 4
            command=item['command'];command[command.index('-t')+1]=str(count)
            assert '-tb' not in command;command.extend(['-tb',str(count)])
            assert command[command.index('-ngl')+1]=='0'
    if not args.run:
        print(json.dumps(dict(state='PREPARED_ONLY',rerank_threads=args.rerank_threads,commands=commands)));return
    for port in (28333,28334,28181,28182,29101):
        with socket.socket() as check:check.bind(('127.0.0.1',port))
    folder=h.OUT/'epoch-v6-diagnostic'/('dependencies-t'+str(args.rerank_threads)+'-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    folder.mkdir();processes=[];closed=[];began=time.monotonic()
    env=os.environ.copy();env.update(GOMAXPROCS='4',MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0',MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0')
    health={'qdrant':(28333,'/healthz'),'embedding':(28181,'/health'),'reranker':(28182,'/health'),'mock':(29101,'/health')}
    h.save(folder/'commands.json',commands)
    try:
        for item in commands:
            role=item['role'];log=(folder/(role+'.log')).open('xb');command=item['command']
            process=subprocess.Popen(command,cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,**h.owned.hidden_console())
            processes.append((role,process,log));port,path=health[role]
            h.save(folder/'started.json',[dict(role=r,pid=p.pid,command=next(item['command'] for item in commands if item['role']==r)) for r,p,_ in processes])
            deadline=time.monotonic()+120
            with httpx.Client(trust_env=False,timeout=2) as client:
                while time.monotonic()<deadline:
                    if process.poll() is not None:raise RuntimeError(role+' exited')
                    try:
                        if client.get(f'http://127.0.0.1:{port}{path}').status_code==200:break
                    except httpx.HTTPError:pass
                    time.sleep(.2)
                else:raise TimeoutError(role+' startup failed')
        receipt=dict(status='READY',rerank_threads=args.rerank_threads,embedding_threads=4,all_gpu_layers=0,
            folder=str(folder),stop_file=str(folder/'stop.json'),commands_sha256=h.sha(folder/'commands.json'))
        h.save(folder/'ready.json',receipt);h.save(h.OUT/'epoch-v6-diagnostic/dependencies-current.json',receipt)
        print(json.dumps(receipt),flush=True)
        while not (folder/'stop.json').exists():
            if any(p.poll() is not None for _,p,_ in processes):raise RuntimeError('owned dependency exited')
            if time.monotonic()-began>7200:raise TimeoutError('owned dependency controller exceeded two hours')
            time.sleep(.5)
    finally:
        for role,process,log in reversed(processes):
            forced=False
            if process.poll() is None:
                interrupt_owned_console(process.pid)
                try:process.wait(timeout=18)
                except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5);forced=True
            log.close();closed.append(dict(role=role,pid=process.pid,exit_code=process.returncode,forced=forced))
        h.save(folder/'closed.json',closed)

if __name__=='__main__':main()
