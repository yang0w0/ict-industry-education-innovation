"""Short native AIPerf integration against an owned synthetic HTTP fixture, no GPU."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import analyze
import core
import dataset
import native
import observe
import bench
from unittest.mock import patch


class Fixture(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):
        pass

    def do_GET(self):
        data=json.dumps({'status':'ok','data':[{'id':'Qwen2.5-14B-Instruct'}]}).encode()
        self.send_response(200)
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        label=self.server.labels.get(dataset.payload_hash(payload))
        if not label:
            self.send_error(400)
            return
        self.server.count+=1
        if self.server.fail_every and self.server.count%self.server.fail_every==0:
            self.send_error(503)
            return
        body=json.dumps({'result':label['answer'],'reason':'按给定条件进行算术计算。'},ensure_ascii=False)
        self.send_response(200)
        self.send_header('Content-Type','text/event-stream')
        self.send_header('Cache-Control','no-cache')
        self.send_header('Connection','close')
        self.send_header('X-Cache-Status','MISS')
        self.send_header('X-Backend-Id','fixture')
        self.end_headers()
        try:
            for i in range(0,len(body),10):
                time.sleep(.02)
                event={'id':'fixture-'+str(self.server.count),'model':payload['model'], 'object':'chat.completion.chunk','created':1,
                       'choices':[{'index':0,'delta':{'content':body[i:i+10]},'finish_reason':None}]}
                self.wfile.write(('data: '+json.dumps(event,ensure_ascii=False)+'\n\n').encode())
                self.wfile.flush()
            finish={'id':'fixture','model':payload['model'],'object':'chat.completion.chunk','created':1,'choices':[{'index':0,'delta':{},'finish_reason':'stop'}],
                    'usage':{'prompt_tokens':128,'completion_tokens':32,'total_tokens':160}}
            self.wfile.write(('data: '+json.dumps(finish)+'\n\ndata: [DONE]\n\n').encode())
            self.wfile.flush()
        except (BrokenPipeError,ConnectionResetError):
            pass
        finally:
            self.close_connection=True


def check(target):
    target.mkdir(parents=True,exist_ok=False)
    cfg=json.loads((core.HERE/'settings.example.json').read_text(encoding='utf-8'))
    dataset.prepare(cfg['dataset'],target/'compressed',blocks=20)
    dataset.unpack(target/'compressed',target/'inputs')
    labels={}
    for item in analyze.jsonlines([target/'inputs'/'main.labels.jsonl',target/'inputs'/'seed.labels.jsonl']):
        labels[item['payload_sha256']]=item
    server=ThreadingHTTPServer(('127.0.0.1',0),Fixture)
    server.daemon_threads=True
    server.labels,server.count,server.fail_every=labels,0,0
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    sentinel='fixture-secret-never-write-7cbf'
    os.environ['ROUTECACHE_BENCH_BASELINE_KEY']=sentinel
    os.environ['ROUTECACHE_BENCH_GATEWAY_KEY']=sentinel
    for arm in ('B','G'):
        cfg['topology'][arm]['urls']=[f'http://127.0.0.1:{server.server_port}']
    cfg['native'].update(workers=1,processors=1,timeout_seconds=5,grace_seconds=6,startup_allowance_seconds=90)
    summaries={}
    try:
        for role in ('B','G'):
            server.fail_every=0 if role=='B' else 7
            result=native.run(cfg,role,target/'inputs'/'main.jsonl',target/role,2,3,400)
            if result['returncode']!=0 or result['error']:
                raise AssertionError('Native process failed: '+json.dumps(result))
            summaries[role]=analyze.analyze_arm(target/role,target/'inputs'/'main.labels.jsonl',3,400,role)
            if not summaries[role]['valid']:
                raise AssertionError('Native record validation failed: '+str(summaries[role]['validity_failures']))
        assert summaries['B']['success_rate']==1
        assert 0<summaries['G']['success_rate']<1
        assert summaries['B']['metrics']['itl_ms']['n']>0
        assert summaries['B']['metrics']['e2e_ms']['n']>0
        assert summaries['B']['metrics']['icl_ms']['n']>0
        assert summaries['B']['metrics']['ttft_ms']['n']==summaries['B']['counts']['success']
        for file in target.rglob('*'):
            if file.is_file() and sentinel.encode() in file.read_bytes():
                raise AssertionError('Credential leaked to artifact: '+file.name)
        obs=dict(cfg['observation'],require_gpu=False,minimum_free_gib=.001,interval_seconds=.1,metrics=[])
        sampler=observe.Sampler(obs,target/'observations.jsonl',target)
        sampler.start()
        time.sleep(.3)
        sampler.close()
        assert len(list(analyze.jsonlines([target/'observations.jsonl'])))>=2
        # Exercise full warmup -> sampler -> native -> statistics -> verify -> finish
        # with explicitly synthetic lifecycle receipts, not a Docker ownership claim.
        server.fail_every=0
        cfg['campaign'].update(warmup_seconds=3,settle_seconds=.1)
        cfg['observation'].update(require_gpu=False,minimum_free_gib=.001,interval_seconds=.2,
                                  minimum_coverage=.8,metrics=[],gateway_logs=[],identity_envs=[])
        lifecycle=[]
        def fixture_hook(config,action,role,folder):
            lifecycle.append(action)
            return {'processes':{},'observed_topology':config['topology'][role]}
        with patch.object(bench,'hooks',fixture_hook):
            full=bench.run_arm(cfg,'G',2,3,target/'runner',target/'inputs',time.monotonic()+180)
        assert full['valid'],full['validity_failures']
        assert lifecycle==['prepare','verify','finish']
        for file in target.rglob('*'):
            if file.is_file() and sentinel.encode() in file.read_bytes():
                raise AssertionError('Credential leaked in full runner artifact: '+file.name)
        result={'status':'PASS','scope':'native aiperf==0.13.0 + owned synthetic fixture, not real inference',
                'B_sent':summaries['B']['counts']['sent'],'G_sent':summaries['G']['counts']['sent'],
                'G_failed':summaries['G']['counts']['failed'],'secret_scan':'PASS','runner_lifecycle':'PASS_SYNTHETIC_RECEIPTS',
                'formal_acceptance':'NOT_RUN'}
        core.write_json(target/'selfcheck.json',result)
        return result
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out')
    args=parser.parse_args()
    if args.out:
        print(json.dumps(check(core.path(args.out)),ensure_ascii=False))
    else:
        with tempfile.TemporaryDirectory(prefix='routecache-native-fixture-') as temp:
            print(json.dumps(check(Path(temp)/'run'),ensure_ascii=False))
