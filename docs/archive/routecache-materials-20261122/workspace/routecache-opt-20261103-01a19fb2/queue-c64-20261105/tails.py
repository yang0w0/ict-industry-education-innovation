"""Same-request queue attribution from already closed B24 evidence only."""
import bisect
from collections import Counter,defaultdict
import csv
import gzip
import json
import math
from pathlib import Path
import statistics
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
from helpers import sha,save,utc


def stats(values):
    x=sorted(v for v in values if type(v) in (int,float))
    if not x:return {'count':0,'avg':None,'p50':None,'p90':None,'p95':None,'p99':None,'max':None}
    return {'count':len(x),'avg':statistics.fmean(x),'min':x[0],
            **{f'p{q}':x[math.ceil(q/100*len(x))-1] for q in (50,90,95,99)},'max':x[-1]}


def read(p):return json.loads(Path(p).read_text('utf-8'))


def main():
    records=[];summaries=[];bindings={}
    for index in (2,3,5,8,9,12):
        batch=BASE/f'ov05/a{index:02d}/batches/c064-gateway'
        path=BASE/f'overhead-c64-20261105/arm-{index:02d}/requests.csv'
        with path.open(encoding='utf-8-sig',newline='') as f:detail=list(csv.DictReader(f))
        selected={r['response_request_id']:r for r in detail}
        access={}
        logfile=batch/'native/gateway.stdout.log.gz'
        for line in gzip.open(logfile,'rt',encoding='utf-8'):
            try:d=json.loads(line)
            except json.JSONDecodeError:continue
            if d.get('msg')=='request' and d.get('request_id') in selected:access[d['request_id']]=d
        physical=read(batch/'backend-cost-verification.json')
        backend={r['request_id']:r for r in physical['requests'] if not r.get('is_prime')}
        resource=[json.loads(line) for line in (batch/'resources.jsonl').read_text('utf-8').splitlines()]
        polls=sorted((r['mock_poll_end_unix_ns'],r) for r in resource if type(r.get('mock_poll_end_unix_ns')) is int)
        polltimes=[r[0] for r in polls]
        events=[]
        for rid,row in access.items():
            for attempt in (row.get('gateway_observation') or {}).get('attempts',[]):
                start=attempt['adapter_dispatch']['unix_ns']
                released=row.get('semantic_overlap_work_released_elapsed_ns')
                if type(released) is int:
                    events.extend([(start,1),(row['handler_enter_unix_ns']+released,-1)])
        events.sort();times=[];counts=[];live=0
        for when,delta in events:
            live+=delta;times.append(when);counts.append(live)
        arm=[]
        slow_ids={r['response_request_id'] for r in sorted(detail,key=lambda r:float(r['ttft_ms']),reverse=True)[:math.ceil(len(detail)*.01)]}
        for rid,r in selected.items():
            a=access[rid];b=backend[rid];p=a.get('phase_segments') or {};g=a.get('gateway_observation') or {}
            attempts=g.get('attempts') or [];dispatch=attempts[0]['adapter_dispatch'] if attempts else None
            raw=b['raw_stage_records'];stage=raw[0] if len(raw)==1 else {}
            start=dispatch['unix_ns'] if dispatch else None
            j=bisect.bisect_right(polltimes,start)-1 if start is not None else -1
            local=counts[bisect.bisect_right(times,start)-1] if start is not None else None
            sample=polls[j][1] if j>=0 else {}
            first=stage.get('first_content_elapsed_ms');prefill=stage.get('prefill_end_elapsed_ms')
            qrule=stage.get('queue_rule_ms')
            row={'arm':index,'request_id':rid,'client_uuid':r['client_uuid'],'cohort':r['cohort'],'cache_path':r['path'],
                 'slowest_one_percent':rid in slow_ids,'client_TTFT_ms':float(r['ttft_ms']),
                 'gateway_pre_dispatch_ms':dispatch['elapsed_ns']/1e6 if dispatch else None,
                 'gateway_staged_dispatch_wait_ms':a.get('request_execution_dispatch_wait_ns')/1e6 if type(a.get('request_execution_dispatch_wait_ns')) is int else None,
                 'gateway_queue_observed_ms':p.get('queue_wait_ms'),'connection_wait_ms':a.get('conn_wait_ms'),
                 'backend_queue_rule_ms':qrule,'backend_queue_wall_ms':stage.get('queue_wall_ms'),
                 'backend_prefill_wall_ms':stage.get('prefill_wall_ms'),
                 'backend_post_prefill_to_first_content_ms':first-prefill if type(first) in (float,int) and type(prefill) in (float,int) else None,
                 'gateway_first_token_after_headers_ms':p.get('first_token_ms'),
                 'semantic_query_rounded_ms':a.get('semantic_query_ms'),'semantic_reason':a.get('semantic_reason'),
                 'stage1_dispatch_verdict':a.get('request_execution_stage1_verdict'),
                 'dispatch_unix_ns':start,'decision_pressure_proxy':a.get('queue_pressure_at_decision'),
                 'active_local_Do_to_release_proxy':local,'sampled_remote_inflight':sample.get('mock_running'),
                 'remote_sample_age_ms':(start-polls[j][0])/1e6 if j>=0 else None,
                 'actual_remote_inflight_at_entry':None,
                 'queue_rule_capped':qrule==800,'Do_calls':b.get('Do_calls'),
                 'backend_units':b.get('executed_Mock_units'),'unused_HIT_backend_calls':len(raw) if r['cache_status']=='HIT' else 0}
            arm.append(row);records.append(row)
        for group,values in [('ALL',arm),('SLOWEST_1_PERCENT',[r for r in arm if r['slowest_one_percent']]),
                             ('MISS',[r for r in arm if r['cache_path']=='MISS'])]:
            summaries.append({'arm':index,'group':group,'requests':len(values),
                'paths':dict(Counter(r['cache_path'] for r in values)),
                'cohorts':dict(Counter(r['cohort'] for r in values)),
                'reasons':dict(Counter(r['semantic_reason'] for r in values)),
                'dispatch_verdict':dict(Counter(r['stage1_dispatch_verdict'] for r in values)),
                'capped_queue':sum(r['queue_rule_capped'] for r in values),
                'phases':{name:stats([r[name] for r in values]) for name in (
                    'client_TTFT_ms','gateway_pre_dispatch_ms','gateway_staged_dispatch_wait_ms','gateway_queue_observed_ms',
                    'connection_wait_ms','backend_queue_wall_ms','backend_prefill_wall_ms',
                    'backend_post_prefill_to_first_content_ms','semantic_query_rounded_ms',
                    'active_local_Do_to_release_proxy','sampled_remote_inflight','remote_sample_age_ms')}})
        for source in (path,logfile,batch/'backend-cost-verification.json',batch/'resources.jsonl'):bindings[str(source)]=sha(source)
    with (HERE/'queue-requests.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    save(HERE/'queue-tail-evidence.json',{'at_utc':utc(),'sources':bindings,'summaries':summaries,
        'definition':'Each arm top ceil(N*1%) by actual per-request first-content TTFT; no trimming, source timings unchanged',
        'occupancy_limits':'Actual entry I unavailable. Local actual Do-to-release occupancy is a proxy. Remote gauge is a prior sampled value with age; cross-process epoch only correlates samples, never measures stage duration.',
        'clocks':'All stage durations are original same-request monotonic boundaries. No population quantile subtraction or additive overlapping phases.',
        'Mock_semantics':'Frozen source queueDelay is computed once from inflight.Add(1), then Sleep(queueDelay); later exits do not shorten existing sleep.'})
    for s in summaries:
        if s['group']=='SLOWEST_1_PERCENT':
            print(json.dumps(s,ensure_ascii=True))


if __name__=='__main__':main()
