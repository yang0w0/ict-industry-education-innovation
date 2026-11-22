"""Join gateway monotonic phase samples to this run's AIPerf request IDs."""
import csv,json,math,time
from pathlib import Path
from prepare import R,save
from analyze import analyze_arm,lines,stats,finite

TOP=['gateway_auth','gateway_parse','cache_exact','cache_semantic','queue_wait','dispatch','retry','upstream_headers','first_token']
SUB=['conn_wait','backend_queue','prefill','upstream_other']
PROXY=['decode','batch_wait','prefill_interference']

def main():
    started=time.perf_counter();plan=json.loads((R/'diagnostic-manifest.json').read_text('utf-8'))
    labels={x['session_id']:x for x in lines(R/'labels.jsonl')};inputs=list(lines(R/'inputs.jsonl'))
    result=[];flat=[];wall=[]
    for arm in plan['arms']:
        folder=R/'runs'/arm['name'];receipt=json.loads((folder/'receipt.json').read_text('utf-8'))
        assert receipt['state']=='complete' and receipt['export_complete']
        summary,requests=analyze_arm(arm,labels,inputs)
        logs={}
        for line in (folder/'gateway.log').read_text('utf-8').splitlines():
            if not line.startswith('{'):continue
            item=json.loads(line)
            if item.get('msg')=='request' and 'request_id' in item:
                assert item['request_id'] not in logs
                logs[item['request_id']]=item
        joined=[];semantic_rows=[]
        for req in requests:
            assert req['request_id'] in logs
            item=logs[req['request_id']];serialized=item.get('phase_segments')
            assert isinstance(serialized,dict) and serialized,req['request_id']
            segments={k.removesuffix('_ms'):v for k,v in serialized.items()}
            assert all(finite(v) and v>=0 for v in segments.values())
            own_ttft=item.get('first_visible_ttft_ms')
            if not finite(own_ttft) and finite(item.get('first_visible_ttft_ns')):own_ttft=item['first_visible_ttft_ns']/1e6
            coverage=sum(segments[k] for k in TOP if k in segments)/own_ttft if finite(own_ttft) and own_ttft>0 else None
            joined.append(dict(session_id=req['session_id'],cohort=req['cohort'],request_id=req['request_id'],segments=segments,
                gateway_ttft_ms=own_ttft,coverage_ratio=coverage,cached=req['cached']))
            observation=item.get('semantic_observation')
            if isinstance(observation,dict):
                durations={}
                for component,fields in [('admission',['wait_ns']),('embedding',['caller_ns','gate_wait_ns','shared_wait_ns','work_ns']),
                    ('vector',['caller_ns','gate_wait_ns','shared_wait_ns','work_ns']),('rerank',['caller_ns','gate_wait_ns','shared_wait_ns','work_ns'])]:
                    for field in fields:
                        value=observation.get(component,{}).get(field)
                        if finite(value):durations[component+'_'+field.removesuffix('_ns')+'_ms']=value/1e6
                semantic_rows.append(dict(session_id=req['session_id'],cohort=req['cohort'],reason=item.get('semantic_reason'),
                    durations=durations,observation=observation))
            for key,v in segments.items():flat.append(dict(arm=arm['name'],session_id=req['session_id'],cohort=req['cohort'],phase=key,ms=v))
        def aggregate(data,names):
            return {k:stats(x['segments'][k] for x in data if k in x['segments']) for k in names}
        tail=sorted([x for x in joined if finite(x['gateway_ttft_ms'])],key=lambda x:x['gateway_ttft_ms'],reverse=True)[:max(1,math.ceil(len(joined)*.01))]
        row=dict(name=arm['name'],primary_arm=arm['primary_arm'],n=len(joined),audit=summary['status'],
            phases=aggregate(joined,TOP),upstream_subphases=aggregate(joined,SUB),decode_proxies=aggregate(joined,PROXY),
            gateway_ttft_ms=stats(x['gateway_ttft_ms'] for x in joined),coverage_ratio=stats(x['coverage_ratio'] for x in joined),
            coverage_missing_cached=sum(x['coverage_ratio'] is None and x['cached'] for x in joined),
            coverage_missing_origin=sum(x['coverage_ratio'] is None and not x['cached'] for x in joined),
            slowest_one_percent=dict(n=len(tail),phases=aggregate(tail,TOP),subphases=aggregate(tail,SUB)),
            cohorts={c:dict(phases=aggregate([x for x in joined if x['cohort']==c],TOP)) for c in ['NEW','REPEAT']},
            aiperf_metrics=summary,timings=summary['timings'],cache_after=summary.get('cache_after'))
        names=sorted({k for x in semantic_rows for k in x['durations']})
        row['semantic_components']={k:stats(x['durations'][k] for x in semantic_rows if k in x['durations']) for k in names}
        import collections
        row['semantic_reasons_by_cohort']={c:dict(collections.Counter(x['reason'] or 'not_recorded' for x in semantic_rows if x['cohort']==c)) for c in ['NEW','REPEAT']}
        save(f'runs/{arm["name"]}/semantic-observations-audited.json',semantic_rows)
        result.append(row);wall.append(dict(arm=arm['name'],**summary['timings']));save(f'runs/{arm["name"]}/phases-audited.json',joined)
    save('diagnostic-summary.json',dict(arms=result,scope='Observer-enabled diagnostics only; excluded from primary improvements.',analysis_seconds=time.perf_counter()-started))
    with (R/'gateway-phases.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,['arm','session_id','cohort','phase','ms']);w.writeheader();w.writerows(flat)
    columns=sorted({k for row in wall for k in row})
    with (R/'diagnostic-phase-times.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,columns);w.writeheader();w.writerows(wall)
    print('DIAGNOSTIC_PHASES_JOINED',json.dumps([dict(arm=a['name'],n=a['n'],coverage_mean=a['coverage_ratio']['mean'],audit=a['audit']) for a in result]),flush=True)

if __name__=='__main__':main()
