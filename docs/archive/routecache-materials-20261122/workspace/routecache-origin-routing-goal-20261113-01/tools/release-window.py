"""Audit a completed owned batch; release only after closure and port checks."""
import argparse
import json
from pathlib import Path
import socket
import time
import psutil

ROOT=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser();ap.add_argument('batch',type=Path);ap.add_argument('--receipt',required=True);args=ap.parse_args()
batch=args.batch.resolve();assert batch.is_relative_to(ROOT/'runs')
read=lambda p:json.loads(p.read_text('utf-8-sig'))
complete=read(batch/'COMPLETE.json');assert complete['all_checks_pass']
files=set(batch.glob('*-closed.json'))|set(batch.glob('*/*-closed.json'))|set(batch.glob('*/*/*-closed.json'))|set(batch.glob('*/gateway/instance/closed.json'))|set(batch.glob('*/baseline/instance/closed.json'))
closures=[];live=[]
for p in sorted(files):
    d=read(p)
    assert d.get('forced') is False,(p,d)
    native=any(x in p.name for x in ('qdrant','embedding','reranker'))
    assert d.get('exit_code') in ((0,3221225786) if native else (0,)),(p,d)
    if psutil.pid_exists(d['pid']):
        proc=psutil.Process(d['pid'])
        live.append(dict(pid=d['pid'],name=proc.name(),cmdline=proc.cmdline(),note='PID may be reused; never stopped by this audit'))
    closures.append(dict(path=str(p.relative_to(ROOT)),**d))
assert not live,live
started=set(batch.glob('*-started.json'))|set(batch.glob('*/*/*-started.json'))|set(batch.glob('*/*/instance/started.json'))
registered={read(p)['pid'] for p in started}
assert registered.issubset({d['pid'] for d in closures}), 'a registered service lacks a closure receipt'
ports=[38090,38181,38182,38333,38334,39115,39111,39112,39113,39114]
for port in ports:
    with socket.socket() as s:s.bind(('127.0.0.1',port))
result=dict(state='RELEASED',batch=str(batch),all_closed_no_forced=True,registered_services_covered=len(registered),closures=closures,
            ports_verified_free=ports,released_unix=time.time(),note='Explicit peer handover message follows this audited state')
out=(ROOT/'analysis'/args.receipt).resolve();assert out.is_relative_to(ROOT/'analysis') and not out.exists()
out.write_text(json.dumps(result,indent=2),encoding='utf-8')
(ROOT/'performance-window.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(dict(closures=len(closures),ports=ports,receipt=str(out))))
