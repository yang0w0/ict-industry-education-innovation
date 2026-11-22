"""Original SSE/native lifecycle audit, optional stage/null denominators."""
import collections,json,socket
from pathlib import Path
import base as c
E=Path(__file__).resolve().parent
def save(n,x):
    p=E/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def gateway_events(root):
    out={}
    for no,line in enumerate((root/'logs/gateway.log').read_text('utf-8').splitlines(),1):
        if not line.startswith('{'):continue
        e=json.loads(line)
        if e.get('msg')=='request':assert e['request_id'] not in out;e['source_log_line']=no;out[e['request_id']]=e
    return out
def breakdown(st):return dict(n=len(st),GPUs=dict(collections.Counter(s['gpu_id'] for s in st)),statuses=dict(collections.Counter(s['status'] for s in st)),output_work_units=sum(s['output_work_units'] for s in st),cancelled_output_work_units=sum(s['output_work_units'] for s in st if s['status']=='cancelled_or_incomplete'))
def quality(phase,xx,yy):
    root=E/phase;function=phase=='functional';business=c.read(root/'raw/cases.json') if function else [json.loads(l) for l in (root/'raw/requests.jsonl').read_text('utf-8').splitlines()]
    primes=[] if function else c.read(root/'raw/primes.json');events=gateway_events(root);stages=c.stages(root);index=collections.defaultdict(list);seen=set();gateway_ids=set();joined=[]
    for st in stages:index[st['request_id']].append(st)
    for row in primes+business:
        side=row.get('case_side','G');prime=row in primes;seq=row['sequence'];payload=row['sent_payload'];label=None if prime else yy[seq]
        if not prime:assert payload==c.model_payload(xx[seq]['payload'],side)
        c.audit(row,label,payload,side,row.get('intentional_cancel',False));assert row['success'] and not row['wrong_reuse'] and not row['NEW_reuse']
        assert row['response_models'] and set(row['response_models'])<={c.MODEL,payload['model']}
        rid={k.lower():v for k,v in row['headers'].items()}['x-request-id'];assert rid not in seen;seen.add(rid);ss=index[rid];assert len(ss)<=1
        if not row['reused']:
            assert len(ss)==1 and ss[0]['output_work_units']<=128 and ss[0]['status']==('cancelled_or_incomplete' if row.get('intentional_cancel') else 'completed')
            assert row['response_ids']==[f"chatcmpl-mock-{ss[0]['backend_id']}-{rid}"]
        for s in ss:
            i=int(s['backend_id'].split('-')[-1]);assert s['gpu_id']==('gpu-0' if i<=2 else 'gpu-1') and s['status'] in ('completed','cancelled_or_incomplete')
        if side=='G':
            gateway_ids.add(rid);e=events[rid];assert e['semantic_overlap_do_calls']==len(ss) and e['semantic_overlap_work_released_elapsed_ns'] is not None
            assert 'l3_diagnostic' not in e,'full diagnostics must remainOFF'
        if not prime:joined.append(dict(sequence=seq,actual_request_id=rid,cohort=row['cohort'],side=side,reused=row['reused'],TTFT_ms=row['TTFT_ms'],stages=ss,event=events.get(rid)))
    assert set(events)==gateway_ids and set(index)<=seen
    if not function:assert len(primes)==4 and sorted(r['sequence'] for r in business)==list(range(len(business)))
    for f,i in zip(c.read(root/'backend-final.json'),c.read(root/'backend-initial.json')):
        assert c.idle(f) and i['completed']==i['cancelled']==i['failed']==i['generated_work_units']==0 and f['dropped_stage_logs']==f['failed']==f['rejected']==0
        ss=[s for s in stages if s['backend_id']==f['replica_id']];assert f['completed']==sum(s['status']=='completed' for s in ss) and f['cancelled']==sum(s['status']=='cancelled_or_incomplete' for s in ss) and f['generated_work_units']==sum(s['output_work_units'] for s in ss)
    binding=c.read(root/'bank-binding.json');assert binding['files']==1327 and binding['all_hashes_match'] and binding['no_hardlinks'] and binding['initial_map']==c.read(c.h.OLD/'banks/INITIAL-RECEIPT.json')['sha256']
    expected=E.parent.parent/'r05-e02'/phase/'qdrant/storage';assert Path(binding['runtime_storage']).resolve()==expected.resolve()
    cfg=c.read(root/'G0.json');assert cfg==c.read(E/'G0.json') and cfg['cache']['read_only'] is False
    ds=[json.loads(l) for l in (root/'logs/gateway.log').read_text('utf-8').splitlines() if l.startswith('{') and '"semantic_shutdown_drained"' in l];assert len(ds)==1;drain=ds[0]
    assert drain['pending_semantic_tasks']==drain['active_work_after_join']==drain['profile_failures_during_drain']==0 and drain['worker_joined'] and not drain['forced_cancel']
    shared=c.read(root/'shared-closure.json');closes=c.read(root/'closures.json');cleanup=c.read(root/'cleanup.json');assert not shared['forced'] and shared['exit_code']==0 and shared['job_after']['active_processes']==0 and cleanup['all_ports_free'] and all(not s['forced'] and s['exit_code'] in (0,3221225786) for s in closes)
    before=c.read(root/'cache-before.json');after=c.read(root/'cache-after.json');assert before['lookups']==before['hits']==before['stores']==0 and after['store_errors']==0
    save(phase+'/stages.json',stages);save(phase+'/requests-observation-joined.json',joined)
    summary=dict(status='PASS_QUALITY_AND_CLOSURE',business_n=len(business),prime_n_excluded=len(primes),correct_reuse_n=sum(r['correct_reuse'] for r in business),wrong_reuse=0,NEW_reuse=0,HTTP_SSE_identity_completion_errors=0,all_Do_including_primes=breakdown(stages),business_Do_including_cancel=breakdown([s for r in joined for s in r['stages']]),bank_binding=dict(path=str(root/'bank-binding.json'),sha256=c.sha(root/'bank-binding.json'),full_initial_manifest=True,no_hardlinks=True,runtime_storage=str(expected)),semantic_counters_before_close={k:after['semantic_l3'][k] for k in ('lookups','hits','stores','dropped_profiles','failures','timeouts')},reported_points_before=c.read(root/'collection-before.json')['result']['points_count'],reported_points_after_drain=c.read(root/'collection-after-drain.json')['result']['points_count'],exact_final_store_count='UNKNOWN; preclose stores and reported post-counts distinct',drain=drain,shared_closure=shared,dependency_closures=closes,RESET='NOT_EXERCISED_NATIVE; owner unit test covered separately',raw_sha256=c.sha(root/('raw/cases.json' if function else 'raw/requests.jsonl')))
    save(phase+'/quality.json',summary);return summary
def analyze_sample():
    rows=c.read(E/'G/requests-observation-joined.json');coverage=collections.Counter();stage_counts={s:collections.Counter() for s in ('embedding','search','local_filter','rerank')};durations={s:[] for s in stage_counts};paths=collections.defaultdict(list);ledger=[];rejects=collections.Counter();stops=collections.Counter()
    for row in rows:
        e=row['event'];o=e.get('semantic_observation');coverage['business_requests']+=1;coverage['scalar_observation_present' if o is not None else 'scalar_observation_missing']+=1
        reuse=o.get('reuse') if o else None;coverage['reuse_entered' if reuse is not None else 'reuse_missing_or_null']+=1
        item=dict(sequence=row['sequence'],actual_request_id=row['actual_request_id'],reused=row['reused'],cohort=row['cohort'],final_reason=e.get('semantic_reason'),lookup_done_ns=e.get('semantic_overlap_lookup_done_elapsed_ns'),Do_return_headers_ns=e.get('semantic_overlap_do_return_elapsed_ns'),first_visible_ns=e.get('first_visible_ttft_ns'),client_TTFT_ms=row['TTFT_ms'],body_ready='UNKNOWN',reuse=reuse,source_log_line=e['source_log_line'])
        if o is not None:assert len(json.dumps(o,separators=(',',':'),ensure_ascii=False).encode())<=3072
        if reuse is not None:
            assert reuse['clock_basis']=='handler' and reuse['lane']=='lookup';start=reuse['start_elapsed_ns'];end=reuse['end_elapsed_ns'];assert isinstance(start,int) and start<=end
            if reuse['stop_elapsed_ns'] is not None:assert start<=reuse['stop_elapsed_ns']<=end
            if reuse['first_candidate_reject_elapsed_ns'] is not None:assert start<=reuse['first_candidate_reject_elapsed_ns']<=end and reuse.get('first_candidate_reject')
            else:assert not reuse.get('first_candidate_reject')
            stops[reuse['stop'] or 'UNOBSERVED']+=1;rejects[reuse.get('first_candidate_reject') or 'UNOBSERVED']+=1;elapsed={};previous=start
            for name in stage_counts:
                if name not in reuse:stage_counts[name]['missing_stage_key']+=1;continue
                st=reuse[name]
                if st is None:stage_counts[name]['null_not_entered']+=1;continue
                assert previous<=st['start_elapsed_ns']<=st['end_elapsed_ns']<=end;previous=st['end_elapsed_ns'];d=(st['end_elapsed_ns']-st['start_elapsed_ns'])/1e6;elapsed[name]=d;durations[name].append(d);stage_counts[name]['entered']+=1;stage_counts[name]['status_'+st['status']]+=1
            dominant=max(elapsed,key=elapsed.get) if elapsed else 'NONE_ENTERED';item.update(stage_elapsed_ms=elapsed,dominant_sync_helper=dominant,reuse_span_ms=(end-start)/1e6,lookup_stop=reuse['stop'],first_candidate_reject=reuse.get('first_candidate_reject'));paths[(reuse['result_reason'],reuse['stop'] or 'UNOBSERVED')].append(item)
        else:
            for name in stage_counts:stage_counts[name]['reuse_missing_or_null']+=1
        coverage['first_visible_present' if item['first_visible_ns'] is not None else 'first_visible_missing']+=1;ledger.append(item)
    groups=[]
    for (reason,stop),rr in paths.items():groups.append(dict(result_reason=reason,whole_lookup_stop=stop,n=len(rr),dominant_sync_helper_counts=dict(collections.Counter(r['dominant_sync_helper'] for r in rr)),stage_elapsed_ms={s:c.metrics(r.get('stage_elapsed_ms',{}).get(s) for r in rr) for s in stage_counts},first_candidate_rejection_counts=dict(collections.Counter(r.get('first_candidate_reject') or 'UNOBSERVED' for r in rr))))
    dominant=collections.Counter(r['dominant_sync_helper'] for r in ledger if 'dominant_sync_helper' in r);largest=dominant.most_common(1)[0] if dominant else ('UNKNOWN',0)
    points={'embedding':'Inspect redundant query-side preparation/serialization around the existing identical embedding helper; no changed input/vector/proof or implicit memo enablement.','search':'Inspect construction/response decoding of the existing identical search invocation for equivalent execution savings; preserve exact filters/candidates/fences/order/proof/budgets.','local_filter':'Consider preparing immutable query-side facts once per lookup instead of repeating per candidate, preserving candidate order, all checks and exact rejection/acceptance semantics.','rerank':'Inspect existing rerank preparation/parsing with identical candidates/order/scores; no shorter budget or weakened proof.'}
    out=dict(scope='ONE_ON_E02_DIAGNOSTIC_SAMPLE_NOT_A_PERFORMANCE_SCORE',coverage=dict(coverage),stage_denominators={s:dict(all_business_n=len(rows),actual_reuse_entered_n=coverage['reuse_entered'],counts=dict(stage_counts[s]),entered_elapsed_ms=c.metrics(durations[s])) for s in stage_counts},named_paths=sorted(groups,key=lambda g:g['n'],reverse=True),first_candidate_reject_counts=dict(rejects),whole_lookup_stop_counts=dict(stops),first_reject_is_not_whole_lookup_stop=True,dominant_actual_helper_counts=dict(dominant),largest_observed_helper=dict(name=largest[0],request_count=largest[1],denominator_actual_reuse_entered=coverage['reuse_entered']),possible_one_equivalent_execution_acceleration=points.get(largest[0],'UNKNOWN until observed'),no_product_strategy_selected=True,body_ready='UNKNOWN',background_contention='UNKNOWN',timing_limits='Same-handler M8/lookup/Do-return/visible clocks retained. Do-return is headers; remote durations are not subtracted to manufacture body-ready. Synchronous helpers include waits, not proof of CPU attribution.',requests=ledger)
    save('stage-observation-analysis.json',out);return {k:v for k,v in out.items() if k!='requests'}
def finalize(out):
    if out.get('sample') is not None:
        try:out['analysis']=analyze_sample();out['offline_recompute']='PASS_STAGE_SCHEMA_TIMES_DENOMINATORS_AND_QUALITY'
        except BaseException:
            import traceback
            out['status']='FAILED_OFFLINE_OBSERVATION_AUDIT';out['analysis_error']=traceback.format_exc()
    free=[]
    for p in c.PORTS:
        try:
            with socket.socket() as s:s.bind(('127.0.0.1',p));free.append(p)
        except OSError:pass
    save('window-return.json',dict(all_ports_free=free==c.PORTS,ports_free=free,elapsed_seconds=out['elapsed_seconds'],within_600s=out['within_600s'],phases=[p for p in ('functional','G') if (E/p/'cleanup.json').exists()],no_repeat=True,performance_score='NOT_APPLICABLE',body_ready='UNKNOWN'))
    save('observation-result.json',out)
    files={str(p.relative_to(E)):c.sha(p) for p in E.rglob('*') if p.is_file() and p.name!='observation-manifest.json' and '__pycache__' not in p.parts}
    save('observation-manifest.json',dict(sha256=files,bank_bytes_on_E02='Full initial manifest and post-close added/changed/deleted hashes in each E phase receipt'))
    print(json.dumps(dict(status=out['status'],elapsed=out['elapsed_seconds'],functional=out.get('functional',{}).get('status') if out.get('functional') else None,sample_n=out.get('sample',{}).get('quality',{}).get('business_n') if out.get('sample') else None,error=out.get('error'),analysis_error=out.get('analysis_error'))),flush=True)
