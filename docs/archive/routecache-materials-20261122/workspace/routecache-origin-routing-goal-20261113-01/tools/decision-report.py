"""Produce the final Chinese receipt from already recomputed native samples."""
import argparse
import csv
import json
from pathlib import Path
from recompute import percentile, stats
from health_ledger_v2 import drain_from_log,strict_stop

ROOT=Path(__file__).resolve().parents[1]


def read(p):return json.loads(p.read_text('utf-8-sig'))


def pool(arms):
    rows=[];duration=0;binaries=set();mocks=set();stop_checks=[];pending=[]
    origin_itl=[];replay_itl=[];repeat=correct_l3=other_source=0
    for p in arms:
        face='baseline' if (p/'baseline').exists() else 'gateway'
        export=read(p/face/'aiperf/profile_export_aiperf.json')
        receipt=read(p/face/'receipt.json')
        binaries.add(receipt['gateway_sha256']);mocks.add(receipt['mock_sha256'])
        assert read(p/face/'analysis.json')['all_checks_pass'], 'original analysis gates failed'
        if face=='gateway':
            ack=p/'semantic-shutdown-ack.json'
            d=read(ack) if ack.exists() else drain_from_log(p/face/'instance/gateway.log')[0]
            d=d or {}
            pending.append(d.get('pending_semantic_tasks'))
            stop_checks.append(strict_stop(d) if d else None)
        with (p/face/'aiperf/profile_export.jsonl').open(encoding='utf-8-sig') as f:
            samples=[json.loads(line) for line in f if line.strip()]
        assert samples and all(x['metrics']['time_to_first_token']['unit']=='ms' and
            x['metrics']['time_to_first_token']['value']>=0 for x in samples)
        for x in samples:
            m=x['metrics'].get('inter_token_latency',{})
            if m.get('value') is not None:assert m.get('unit')=='ms' and m['value']>=0
        audited=read(p/face/'requests-audited.json')
        byid={x['client_request_id']:x for x in audited}
        assert len(byid)==len(audited)==len(samples)
        assert set(byid)=={x['metadata']['x_request_id'] for x in samples}
        for x in samples:
            a=byid[x['metadata']['x_request_id']];v=x['metrics'].get('inter_token_latency',{}).get('value')
            repeat+=a['cohort']=='REPEAT';correct_l3+=a['correct_l3_hit']
            if a['cache_status'] in ('HIT','MERGED'):replay_itl.append(v)
            elif a['generated_origin']:origin_itl.append(v)
            else:other_source+=1
        rows+=samples
        duration+=len(samples)/export['request_throughput']['avg']
    ttft=[x['metrics']['time_to_first_token']['value'] for x in rows]
    itl=[x['metrics'].get('inter_token_latency',{}).get('value') for x in rows]
    assert len(binaries)==1,'mixed builds must not be pooled'
    assert len(mocks)==1,'mixed Mock builds must not be pooled'
    return dict(ttft=stats(ttft),native_tpot_ms=stats(itl),rps=len(rows)/duration if duration else None,
                native_itl_valid_n=sum(v is not None for v in itl),native_itl_missing_n=sum(v is None for v in itl),
                origin_only_native_tpot_ms=stats(origin_itl),replay_native_tpot_ms=stats(replay_itl),
                origin_request_n=len(origin_itl),origin_itl_missing_n=sum(v is None for v in origin_itl),
                replay_request_n=len(replay_itl),replay_itl_missing_n=sum(v is None for v in replay_itl),
                replay_zero_itl=sum(v==0 for v in replay_itl),unclassified_response_source_n=other_source,
                repeat_n=repeat,all_n=len(rows),repeat_fraction=repeat/len(rows),
                correct_L3=dict(n=correct_l3,all_denominator=len(rows),repeat_denominator=repeat,
                    fraction_all=correct_l3/len(rows),fraction_REPEAT=correct_l3/repeat if repeat else None),
                gateway_sha256=next(iter(binaries)),mock_sha256=next(iter(mocks)),samples=ttft,
                current_zero_queue_stop_all=all(stop_checks) if stop_checks and None not in stop_checks else None,
                pending_semantic_tasks=pending,
                health_note='Original gates and current strict zero-queue stop are separate; metric improvements do not waive health')


def compare(batch,pairs):
    result=[]
    for control,candidate in pairs:
        r0=pool([batch/control]);r1=pool([batch/candidate])
        assert r0['gateway_sha256']==r1['gateway_sha256']
        assert r0['mock_sha256']==r1['mock_sha256']
        result.append(dict(control=control,candidate=candidate,R0_p99=r0['ttft']['p99'],R1_p99=r1['ttft']['p99'],
                           reduction_pct=100*(1-r1['ttft']['p99']/r0['ttft']['p99']),
                           R0_rps=r0['rps'],R1_rps=r1['rps'],
                           R0_mean_tpot=r0['native_tpot_ms']['mean'],R1_mean_tpot=r1['native_tpot_ms']['mean'],
                           R0_origin_mean_tpot=r0['origin_only_native_tpot_ms']['mean'],R1_origin_mean_tpot=r1['origin_only_native_tpot_ms']['mean'],
                           R0_repeat_fraction=r0['repeat_fraction'],R1_repeat_fraction=r1['repeat_fraction'],
                           R0_correct_L3=r0['correct_L3'],R1_correct_L3=r1['correct_L3'],
                           R0_pending=r0['pending_semantic_tasks'],R1_pending=r1['pending_semantic_tasks'],
                           R0_zero_queue_stop=r0['current_zero_queue_stop_all'],R1_zero_queue_stop=r1['current_zero_queue_stop_all'],
                           mean_tpot_reduction_pct=100*(1-r1['native_tpot_ms']['mean']/r0['native_tpot_ms']['mean'])))
    r0=pool([batch/c for c,_ in pairs]);r1=pool([batch/c for _,c in pairs])
    return dict(pairs=result,pooled=dict(R0={k:v for k,v in r0.items() if k!='samples'},
                                        R1={k:v for k,v in r1.items() if k!='samples'},
                                        reduction_pct=100*(1-r1['ttft']['p99']/r0['ttft']['p99'])))


def target(batch,baseline,candidate):
    b=pool([batch/x for x in baseline]);r=pool([batch/x for x in candidate]);threshold=.6*b['ttft']['p99']
    assert b['gateway_sha256']==r['gateway_sha256']
    assert b['mock_sha256']==r['mock_sha256']
    return dict(baseline_arms=baseline,candidate_arms=candidate,B={k:v for k,v in b.items() if k!='samples'},
                R1={k:v for k,v in r.items() if k!='samples'},target_ms=threshold,
                achieved=r['ttft']['p99']<=threshold,reduction_pct=100*(1-r['ttft']['p99']/b['ttft']['p99']),
                native_mean_tpot_reduction_pct=100*(1-r['native_tpot_ms']['mean']/b['native_tpot_ms']['mean']),
                proxy_minimum_40_30=(r['ttft']['p99']<=threshold and r['native_tpot_ms']['mean']<=.7*b['native_tpot_ms']['mean']),
                proxy_stretch_50_40=(r['ttft']['p99']<=.5*b['ttft']['p99'] and r['native_tpot_ms']['mean']<=.6*b['native_tpot_ms']['mean']),
                baseline_kind='same-build cache-off round_robin gateway B, NOT formal direct upstream D',
                over_target=sum(x>threshold for x in r['samples']),n=len(r['samples']),
                over_target_fraction=sum(x>threshold for x in r['samples'])/len(r['samples']),
                basis='linear interpolation on pooled native per-request ms samples, never averages of round P99s')


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('batch',type=Path);ap.add_argument('--pairs',nargs='+',required=True)
    ap.add_argument('--baseline',nargs='*');ap.add_argument('--candidate',nargs='*');ap.add_argument('--out',default='DECISION-METRICS.json');args=ap.parse_args()
    pairs=[p.split(':') for p in args.pairs];r=compare(args.batch,pairs)
    if args.baseline:r['contest_target']=target(args.batch,args.baseline,args.candidate)
    output=(args.batch/args.out).resolve();assert output.is_relative_to(args.batch.resolve())
    output.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(r,ensure_ascii=False))
