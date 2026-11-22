"""Offline checks between arms and final source-based diagnosis; no service calls."""
import collections,json,math
from pathlib import Path
import base as c
T=Path(__file__).resolve().parent
def save(n,x):
    p=T/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def breakdown(st):
    out=dict(n=len(st),GPUs=dict(collections.Counter(s['gpu_id'] for s in st)),replicas=dict(collections.Counter(s['backend_id'] for s in st)),statuses=dict(collections.Counter(s['status'] for s in st)),gpu_work={})
    for gpu in ('gpu-0','gpu-1'):
        ss=[s for s in st if s['gpu_id']==gpu]
        out['gpu_work'][gpu]=dict(n=len(ss),output_work_units=sum(s['output_work_units'] for s in ss),cancelled_output_work_units=sum(s['output_work_units'] for s in ss if s['status']=='cancelled_or_incomplete'),statuses=dict(collections.Counter(s['status'] for s in ss)),queue_ms=c.metrics(s['queue_wall_ms'] for s in ss if s['queue_wall_ms']>=0),first_content_ms=c.metrics(s['first_content_elapsed_ms'] for s in ss if s['first_content_elapsed_ms']>=0))
    return out
def rank(rows):
    rr=sorted(rows,key=lambda x:x['TTFT_ms']);q=(len(rr)-1)*.99;i=int(q);j=min(i+1,len(rr)-1)
    return dict(n=len(rr),linear_index_zero_based=q,p99=c.metrics(r['TTFT_ms'] for r in rr)['p99'],neighbors=[dict(index=k,sequence=rr[k]['sequence'],TTFT_ms=rr[k]['TTFT_ms'],reused=rr[k]['reused']) for k in sorted(set((max(0,i-1),i,j,min(len(rr)-1,j+1))))],ascending=[dict(sequence=r['sequence'],TTFT_ms=r['TTFT_ms'],reused=r['reused']) for r in rr])
def events(a):
    out={}
    if not (a/'logs/gateway.log').exists():return out
    for line in (a/'logs/gateway.log').read_text('utf-8').splitlines():
        if not line.startswith('{'):continue
        v=json.loads(line)
        if v.get('msg')=='request':
            rid=v['request_id'];assert rid not in out;out[rid]=v
    return out
def arm(name,inputs,labels):
    side=name[0];a=T/name/side
    raw=[json.loads(l) for l in (a/'raw/requests.jsonl').read_text('utf-8').splitlines()];primes=c.read(a/'raw/primes.json');saved={r['sequence']:r for r in c.read(a/'requests-audited.json')};stages=c.stages(a);index=collections.defaultdict(list)
    for st in stages:index[st['request_id']].append(st)
    assert sorted(r['sequence'] for r in raw)==list(range(len(raw))) and len(saved)==len(raw)
    ev=events(a);allids=set();checked=[];joined=[];primeids=set()
    for n,r in enumerate(primes):
        expected=c.model_payload(dict(model='test-retrieval-opt',messages=[dict(role='user',content=f'prime diagnostic neutral {n}')],stream=True,max_tokens=128,temperature=0),side)
        assert r['sent_payload']==expected;c.audit(r,None,expected,side);assert r['success'] and not r['reused']
        rid={k.lower():v for k,v in r['headers'].items()}['x-request-id'];ss=index[rid];assert len(ss)==1 and ss[0]['status']=='completed' and ss[0]['output_work_units']==128
        if side=='D':assert ss[0]['backend_id']==f'mock-{n+1}'
        primeids.add(rid);allids.add(rid);checked.append(dict(prime=n,actual_request_id=rid,backend_id=ss[0]['backend_id'],gpu_id=ss[0]['gpu_id'],TTFT_ms=r['TTFT_ms'],stage=ss[0]))
    for r in sorted(raw,key=lambda x:x['sequence']):
        seq=r['sequence'];expected=c.model_payload(inputs[seq]['payload'],side);assert r['sent_payload']==expected;c.audit(r,labels[seq],expected,side)
        assert r['success'] and not r['wrong_reuse'] and not r['NEW_reuse'] and r['response_models'] and set(r['response_models'])<={c.MODEL,expected['model']}
        for field in ('TTFT_ms','TPOT_ms','mean_ITL_ms','correct_reuse','actual_input_units','expected_input_units','nonmodel_parameters_sha256','messages_sha256'):assert r[field]==saved[seq][field],(name,seq,field)
        rid={k.lower():v for k,v in r['headers'].items()}['x-request-id'];assert rid not in allids;allids.add(rid);ss=index[rid];assert len(ss)<=1
        if not r['reused']:
            assert len(ss)==1 and ss[0]['status']=='completed' and ss[0]['output_work_units']==128
            assert r['response_ids']==[f"chatcmpl-mock-{ss[0]['backend_id']}-{rid}"]
        if side=='D':assert not r['reused'] and ss[0]['backend_id']==f'mock-{seq%4+1}'
        for s in ss:
            i=int(s['backend_id'].split('-')[-1]);assert s['gpu_id']==('gpu-0' if i<=2 else 'gpu-1') and s['status'] in ('completed','cancelled_or_incomplete') and 0<=s['output_work_units']<=128
        e=ev.get(rid,{})
        joined.append(dict(sequence=seq,actual_request_id=rid,cohort=r['cohort'],reused=r['reused'],correct_reuse=r['correct_reuse'],TTFT_ms=r['TTFT_ms'],TPOT_ms=r['TPOT_ms'],Do_started=bool(ss),stages=ss,gateway_observation={k:e.get(k) for k in ('semantic_overlap_do_calls','semantic_overlap_do_start_elapsed_ns','semantic_overlap_do_return_elapsed_ns','semantic_overlap_work_released_elapsed_ns','semantic_query_ms','semantic_reason','first_visible_ttft_ms','request_execution_selected_outcome','request_execution_lookup_joined')}))
    assert set(index)<=allids
    if side=='G':
        assert set(ev)==allids
        for rid in allids:assert ev[rid]['semantic_overlap_do_calls']==len(index[rid]) and ev[rid]['semantic_overlap_work_released_elapsed_ns'] is not None,(name,rid,'Do/lifecycle')
    final=c.read(a/'backend-final.json');initial=c.read(a/'backend-initial.json')
    for f,i in zip(final,initial):
        assert c.idle(f) and f['dropped_stage_logs']==f['failed']==f['rejected']==0 and i['completed']==i['cancelled']==i['failed']==i['generated_work_units']==0
        ss=[s for s in stages if s['backend_id']==f['replica_id']]
        assert f['completed']==sum(s['status']=='completed' for s in ss) and f['cancelled']==sum(s['status']=='cancelled_or_incomplete' for s in ss) and f['generated_work_units']==sum(s['output_work_units'] for s in ss)
    closes=c.read(a/'closures.json');shared=c.read(a/'shared-closure.json');cleanup=c.read(a/'cleanup.json')
    assert all(not x['forced'] and x['exit_code'] in (0,3221225786) for x in closes) and not shared['forced'] and shared['exit_code']==0 and shared['job_after']['active_processes']==0 and cleanup['all_ports_free']
    origin=[r for r in raw if not r['reused']];span=(max(r['end_perf_ns'] for r in raw)-min(r['start_perf_ns'] for r in raw))/1e9
    summary=dict(arm=name,variant=side,n=len(raw),TTFT_ms=c.metrics(r['TTFT_ms'] for r in raw),all_request_TPOT_ms=c.metrics(r['TPOT_ms'] for r in raw),origin_TPOT_ms=c.metrics(r['TPOT_ms'] for r in origin),origin_ITL_ms=c.metrics(r['mean_ITL_ms'] for r in origin),RPS=len(raw)/span,receive_seconds=span,replay_n=sum(r['correct_reuse'] for r in raw),wrong_reuse=0,NEW_reuse=0,errors=0,status='PASS_ENGINEERING_ONLY')
    report=c.read(T/name/'summary.json')
    for k,v in summary.items():assert report[k]==v,(name,k)
    bank=dict(required=side=='G',backend_initial_zero=True,source_bank_connected=False)
    writes=dict(applicable=False,reason='Direct D has no gateway/cache services')
    if side=='G':
        binding=c.read(a/'bank-binding.json');assert binding['files']==1327 and binding['all_hashes_match'] and binding['no_hardlinks'] and binding['initial_map']==c.read(c.h.OLD/'banks/INITIAL-RECEIPT.json')['sha256']
        assert c.read(a/'G0.json')==c.read(T/name/'config.json')
        before=c.read(a/'cache-before.json');after=c.read(a/'cache-after.json');sl=after['semantic_l3'];drain=c.read(a/'drain.json')
        assert before['lookups']==before['hits']==before['stores']==0 and before['semantic_l3']['stage1_index']['entries']==before['semantic_l3']['vectorwarm_entries']==33000
        assert sl['lookups']==len(raw)+4 and sl['hits']==summary['replay_n'] and after['store_errors']==0
        assert drain['pending_semantic_tasks']==drain['active_work_after_join']==drain['profile_failures_during_drain']==0 and drain['worker_joined'] and not drain['forced_cancel']
        bank.update(files=1327,full_manifest_matches=True,no_hardlinks=True,initial_stage1_vectorwarm=33000,read_only=False,binding_sha256=c.sha(a/'bank-binding.json'),private_mutations_pointer=str(a/'bank-after.json'))
        writes=dict(applicable=True,preclose_semantic_counters={k:sl[k] for k in ('lookups','hits','stores','dropped_profiles','failures','timeouts','vectorwarm_entries','vectorwarm_errors')},top_level_store_admissions=after['stores'],reported_points_before=c.read(a/'collection-before.json')['result']['points_count'],reported_points_after_drain=c.read(a/'collection-after-drain.json')['result']['points_count'],drain=drain,exact_final_store_count='UNKNOWN',point_delta_not_proven_exact_writes=True,full_profile_counter_pointer=str(a/'cache-after.json'))
    save(name+'/P99-rank.json',rank(raw));save(name+'/prime-mapping.json',checked);save(name+'/requests-joined.json',joined)
    subsets={}
    for label,rows in [('first32',[r for r in joined if r['sequence']<32]),('after32',[r for r in joined if r['sequence']>=32])]:
        subsets[label]=dict(n=len(rows),TTFT_ms=c.metrics(r['TTFT_ms'] for r in rows),all_Do_including_cancel=breakdown([s for r in rows for s in r['stages']]))
        save(name+'/'+label+'.json',dict(**subsets[label],requests=rows))
    details=dict(quality='PASS',all_Do_including_prime=breakdown(stages),all_business_Do_including_cancel=breakdown([s for s in stages if s['request_id'] not in primeids]),cache_replay_Do=breakdown([s for r in joined if r['reused'] for s in r['stages']]),business_without_Do=sum(not r['Do_started'] for r in joined),initial_state=bank,writes_and_profiles=writes,closure=dict(dependencies=closes,shared=shared,cleanup=cleanup),final_backend_resources=final,identity_transport_protocol='PASS; full original SSE packets audited; synthetic origin x not semantic answer proof')
    save(name+'/audit.json',details)
    summary.update(quality='PASS',prime_mapping=checked,all_Do_including_cancel=details['all_business_Do_including_cancel'],first32=subsets['first32'],after32=subsets['after32'],initial_state=bank,writes_and_profiles=writes,evidence={k:dict(path=str(p),sha256=c.sha(p)) for k,p in dict(raw_requests=a/'raw/requests.jsonl',raw_prime=a/'raw/primes.json',stages=a/'stages.json',rank=T/name/'P99-rank.json',audit=T/name/'audit.json',joined=T/name/'requests-joined.json',shared_closure=a/'shared-closure.json').items()})
    save(name+'/audited-summary.json',summary);return summary
def pair(d,g):
    p99=1-g['TTFT_ms']['p99']/d['TTFT_ms']['p99'];tpot=1-g['all_request_TPOT_ms']['mean']/d['all_request_TPOT_ms']['mean'];ratios=dict(origin_TPOT=g['origin_TPOT_ms']['mean']/d['origin_TPOT_ms']['mean'],origin_ITL=g['origin_ITL_ms']['mean']/d['origin_ITL_ms']['mean'],RPS=g['RPS']/d['RPS'])
    goals=dict(P99_ge_40pct=p99>=.40,all_request_mean_TPOT_ge_30pct=tpot>=.30);guards=dict(origin_TPOT_le_1p02=ratios['origin_TPOT']<=1.02,origin_ITL_le_1p02=ratios['origin_ITL']<=1.02,RPS_ge_p98=ratios['RPS']>=.98)
    return dict(D=d['arm'],G=g['arm'],samples=dict(D=d['n'],G=g['n'],D_origin=d['origin_TPOT_ms']['n'],G_origin=g['origin_TPOT_ms']['n']),D_P99_ms=d['TTFT_ms']['p99'],G_P99_ms=g['TTFT_ms']['p99'],D_based_P99_target_line_ms=d['TTFT_ms']['p99']*.60,P99_reduction=p99,all_request_TPOT_reduction=tpot,P99_gap_percentage_points=max(0,.40-p99)*100,TPOT_gap_percentage_points=max(0,.30-tpot)*100,P99_excess_above_target_ms=max(0,g['TTFT_ms']['p99']-d['TTFT_ms']['p99']*.60),ratios=ratios,goals=goals,guardrails=guards,quality=d['quality']==g['quality']=='PASS',passed=all(goals.values()) and all(guards.values()) and d['quality']==g['quality']=='PASS',formal_pair=False)
def diagnosis(p):
    name=p['G'];rows=c.read(T/name/'requests-joined.json');line=p['D_based_P99_target_line_ms'];over=[r for r in rows if r['TTFT_ms']>line];rr=sorted(rows,key=lambda r:r['TTFT_ms']);n=len(rr);q=(n-1)*.99;lo=math.floor(q);hi=math.ceil(q);below=n-len(over)
    # Exact interpolation makes a tail-count rule insufficient by one sample.
    lower=max(0,lo+1-below);boundary=max(0,hi+1-below)
    def replaced(k,value):return c.metrics([r['TTFT_ms'] for r in rr[:n-k]]+[value]*k)['p99']
    optimistic=lower if replaced(lower,0)<=line else boundary
    assert replaced(optimistic,0)<=line and (optimistic==0 or replaced(optimistic-1,0)>line)
    assert replaced(boundary,line)<=line
    ledger=[]
    for r in sorted(over,key=lambda r:r['TTFT_ms'],reverse=True):
        e=r['gateway_observation'];ss=r['stages'];engine=ss[0]['first_content_elapsed_ms'] if ss else None
        category='HIT_semantic_query_over_line' if r['reused'] and isinstance(e['semantic_query_ms'],(int,float)) and e['semantic_query_ms']>line else 'origin_engine_first_content_over_line' if not r['reused'] and engine is not None and engine>line else 'client_over_line_not_localized_by_single_measured_stage'
        ledger.append(dict(**r,excess_ms=r['TTFT_ms']-line,path='HIT_or_MERGED' if r['reused'] else 'origin',batch='first32' if r['sequence']<32 else 'after32',engine_first_content_ms=engine,observed_category=category))
    groups={}
    for label,rs in [('all',rows),('first32',[r for r in rows if r['sequence']<32]),('after32',[r for r in rows if r['sequence']>=32]),('HIT_or_MERGED',[r for r in rows if r['reused']]),('origin',[r for r in rows if not r['reused']])]:
        oo=[r for r in rs if r['TTFT_ms']>line];groups[label]=dict(n=len(rs),over_line=len(oo),over_fraction=len(oo)/len(rs) if rs else None,TTFT_ms=c.metrics(r['TTFT_ms'] for r in rs),over_Do_including_cancel=breakdown([s for r in oo for s in r['stages']]))
    out=dict(pair=dict(D=p['D'],G=name),line_ms=line,over_line=len(over),over_line_denominator=n,groups=groups,P99_rank=rank(rows),crossing_arithmetic=dict(optimistic_minimum_crossings=optimistic,optimistic_definition='minimum above-line requests changed to zero, largest values replaced first; theoretical lower bound, not a strategy or measurement',sufficient_crossings_if_changed_only_to_boundary=boundary,boundary_definition='smallest number of largest values moved exactly to D*.60 so recomputed linear P99<=line',boundary_recomputed_P99_ms=replaced(boundary,line),remaining_allowed_above_line_at_boundary=n-hi-1,linear_quantile_index=q),observed_categories=dict(collections.Counter(r['observed_category'] for r in ledger)),localization_limit='Stage durations expose measured spans; exceedance categories do not prove an implementation cause or counterfactual optimization benefit',all_over_line_requests=ledger)
    save(name+'/over-line-diagnosis.json',out);return {k:v for k,v in out.items() if k not in ('all_over_line_requests','P99_rank')}
