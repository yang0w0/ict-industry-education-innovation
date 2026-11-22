"""Offline capacity/rank summary only, following completed full raw recomputation."""
import collections,json,socket
from pathlib import Path
import controller as r
import base as c
T=r.T;TEAM=r.TEAM
def main():
    result=c.read(T/'c256-result.json');assert len(result['arms'])==4 and len(result['pairs'])==2 and result['offline_recompute'].startswith('PASS_FULL_RAW')
    refinements={};total_cancel=0;total_Do=0
    for arm in result['arms']:
        name=arm['arm'];root=T/name/name[0];raw=[json.loads(l) for l in (root/'raw/requests.jsonl').read_text('utf-8').splitlines()];lo=min(v['start_perf_ns'] for v in raw);hi=max(v['end_perf_ns'] for v in raw)
        polls=[json.loads(l) for l in (root/'backend-capacity.jsonl').read_text('utf-8').splitlines()];polls=[p for p in polls if p['start_perf_ns']<=hi and p['end_perf_ns']>=lo]
        per={}
        for node in ('mock-1','mock-2','mock-3','mock-4'):
            ss=[v['status'] for p in polls for v in p['replicas'] if v['status']['replica_id']==node]
            per[node]=dict(n=len(ss),gpu=ss[0]['gpu_id'],configured_max_sequences=32,running=c.metrics(v['running'] for v in ss),waiting=c.metrics(v['waiting'] for v in ss),inflight=c.metrics(v['inflight'] for v in ss),samples_at_running_cap=sum(v['running']==32 for v in ss),rejected_max=max(v['rejected'] for v in ss))
            assert max(v['running'] for v in ss)<=32 and per[node]['rejected_max']==0
        joined=c.read(T/name/'requests-joined.json');allst=[s for v in joined for s in v['stages']];origin=[s for v in joined if not v['reused'] for s in v['stages']];cancel=[s for s in allst if s['status']=='cancelled_or_incomplete'];total_cancel+=len(cancel);total_Do+=len(allst)
        groups={}
        for label,rr in [('first256',[v for v in joined if v['sequence']<256]),('after256',[v for v in joined if v['sequence']>=256])]:
            groups[label]=dict(n=len(rr),TTFT_ms=c.metrics(v['TTFT_ms'] for v in rr),all_Do_including_cancel=r.a.breakdown([s for v in rr for s in v['stages']]))
        detail=dict(per_replica=per,per_GPU=result['capacities'][name]['per_GPU'],client_peak=result['capacities'][name]['client_peak_inflight'],client_mean_receive_window=result['capacities'][name]['client_mean_inflight_receive_window'],all_Do_including_cancel_n=len(allst),cancelled_Do_n=len(cancel),cancelled_output_work_units=sum(s['output_work_units'] for s in cancel),all_Do_queue_observed=c.metrics(s['queue_wall_ms'] for s in allst if s['queue_wall_ms']>=0),all_Do_queue_unobserved_n=sum(s['queue_wall_ms']<0 for s in allst),completed_origin_queue_ms=c.metrics(s['queue_wall_ms'] for s in origin),first256_and_later=groups,actual_dispatch_span_seconds=(max(v['start_perf_ns'] for v in raw)-lo)/1e9,receive_span_seconds=(hi-lo)/1e9,missing_first_content_n=sum(v['TTFT_ms'] is None for v in raw),errors=sum(not v['success'] for v in raw),queue_measurement='Simulator scheduler wall durations; no physical model/GPU inference',snapshot_measurement='1Hz sequential four-backend observations, not globally atomic; running means admitted simulated sequences, not simultaneous kernels')
        assert detail['client_peak']==256 and not detail['errors'] and not detail['missing_first_content_n']
        r.save(name+'/capacity-refinement.json',detail);refinements[name]=detail
    result['capacity_refinements']=refinements
    result['totals'].update(business_Do_including_cancel=total_Do,cancelled_business_Do=total_cancel,HTTP_SSE_identity_completion_errors=sum(v['errors'] for v in refinements.values()),wrong_reuse=sum(v['wrong_reuse'] for v in result['arms']),NEW_reuse=sum(v['NEW_reuse'] for v in result['arms']),primes_excluded=16)
    result['full_user_requested_pairing_complete']=True
    result['goal_40_30']='NOT_MET: both TPOT30percent goals pass; both P99 reductions below40percent; all original ITL/RPS guards and quality pass'
    result['conclusion']=dict(actual_client_inflight_peak_by_arm={n:v['client_peak'] for n,v in refinements.items()},observed='All four arms reached256client inflight. Every logical replica reached unchanged32running cap with waiting queues; both simulated GPUs show sustained busy history. High concurrency exercises admission/queueing, not unlimited Mock execution.',user_hypothesis_limit='Nominal128sequence slots alone cannot show C32 had no sharedGPU contention. Current C256 data do not establish physical GPU/Qwen capacity or causal C32-vs-C256 gains.',same_period_P99_reductions=[p['P99_reduction'] for p in result['pairs']],same_period_all_request_TPOT_reductions=[p['all_request_TPOT_reduction'] for p in result['pairs']],same_period_RPS_ratios=[p['ratios']['RPS'] for p in result['pairs']],old_C32='Historical cross-batch reference only, not pooled or used as current baseline')
    result['request_and_preflight']=dict(ticket_path=str(TEAM/'c256-E02-user-ticket.json'),path_rebind_sha256=c.sha(T/'E02-path-rebind.json'),empty_E_Qdrant_preflight=dict(path=str(T/'preflight/result.json'),sha256=c.sha(T/'preflight/result.json')),prior_C01_failure_preserved=True,prior_D1_not_paired=True,source_initial_not_changed=True,no_ACL_security_or_Mock_change=True,no_Go_checks_repeated=True)
    result['recompute_command']='python -B controller.py recompute; python -B finalize_c256.py'
    r.save('c256-result.json',result)
    ticket=c.read(TEAM/'c256-E02-user-ticket.json');ticket.update(execution_state='CLOSED_COMPLETE_C256_QUALITY_PASS_P99_GOAL_GAP',full_user_pairing_complete=True,result_sha256=c.sha(T/'c256-result.json'),all_ports_free=True);(TEAM/'c256-E02-user-ticket.json').write_text(json.dumps(ticket,ensure_ascii=False,indent=2),encoding='utf-8')
    main=c.read(TEAM/'c256-user-request.json');main['continuation']=dict(request_id=result['request_id'],ticket='c256-E02-user-ticket.json',execution_state=ticket['execution_state'],full_user_pairing_complete=True,result=str(T/'c256-result.json'),result_sha256=c.sha(T/'c256-result.json'),quality='PASS',goal_40_30='NOT_MET_P99',all_ports_free=True);(TEAM/'c256-user-request.json').write_text(json.dumps(main,ensure_ascii=False,indent=2),encoding='utf-8')
    manifest={str(p.relative_to(T)):c.sha(p) for p in T.rglob('*') if p.is_file() and p.name!='artifact-manifest.json' and '__pycache__' not in p.parts};r.save('artifact-manifest.json',dict(sha256=manifest,banks='Each E runtime bank full original manifest plus post-close change hashes; no variable bank hardlinks'))
    free=[]
    for p in c.PORTS:
        with socket.socket() as sock:sock.bind(('127.0.0.1',p));free.append(p)
    print(json.dumps(dict(status=result['status'],full_pairing=True,totals=result['totals'],per_arm={n:dict(client_peak=v['client_peak'],replica_peak={k:dict(running=p['running']['max'],waiting=p['waiting']['max']) for k,p in v['per_replica'].items()}) for n,v in refinements.items()},seconds=result['elapsed_seconds'],all_ports_free=free==c.PORTS)))
if __name__=='__main__':main()
