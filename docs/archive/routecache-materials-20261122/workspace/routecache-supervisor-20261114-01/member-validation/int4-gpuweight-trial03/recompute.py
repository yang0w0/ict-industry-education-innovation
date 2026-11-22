"""Offline full SSE/GT, stage/cancel, quantile and closure recomputation."""
import collections,hashlib,json,math,socket,time
from pathlib import Path
import base as c
from trial import pair
T=Path(__file__).resolve().parent
def save(n,x):
    p=T/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def count(st):return dict(collections.Counter(x['gpu_id'] for x in st))
def breakdown(st):
    gpu_work={}
    for gpu in ('gpu-0','gpu-1'):
        rows=[x for x in st if x['gpu_id']==gpu]
        gpu_work[gpu]=dict(n=len(rows),statuses=dict(collections.Counter(x['status'] for x in rows)),output_work_units=sum(x['output_work_units'] for x in rows),cancelled_output_work_units=sum(x['output_work_units'] for x in rows if x['status']=='cancelled_or_incomplete'),queue_ms=c.metrics(x['queue_wall_ms'] for x in rows if x['queue_wall_ms']>=0),first_content_ms=c.metrics(x['first_content_elapsed_ms'] for x in rows if x['first_content_elapsed_ms']>=0))
    return dict(n=len(st),GPUs=count(st),gpu_work=gpu_work,replicas=dict(collections.Counter(x['backend_id'] for x in st)),statuses=dict(collections.Counter(x['status'] for x in st)),output_work_units=sum(x['output_work_units'] for x in st),cancelled_output_work_units=sum(x['output_work_units'] for x in st if x['status']=='cancelled_or_incomplete'))
def rank(vals):
    rows=sorted(vals,key=lambda r:r['TTFT_ms']);q=(len(rows)-1)*.99;i=int(q)
    return dict(n=len(rows),linear_index_zero_based=q,lower_sequence=rows[i]['sequence'],lower_ms=rows[i]['TTFT_ms'],upper_sequence=rows[min(i+1,len(rows)-1)]['sequence'],upper_ms=rows[min(i+1,len(rows)-1)]['TTFT_ms'],p99=c.metrics(r['TTFT_ms'] for r in rows)['p99'],descending=[dict(sequence=r['sequence'],TTFT_ms=r['TTFT_ms'],reused=r['reused']) for r in reversed(rows)])
def arm(name,inputs,labels):
    a=T/name/'G';raw=[json.loads(l) for l in (a/'raw/requests.jsonl').read_text('utf-8').splitlines()];primes=c.read(a/'raw/primes.json');saved=c.read(a/'requests-audited.json');saved={r['sequence']:r for r in saved};stages=c.stages(a);index=collections.defaultdict(list)
    for st in stages:index[st['request_id']].append(st)
    assert len(raw)==len(saved) and sorted(x['sequence'] for x in raw)==list(range(len(raw)))
    binding=c.read(a/'bank-binding.json');assert binding['files']==1327 and binding['all_hashes_match'] and binding['no_hardlinks']
    original=c.read(c.h.OLD/'banks/INITIAL-RECEIPT.json')['sha256'];assert binding['initial_map']==original
    cfg=c.read(a/'G0.json');assert cfg==c.read(T/(name[0]+'.json')) and cfg['cache']['read_only'] is False
    checked=[];joined=[];primeids=set()
    for n,r in enumerate(primes):
        assert r['sent_payload']==dict(model='test-retrieval-opt',messages=[dict(role='user',content=f'prime diagnostic neutral {n}')],stream=True,max_tokens=128,temperature=0)
        c.audit(r,None,r['sent_payload'],'G');assert r['success'] and not r['reused']
        rid={k.lower():v for k,v in r['headers'].items()}['x-request-id'];primeids.add(rid);ss=index[rid];assert len(ss)==1 and ss[0]['status']=='completed' and ss[0]['output_work_units']==128
        checked.append(dict(prime=n,request_id=rid,backend_id=ss[0]['backend_id'],gpu_id=ss[0]['gpu_id'],TTFT_ms=r['TTFT_ms'],stage=ss[0]))
    allids=set(primeids)
    for r in sorted(raw,key=lambda x:x['sequence']):
        seq=r['sequence'];assert r['sent_payload']==inputs[seq]['payload'];c.audit(r,labels[seq],r['sent_payload'],'G');assert r['success'] and not r['wrong_reuse'] and not r['NEW_reuse']
        assert r['response_models'] and set(r['response_models'])<={c.MODEL,inputs[seq]['payload']['model']}
        for field in ('TTFT_ms','TPOT_ms','mean_ITL_ms','correct_reuse','actual_input_units','expected_input_units','nonmodel_parameters_sha256','messages_sha256'):assert r[field]==saved[seq][field],(name,seq,field)
        rid={k.lower():v for k,v in r['headers'].items()}['x-request-id'];assert rid not in allids;allids.add(rid);ss=index[rid];assert len(ss)<=1
        if not r['reused']:assert len(ss)==1 and ss[0]['status']=='completed' and ss[0]['output_work_units']==128
        for s in ss:
            i=int(s['backend_id'].split('-')[-1]);assert s['gpu_id']==('gpu-0' if i<=2 else 'gpu-1') and s['status'] in ('completed','cancelled_or_incomplete') and 0<=s['output_work_units']<=128
        joined.append(dict(sequence=seq,actual_request_id=rid,reused=r['reused'],correct_reuse=r['correct_reuse'],TTFT_ms=r['TTFT_ms'],Do_started=bool(ss),stages=ss))
    assert set(index)==allids or set(index)<allids
    assert len(stages)==sum(len(v) for v in index.values())
    final=c.read(a/'backend-final.json');initial=c.read(a/'backend-initial.json')
    for f,i in zip(final,initial):
        assert c.idle(f) and f['dropped_stage_logs']==f['failed']==f['rejected']==0 and i['completed']==i['cancelled']==i['failed']==0
        ss=[s for s in stages if s['backend_id']==f['replica_id']]
        assert f['completed']==sum(s['status']=='completed' for s in ss) and f['cancelled']==sum(s['status']=='cancelled_or_incomplete' for s in ss) and f['generated_work_units']==sum(s['output_work_units'] for s in ss)
    drain=c.read(a/'drain.json');assert drain['pending_semantic_tasks']==drain['active_work_after_join']==0 and drain['worker_joined'] and not drain['forced_cancel']
    assert drain['profile_failures_during_drain']==0
    closes=c.read(a/'closures.json');shared=c.read(a/'shared-closure.json');cleanup=c.read(a/'cleanup.json')
    assert all(not x['forced'] and x['exit_code'] in (0,3221225786) for x in closes) and not shared['forced'] and shared['exit_code']==0 and shared['job_after']['active_processes']==0 and cleanup['all_ports_free']
    before=c.read(a/'cache-before.json');after=c.read(a/'cache-after.json');assert before['lookups']==before['hits']==before['stores']==0
    origin=[r for r in raw if not r['reused']];span=(max(r['end_perf_ns'] for r in raw)-min(r['start_perf_ns'] for r in raw))/1e9
    summary=dict(arm=name,variant=name[0],n=len(raw),TTFT_ms=c.metrics(r['TTFT_ms'] for r in raw),all_request_TPOT_ms=c.metrics(r['TPOT_ms'] for r in raw),origin_TPOT_ms=c.metrics(r['TPOT_ms'] for r in origin),origin_ITL_ms=c.metrics(r['mean_ITL_ms'] for r in origin),RPS=len(raw)/span,receive_seconds=span,replay_n=sum(r['correct_reuse'] for r in raw),wrong_reuse=0,NEW_reuse=0,errors=0,status='PASS_ENGINEERING_ONLY')
    reported=c.read(T/name/'summary.json')
    for k,v in summary.items():assert reported[k]==v,(name,k)
    for label,subset in [('first32',[r for r in joined if r['sequence']<32]),('after32',[r for r in joined if r['sequence']>=32])]:
        save(name+'/'+label+'.json',dict(n=len(subset),TTFT_ms=c.metrics(r['TTFT_ms'] for r in subset),all_Do_including_cancel=breakdown([s for r in subset for s in r['stages']]),requests=subset))
    save(name+'/P99-rank.json',rank(raw));save(name+'/prime-mapping.json',checked)
    details=dict(all_Do_including_prime=breakdown(stages),business_all_Do_including_cancel=breakdown([s for s in stages if s['request_id'] not in primeids]),cache_replay_Do=breakdown([s for r in joined if r['reused'] for s in r['stages']]),business_without_Do=sum(not r['Do_started'] for r in joined),private_collection_points_before=c.read(a/'collection-before.json')['result']['points_count'],private_collection_points_after=c.read(a/'collection-after-drain.json')['result']['points_count'],private_bank_mutations=c.read(a/'bank-after.json'),cache_after_pointer=str(a/'cache-after.json'),full_profile_counter_pointer=str(a/'cache-after.json'),bank_initial_manifest_sha256=c.sha(a/'bank-binding.json'),raw_requests_sha256=c.sha(a/'raw/requests.jsonl'),stages_sha256=c.sha(a/'stages.json'),quality_gates='PASS; full SSE/fixture GT/NEW/identity/output/native-stage counters/cancel work/drain/initial manifest/closure',backend_final=final,closure=dict(dependencies=closes,shared=shared,cleanup=cleanup))
    sl=after['semantic_l3'];details['cache_counters']=dict(top_level={k:after[k] for k in ('lookups','hits','stores','store_errors','in_flight')},semantic={k:sl[k] for k in ('lookups','hits','stores','dropped_profiles','failures','timeouts','vectorwarm_entries','vectorwarm_errors')},rpc=sl['rpc'],stage=sl['stage'],stage1_index=sl['stage1_index'],note='Top-level stores are not vector writes; semantic stores and private point delta are reported separately; pre-close counters precede shutdown drain')
    assert sl['lookups']==len(raw)+4 and sl['hits']==summary['replay_n'] and after['store_errors']==0
    details['write_accounting']=dict(preclose_semantic_stores=sl['stores'],reported_postdrain_point_delta=details['private_collection_points_after']-details['private_collection_points_before'],queued_at_shutdown=drain['queued_tasks_at_request'],active_at_shutdown=drain['active_work_at_request'],profile_failures_during_drain=drain['profile_failures_during_drain'],pending_after_join=drain['pending_semantic_tasks'],exact_final_semantic_store_counter='UNKNOWN; process closed after drain, no post-drain debug counter captured',point_delta_is_exact_write_count='NOT_PROVEN; snapshots differ in time and count semantics; no equality asserted',private_rw_and_no_source_writes='owned copied bank paths; full initial manifest; no readonly bypass')
    save(name+'/audit.json',details)
    summary.update(independent_initial_state=dict(files=1327,full_manifest_matches=True,no_hardlinks=True,backend_initial_zero=True,stage1_vectorwarm_entries=33000,read_only=False,bank_binding_sha256=c.sha(a/'bank-binding.json')),prime_mapping=checked,all_Do_including_cancel=details['business_all_Do_including_cancel'],first32=c.read(T/name/'first32.json')['all_Do_including_cancel'],after32=c.read(T/name/'after32.json')['all_Do_including_cancel'],quality_gates=details['quality_gates'],write_accounting=details['write_accounting'],evidence={key:dict(path=str(p),sha256=c.sha(p)) for key,p in dict(raw_requests=a/'raw/requests.jsonl',raw_primes=a/'raw/primes.json',rank=T/name/'P99-rank.json',audit=T/name/'audit.json',stages=a/'stages.json',config=a/'G0.json',drain=a/'drain.json',closure=a/'shared-closure.json',cache_profile_counters=a/'cache-after.json',postbank_hashes=a/'bank-after.json').items()})
    return summary
def run():
    result=c.read(T/'trial03-result.json');inputs=[json.loads(l) for l in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()];labels=[json.loads(l) for l in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()]
    summaries=[arm(x['arm'],inputs,labels) for x in result['arms']];directions=[]
    if len(summaries)>=2:directions.append(pair(summaries[0],summaries[1]))
    if len(summaries)==4:directions.append(pair(summaries[3],summaries[2]))
    assert directions==result['directions']
    assert not (directions and not directions[0]['passed']) or len(summaries)==2
    result.update(offline_recompute='PASS_FULL_RAW',quality_all_Do_and_closure='PASS',recompute_command='python -B recompute.py',arms=summaries)
    result['write_accounting_limitations']=[dict(arm=s['arm'],**c.read(T/s['arm']/'audit.json')['write_accounting']) for s in summaries]
    note='Store counters captured before shutdown; post-drain point-count deltas are retained as reported counts and are not proven exact write totals. Exact final semantic-store counters UNKNOWN; drain reports profile failures0 and pending0.'
    if note not in result['limitations']:result['limitations'].append(note)
    result['totals']=dict(business_requests=sum(s['n'] for s in summaries),correct_GT_replays=sum(s['replay_n'] for s in summaries),origin_completed=sum(s['origin_TPOT_ms']['n'] for s in summaries),primes_excluded=4*len(summaries),wrong_reuse=0,NEW_reuse=0,HTTP_SSE_identity_completion_errors=0,business_Do=sum(s['all_Do_including_cancel']['n'] for s in summaries),cancelled_or_incomplete_Do=sum(s['all_Do_including_cancel']['statuses'].get('cancelled_or_incomplete',0) for s in summaries),cancelled_output_work_units=sum(s['all_Do_including_cancel']['cancelled_output_work_units'] for s in summaries))
    result['intake_evidence']=dict(path=str(T/'intake.json'),sha256=c.sha(T/'intake.json'))
    result['archive_recovery_evidence']=dict(path=str(T/'archive-recovery-journal.json'),sha256=c.sha(T/'archive-recovery-journal.json'))
    free=[]
    for p in c.PORTS:
        with socket.socket() as s:s.bind(('127.0.0.1',p));free.append(p)
    save('window-return.json',dict(native_trial_closed=True,all_ports_free=free==c.PORTS,ports_free=free,completed_arms=[s['arm'] for s in summaries],no_remaining_owned_native_jobs=True,elapsed_seconds=result['elapsed_seconds'],within_900s=result['within_900s'],not_run_arms=[n for n in ('A1','B1','B2','A2') if n not in [s['arm'] for s in summaries]],no_retry=True))
    save('trial03-result.json',result)
    files={}
    for p in T.rglob('*'):
        if p.is_file() and p.name!='artifact-manifest.json' and not any(x in p.parts for x in ('qdrant','__pycache__')):files[str(p.relative_to(T))]=c.sha(p)
    save('artifact-manifest.json',dict(sha256=files,private_bank_hash_evidence='Each initial full manifest plus bank-after added/changed/deleted full hashes',bank_raw_excluded_from_manifest=True))
    print(json.dumps(dict(status=result['status'],recompute=result['offline_recompute'],arms=[s['arm'] for s in summaries],directions=directions)))
if __name__=='__main__':run()
