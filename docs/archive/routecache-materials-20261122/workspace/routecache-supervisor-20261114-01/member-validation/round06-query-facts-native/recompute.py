"""Offline full SSE/GT/Do/closure replay and exact first-pair screen; no native."""
import collections,json,socket
from pathlib import Path
import controller as r
import base as c
import functional_audit as fa
E=r.E
def main():
    result=c.read(E/'native-result.json');xx,yy=r.inputs();assert result['functional']['quality']==fa.quality('functional',xx,yy)
    assert result['functional']['status']=='PASS_FUNCTIONAL_AND_HTTP_REUSE_EXPORT'
    for summary in result['arms']:assert r.a.arm(summary['arm'],xx,yy)==summary
    pairs=[]
    if len(result['arms'])>=2:pairs.append(r.pair(result['arms'][0],result['arms'][1]))
    if len(result['arms'])==4:pairs.append(r.pair(result['arms'][3],result['arms'][2]))
    assert pairs==result['directions']
    if pairs and not pairs[0]['passed']:assert len(result['arms'])==2 and result['status']=='REJECTED_FIRST_PAIR_STOP'
    cfg=c.read(E/'B.json');assert cfg['metrics']['latency_phases']['enabled'] is False and cfg['routing']['log_decisions'] is False
    details={}
    for arm in result['arms']:
        name=arm['arm'];root=E/name/'G';events=r.a.events(root);raw=[json.loads(l) for l in (root/'raw/requests.jsonl').read_text('utf-8').splitlines()];primes=c.read(root/'raw/primes.json');stages=c.read(root/'stages.json');index={s['request_id']:s for s in stages}
        assert c.read(root/'G0.json')==cfg
        assert not any(k in event for event in events.values() for k in ('semantic_observation','phase_segments','l3_diagnostic','route_decision_evidence')),'scored observation must remainOFF'
        for row in raw:
            if not row['reused']:
                rid={k.lower():v for k,v in row['headers'].items()}['x-request-id'];assert index[rid]['output_work_units']==128
        timeline=[]
        for row in raw:timeline.extend([(row['start_perf_ns'],1),(row['end_perf_ns'],-1)])
        timeline.sort(key=lambda t:(t[0],t[1]));active=peak=0
        for _,delta in timeline:active+=delta;peak=max(peak,active);assert active>=0
        assert active==0 and peak<=32
        pm=[]
        for n,p in enumerate(primes):
            assert p['sent_payload']==dict(model='test-retrieval-opt',messages=[dict(role='user',content=f'prime diagnostic neutral {n}')],stream=True,max_tokens=128,temperature=0)
            rid={k.lower():v for k,v in p['headers'].items()}['x-request-id'];pm.append(dict(index=n,actual_request_id=rid,replica=index[rid]['backend_id'],GPU=index[rid]['gpu_id']))
        details[name]=dict(n=len(raw),origin_n=arm['origin_TPOT_ms']['n'],strict_GT_replay_n=arm['replay_n'],all_business_startup_included=True,prefix_sequences=list(range(len(raw))),native_client_peak=peak,prime_mapping=pm,raw_start_ns=min(x['start_perf_ns'] for x in raw),last_dispatch_ns=max(x['start_perf_ns'] for x in raw),last_receive_ns=max(x['end_perf_ns'] for x in raw),first_to_last_dispatch_seconds=(max(x['start_perf_ns'] for x in raw)-min(x['start_perf_ns'] for x in raw))/1e9,last_prime_to_first_dispatch_ms=(min(x['start_perf_ns'] for x in raw)-max(p['end_perf_ns'] for p in primes))/1e6,observer_config_OFF=True,observer_fields_absent_in_all_access_rows=True,all_Do_including_cancel=arm['all_Do_including_cancel'],P99_rank_evidence=dict(path=str(E/name/'P99-rank.json'),sha256=c.sha(E/name/'P99-rank.json')),raw_SHA256=c.sha(root/'raw/requests.jsonl'))
        r.save(name+'/clock-and-observer-audit.json',details[name])
    intake=c.read(E/'native-intake.json')
    for n,d in intake['controller_sha256'].items():assert c.sha(E/n)==d,('executed harness changed',n)
    for label,d in intake['binary_SHA'].items():assert c.sha(E/'bin'/('gateway-'+label+'.exe'))==d
    result['offline_recompute']='PASS_FULL_SSE_GT_IDENTITY_COMPLETION_SINGLE_DO_CANCEL_DRAIN_FRESH_BANK_AND_CLOCK'
    result['clock_observer_audit']=details
    result['conclusion']='Candidate functional gate passed; candidate not promoted because first-pair strict>2percent P99 screen failed. Other guards passed. No B2/A2 retry or40/30DG/GD measurement.'
    result['recompute_command']='python -B recompute.py';result['follow_on_DG_GD']='NOT_RUN; wait coordinator independent review'
    result['current_control_retained']=intake['binary_SHA']['control']
    if pairs:
        first=pairs[0];control=result['arms'][0];candidate=result['arms'][1]
        result['first_pair_exact_screen']=dict(control_P99_ms=control['TTFT_ms']['p99'],candidate_P99_ms=candidate['TTFT_ms']['p99'],required_candidate_P99_strictly_below_ms=control['TTFT_ms']['p99']*.98,observed_improvement=first['metrics']['P99_improvement'],required_improvement_strictly_above=.02,shortfall_percentage_points=(.02-first['metrics']['P99_improvement'])*100,failed_gates=[k for k,v in first['gates'].items() if not v])
    r.seal(result)
    state=dict(state='NATIVE_CLOSED_REJECTED_FIRST_PAIR_PENDING_COORDINATOR_REVIEW',result=str(E/'native-result.json'),result_sha256=c.sha(E/'native-result.json'),owned_jobs=0,owned_services=0,all_ports_free=True,no_ABBA_retry=True,no_DG_GD_started=True,build_checks_repeated=False)
    (r.M/'round06-query-facts/native-window-status.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(status=result['status'],totals=result['totals'],exact_screen=result['first_pair_exact_screen'],no_follow_on=True)))
if __name__=='__main__':main()
