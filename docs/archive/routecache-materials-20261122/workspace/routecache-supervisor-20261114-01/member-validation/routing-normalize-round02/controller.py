"""Authorized serial single-factor ABBA; immutable prior artifacts, fresh state per arm."""
import concurrent.futures as cf
import collections
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import traceback
import helper as h

R=Path(__file__).resolve().parent
ASSETS=R.parent/'attempt-02'
TEAM=R.parent.parent
START=time.monotonic();END=START+900
def save(p,o):
    p=R/p;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def rows(p):return [json.loads(l) for l in p.read_text('utf-8').splitlines() if l.strip()] if p.exists() else []
def diff(a,b,p=''):
    if isinstance(a,dict) and isinstance(b,dict):
        return sum((diff(a.get(k),b.get(k),p+'/'+k) for k in sorted(a.keys()|b.keys())),[])
    if isinstance(a,list) and isinstance(b,list):
        if len(a)!=len(b):return [dict(pointer=p,old=a,new=b)]
        return sum((diff(x,y,p+'/'+str(i)) for i,(x,y) in enumerate(zip(a,b))),[])
    return [] if a==b else [dict(pointer=p,old=a,new=b)]
def metric(x):
    x=sorted(v for v in x if isinstance(v,(int,float)) and math.isfinite(v))
    def q(p):
        if not x:return None
        i=(len(x)-1)*p;lo=int(i);return x[lo]+(x[min(lo+1,len(x)-1)]-x[lo])*(i-lo)
    return dict(n=len(x),mean=sum(x)/len(x) if x else None,p50=q(.5),p95=q(.95),p99=q(.99),max=max(x) if x else None)
def summarize(a):
    stage={};dups=[]
    for p in sorted((a/'logs').glob('G-mock-*.log')):
        for i,l in enumerate(p.read_text('utf-8',errors='replace').splitlines(),1):
            pos=l.find('{')
            if pos<0:continue
            try:o=json.loads(l[pos:])
            except ValueError:continue
            if o.get('event')!='mock_request_stages':continue
            rid=o.get('request_id')
            if rid in stage:dups.append(rid)
            o['evidence_file']=str(p.relative_to(R));o['line']=i;stage[rid]=o
    source=rows(a/'raw/G.jsonl');out=[]
    for i,o in enumerate(source,1):
        headers={k.lower():v for k,v in o.get('headers',{}).items()};content=[]
        for p in o.get('packets',[]):
            if not p['line'].startswith('data:'):continue
            s=p['line'][5:].strip()
            if s=='[DONE]':continue
            try:b=json.loads(s)
            except ValueError:continue
            for choice in b.get('choices',[]):
                text=(choice.get('delta') or {}).get('content')
                if isinstance(text,str) and text:content.append((p['perf_ns'],text))
        reuse=o.get('cache_status') in ('HIT','MERGED');answer=''.join(x[1] for x in content)
        correct=reuse and o.get('cohort')=='REPEAT' and answer==str(o.get('expected_answer'))
        first=content[0][0] if content else None;last=content[-1][0] if content else None;units=o.get('completion_units')
        tpot=0 if correct and len(content)==1 else (last-first)/1e6/(units-1) if len(content)>1 and isinstance(units,int) and units>1 else None
        itl=(last-first)/1e6/(len(content)-1) if len(content)>1 else 0 if correct and len(content)==1 else None
        rid=headers.get('x-request-id');actual=stage.get(rid)
        out.append(dict(raw_line=i,sequence=o['sequence'],client_request_id=o['request_id'],actual_attempt_id=rid,cohort=o['cohort'],success=o['success'],
            TTFT_ms=(first-o['start_perf_ns'])/1e6 if first else None,TPOT_ms=tpot,origin_request_mean_ITL_ms=itl if not reuse else None,
            reused=reuse,correct_reuse=correct,wrong_reuse=reuse and not correct,NEW_reuse=reuse and o['cohort']=='NEW',
            cache_status=o.get('cache_status'),cache_layer=headers.get('x-cache-layer'),semantic_query_ms=float(headers['x-semantic-query-ms']) if headers.get('x-semantic-query-ms') else None,
            origin_stage=actual,output_units=units,content_events=len(content),error=o.get('error'),http_status=o.get('http_status')))
    origin=[o for o in out if not o['reused']];duration=(max(o['end_perf_ns'] for o in source)-min(o['start_perf_ns'] for o in source))/1e9 if source else None
    drains=[]
    for i,l in enumerate((a/'logs/G-gateway.log').read_text('utf-8',errors='replace').splitlines(),1):
        try:o=json.loads(l)
        except ValueError:continue
        if o.get('msg')=='semantic_shutdown_drained':o['line']=i;drains.append(o)
    closures=h.read(a/'closures.json');cleanup=h.read(a/'cleanup.json')
    checks=dict(all_success=bool(out) and all(o['success'] for o in out),no_wrong_reuse=not any(o['wrong_reuse'] for o in out),no_NEW_reuse=not any(o['NEW_reuse'] for o in out),
        all_origin_Do_joined=all(o['origin_stage'] for o in origin),no_duplicate_actual_attempts=not dups,
        no_TPOT_missing=all(o['TPOT_ms'] is not None for o in out),origin_ITL_complete=all(o['origin_request_mean_ITL_ms'] is not None for o in origin),
        contiguous_prefix=sorted(o['sequence'] for o in out)==list(range(len(out))),all_processes_closed=all(not x['forced'] and x['exit_code'] in (0,3221225786) for x in closures),
        ports_free=cleanup['all_ports_free'],drain_once=len(drains)==1,
        drain_zero=len(drains)==1 and drains[0]['pending_semantic_tasks']==0 and drains[0]['active_work_after_join']==0 and drains[0]['worker_joined'] and drains[0]['http_drained'] and not drains[0]['forced_cancel'])
    result=dict(arm=a.name,variant='B' if a.name.startswith('B') else 'A',n=len(out),origin_n=len(origin),replay_n=sum(o['correct_reuse'] for o in out),
        errors=sum(not o['success'] for o in out),all_request_TTFT_ms=metric(o['TTFT_ms'] for o in out),all_request_TPOT_ms=metric(o['TPOT_ms'] for o in out),
        origin_TPOT_ms=metric(o['TPOT_ms'] for o in origin),origin_request_mean_ITL_ms=metric(o['origin_request_mean_ITL_ms'] for o in origin),
        rps=len(out)/duration if duration else None,dispatch_rps=len(out)/60,receive_seconds=duration,
        cohorts=dict(collections.Counter(o['cohort'] for o in out)),origins=dict(collections.Counter((o['origin_stage'] or {}).get('backend_id','UNKNOWN') for o in origin)),
        checks=checks,passed=all(checks.values()),drains=drains,raw_sha256=h.sha(a/'raw/G.jsonl'),cache_after=h.read(a/'G/cache-after.json'))
    p99=result['all_request_TTFT_ms']['p99'];tail=[o for o in out if o['TTFT_ms'] is not None and o['TTFT_ms']>=p99]
    result['own_P99_tail']=dict(n=len(tail),sources=dict(collections.Counter(('HIT' if o['correct_reuse'] else (o['origin_stage'] or {}).get('backend_id','UNKNOWN'))+' '+o['cohort'] for o in tail)))
    resource=rows(a/'resources.jsonl');result['resources']=dict(samples=len(resource),peak_sampled_process_tree_rss=max((sum(x.get('rss') or 0 for x in s['processes']) for s in resource),default=None),
        limitation='CPU creation identities/interval counters retained in resources.jsonl; sampling1s, excludes shared read-only binary files and controller process')
    save(a.relative_to(R)/'requests-audited.json',out);save(a.relative_to(R)/'summary.json',result);return result
def pair(a,b,label):
    ratio=lambda key: b[key]['mean']/a[key]['mean']
    gain=1-b['all_request_TTFT_ms']['p99']/a['all_request_TTFT_ms']['p99']
    ratios={k:ratio(k) for k in ('all_request_TPOT_ms','origin_TPOT_ms','origin_request_mean_ITL_ms')};ratios['RPS']=b['rps']/a['rps']
    checks=dict(A_correctness=a['passed'],B_correctness=b['passed'],P99_improvement_gt2percent=gain>.02,
        all_request_TPOT=ratios['all_request_TPOT_ms']<=1.02,origin_TPOT=ratios['origin_TPOT_ms']<=1.02,
        origin_mean_ITL=ratios['origin_request_mean_ITL_ms']<=1.02,RPS=ratios['RPS']>=.98)
    return dict(direction=label,control=a['arm'],candidate=b['arm'],P99_reduction=gain,ratios=ratios,checks=checks,passed=all(checks.values()))
def prepare():
    decision=TEAM/'iteration-02-decision.json';handpath=TEAM/'member-routing/config-handoff.json';hand=h.read(handpath)
    assert hand['authorization']['decision_sha256']==h.sha(decision)
    configs={}
    for variant,key in [('A','control_A'),('B','candidate_B')]:
        p=Path(hand[key]['path']);assert h.sha(p)==hand[key]['sha256'];shutil.copy2(p,R/(variant+'.json'));configs[variant]=h.read(p)
    delta=diff(configs['A'],configs['B']);assert delta==[dict(pointer='/routing/ttft_normalize_ms',old=3000,new=300)],delta
    assert h.sha(R/'A.json')==h.sha(ASSETS/'G0.json')
    assert h.sha(ASSETS/'bin/gateway.exe')=='9e0eafd2d05f7e123b0a7506833bd56cc682d389a97722ce72bb2d9b25196b6b'
    assert h.sha(ASSETS/'bin/mock-backend.exe')=='28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a'
    for v in ('A','B'):
        command=[str(ASSETS/'bin/gateway.exe'),'-config',str(R/(v+'.json')),'-check-config']
        result=subprocess.run(command,cwd=R,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
        (R/(v+'-check-config.log')).write_bytes(result.stdout)
        save(v+'-check-config.json',dict(argv=command,exit_code=result.returncode,log_sha256=h.sha(R/(v+'-check-config.log'))));assert result.returncode==0
    save('plan.json',dict(status='FROZEN_PRIOR_TO_FIRST_LOAD',decision=str(decision),decision_sha256=h.sha(decision),handoff_sha256=h.sha(handpath),
        source_binary_bindings=h.read(ASSETS/'plan.json'),A_sha256=h.sha(R/'A.json'),B_sha256=h.sha(R/'B.json'),only_parameter_diff=delta,
        helper_parent_sha256=h.sha(ASSETS/'diagnose.py'),helper_sha256=h.sha(R/'helper.py'),controller_sha256=h.sha(R/'controller.py'),
        order=['A1','B1','B2','A2'],concurrency=32,dispatch_seconds=60,grace_seconds=120,primes_per_arm=4,total_wall_target_seconds=900,
        fresh_every_arm=['4Mock','embedding','reranker','judge original phase','Qdrant all1327 initial files, ordinary independent copy','gateway exact/vectorwarm state'],
        common_runtime_differences=['per-arm cwd and temp/storage/log/judge paths; immutable binaries/models/workload from private attempt-02','same loopback ports reused serially','readiness requires stage1 and vectorwarm>=33000/errors0 equally; no omitted first32 samples'],
        env_proof='per-process environment SHA256 and actual controlled values; no secret environment values printed',
        early_stop='first full A1/B1 failure or <=2percent P99 gain stops expansion; never alter running arm for ordinary messages',
        gates=h.read(decision)['promotion'],formal_score=False,entry=[sys.executable,'-B',str(R/'controller.py'),'run']))
    return configs
def run_arm(name,cfg):
    if END-time.monotonic()<250:raise TimeoutError('insufficient wall reserve for next complete arm')
    if shutil.disk_usage(R).free<4*2**30:raise RuntimeError('less than4GiB free before next private bank')
    a=R/name;a.mkdir();h.ROOT=a;h.WALL_END=END;h.children=[]
    for p in ('logs','raw','runtime/temp','qdrant'):(a/p).mkdir(parents=True)
    h.save('G0.json',cfg);h.save('processes.json',[])
    sampler=subprocess.Popen([sys.executable,'-B',str(R/'sample_resources.py'),str(a)],cwd=R,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    started=time.monotonic();error=None
    try:
        initial=h.OLD/'banks/initial';expected=h.read(h.OLD/'banks/INITIAL-RECEIPT.json')['sha256']
        shutil.copytree(initial,a/'qdrant/storage')
        assert all(h.sha(a/'qdrant/storage'/p)==v and (a/'qdrant/storage'/p).stat().st_nlink==1 for p,v in expected.items())
        h.save('bank-binding.json',dict(source=str(initial),initial_manifest_sha256=h.sha(h.OLD/'banks/INITIAL-RECEIPT.json'),files=len(expected),hashes_match=True,no_hardlinks=True))
        q=h.read(ASSETS/'qdrant/config.yaml');q['service'].update(http_port=49333,grpc_port=49334)
        for key,sub in [('storage_path','storage'),('snapshots_path','snapshots'),('temp_path','temp')]:q['storage'][key]=str(a/'qdrant'/sub)
        h.save('qdrant/config.yaml',q)
        commands=[]
        for role,file,port,flags in [('embedding','bge-small-zh-v1.5-f16.gguf',49181,['--embedding','-c','4096','-np','8']),('reranker','bge-reranker-base-q4_k_m.gguf',49182,['--reranking','-c','2048','-np','4'])]:
            commands.append((role,[str(ASSETS/'bin/llama-server.exe'),'-m',str(ASSETS/'models'/file),'--host','127.0.0.1','--port',str(port),'--no-webui','-t','4','-ngl','0',*flags,'-tb','4'],port,'/health'))
        commands.extend([('qdrant',[str(ASSETS/'bin/qdrant.exe'),'--config-path',str(a/'qdrant/config.yaml'),'--disable-telemetry'],49333,'/readyz'),
            ('judge',[sys.executable,'-B','-u',str(R/'mock_judge.py'),'--host','127.0.0.1','--port','49115','--output',str(a/'judge')],49115,'/health')])
        h.save('dependency-commands.json',commands)
        for role,cmd,port,path in commands:h.start(role,cmd,port,path)
        inputs=[json.loads(l) for l in (ASSETS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()]
        labels=[json.loads(l) for l in (ASSETS/'inputs/labels.jsonl').read_text('utf-8').splitlines()]
        h.arm_run('G',inputs,labels,cfg)
    except BaseException:error=traceback.format_exc()
    finally:
        try:h.stop_to(0)
        except BaseException:error=(error or '')+traceback.format_exc()
        free=[]
        for p in h.PORTS:
            try:
                with socket.socket() as s:s.bind(('127.0.0.1',p));free.append(p)
            except OSError:pass
        h.save('cleanup.json',dict(all_ports_free=free==h.PORTS,ports_free=free,retained_processes=len(h.children),elapsed_seconds=time.monotonic()-started))
        h.save('execution.json',dict(status='COMPLETE' if not error else 'FAILED_RETAINED',error=error,elapsed_seconds=time.monotonic()-started))
        try:sampler.wait(timeout=5)
        except subprocess.TimeoutExpired:sampler.kill();sampler.wait();error=(error or '')+'resource sampler required forced stop'
        h.save('sampler-closure.json',dict(pid=sampler.pid,exit_code=sampler.returncode))
    if error:raise RuntimeError(error)
    return summarize(a)
def run():
    assert not (R/'plan.json').exists(),'single-use controller'
    arms=[];pairs=[];status='FAILED_RETAINED';error=None
    try:
        configs=prepare()
        for name in ('A1','B1','B2','A2'):
            print('START '+name,flush=True);summary=run_arm(name,configs[name[0]]);arms.append(summary);save('progress.json',dict(completed=[a['arm'] for a in arms],elapsed_seconds=time.monotonic()-START));print('CLOSED '+name,flush=True)
            if not summary['passed']:status='STOP_CORRECTNESS';break
            if name=='B1':
                pairs.append(pair(arms[0],arms[1],'A1_then_B1'));save('first-pair-gate.json',pairs[-1])
                if not pairs[-1]['passed']:status='STOP_FIRST_PAIR_SCREEN';break
            if name=='A2':pairs.append(pair(arms[3],arms[2],'B2_then_A2'));status='PROMOTABLE_ENGINEERING_ONLY' if all(p['passed'] for p in pairs) else 'REJECTED_REVERSE_PAIR'
    except BaseException:error=traceback.format_exc()
    finally:
        result=dict(status=status,error=error,completed_arms=[a['arm'] for a in arms],arms=arms,pairs=pairs,elapsed_seconds=time.monotonic()-START,
            product_changes=0,formal_pairs=0,historical_D='attempt-02 D is historical reference only; no new D arm or formal comparison',
            limitations=['single configuration probe, not new formal acceptance','no dedicated cancellation/isolation/race suite; actual request/Do identity, full body and drain checked','sampling1s resource counters; no inference about unselected backend counterfactual queues'])
        save('round02-result.json',result);save(Path('../round02-result.json'),result)
    print(json.dumps(dict(status=status,completed=result['completed_arms'],pairs=pairs,error=error),ensure_ascii=False),flush=True)
    return 1 if error else 0
if __name__=='__main__':
    assert sys.argv[1:]==['run'];raise SystemExit(run())
