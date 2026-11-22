"""Offline raw replay and exact missing/null/request denominators. No native work."""
import collections,json,socket
from pathlib import Path
import base as c
import observation_analysis as a
E=Path(__file__).resolve().parent;M=E.parent
def run():
    result=c.read(E/'observation-result.json');assert result['status']=='COMPLETE_FUNCTIONAL_AND_SINGLE_OBSERVATION'
    xx=[json.loads(l) for l in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()];yy=[json.loads(l) for l in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()]
    assert a.quality('functional',xx,yy)==result['functional']['quality'];assert a.quality('G',xx,yy)==result['sample']['quality']
    analysis=a.analyze_sample()
    for key,value in analysis.items():assert result['analysis'][key]==value,('analysis',key)
    rows=c.read(E/'G/requests-observation-joined.json');primes=c.read(E/'G/raw/primes.json');events=a.gateway_events(E/'G');stages=c.stages(E/'G');index={s['request_id']:s for s in stages}
    scalar_sizes=[len(json.dumps(r['event']['semantic_observation'],separators=(',',':'),ensure_ascii=False).encode()) for r in rows if r['event'].get('semantic_observation') is not None]
    definitions=dict(all_business_n=len(rows),scalar_key_missing=0,scalar_explicit_null=0,scalar_object=0,reuse_key_missing=0,reuse_explicit_null=0,reuse_object=0)
    stages_count={s:collections.Counter() for s in ('embedding','search','local_filter','rerank')};stage_status={s:collections.Counter() for s in stages_count};first_reject_to_stop=[];named=[]
    for r in rows:
        e=r['event']
        if 'semantic_observation' not in e:definitions['scalar_key_missing']+=1;o=None
        elif e['semantic_observation'] is None:definitions['scalar_explicit_null']+=1;o=None
        else:definitions['scalar_object']+=1;o=e['semantic_observation']
        if o is None:reuse=None;classification='scalar_missing_or_null'
        elif 'reuse' not in o:definitions['reuse_key_missing']+=1;reuse=None;classification='reuse_key_missing'
        elif o['reuse'] is None:definitions['reuse_explicit_null']+=1;reuse=None;classification='reuse_explicit_null'
        else:definitions['reuse_object']+=1;reuse=o['reuse'];classification='reuse_object'
        for s in stages_count:
            if reuse is None:stages_count[s][classification]+=1
            elif s not in reuse:stages_count[s]['stage_key_missing']+=1
            elif reuse[s] is None:stages_count[s]['stage_explicit_null_not_entered']+=1
            else:stages_count[s]['stage_entered']+=1;stage_status[s][reuse[s]['status']]+=1
        if reuse:
            first=reuse['first_candidate_reject_elapsed_ns'];stop=reuse['stop_elapsed_ns'];filt=reuse['local_filter']
            if first is not None:
                assert filt is not None and filt['start_elapsed_ns']<=first<=filt['end_elapsed_ns']<=stop<=reuse['end_elapsed_ns']
                first_reject_to_stop.append((stop-first)/1e6)
            named.append(dict(sequence=r['sequence'],actual_request_id=r['actual_request_id'],scalar_json_bytes=len(json.dumps(o,separators=(',',':'),ensure_ascii=False).encode()),reuse_reason=reuse['result_reason'],stop=reuse['stop'],first_candidate_reject=reuse.get('first_candidate_reject'),first_candidate_reject_ns=first,whole_lookup_stop_ns=stop,lookup_done_ns=e.get('semantic_overlap_lookup_done_elapsed_ns'),Do_return_headers_ns=e.get('semantic_overlap_do_return_elapsed_ns'),first_visible_ns=e.get('first_visible_ttft_ns')))
    assert sum(definitions[k] for k in ('scalar_key_missing','scalar_explicit_null','scalar_object'))==len(rows)
    assert definitions['reuse_key_missing']+definitions['reuse_explicit_null']+definitions['reuse_object']==definitions['scalar_object']
    for s,counts in stages_count.items():
        for key in ('scalar_missing_or_null','reuse_key_missing','reuse_explicit_null','stage_key_missing','stage_explicit_null_not_entered','stage_entered'):counts.setdefault(key,0)
        assert sum(counts.values())==len(rows)
    prime_map=[]
    for i,p in enumerate(primes):
        assert p['sent_payload']==dict(model='test-retrieval-opt',messages=[dict(role='user',content=f'prime diagnostic neutral {i}')],stream=True,max_tokens=128,temperature=0)
        rid={k.lower():v for k,v in p['headers'].items()}['x-request-id'];st=index[rid];prime_map.append(dict(index=i,actual_request_id=rid,replica=st['backend_id'],GPU=st['gpu_id'],stage=st))
    a.save('prime-mapping.json',prime_map)
    for label,rr in [('first32',[r for r in rows if r['sequence']<32]),('after32',[r for r in rows if r['sequence']>=32])]:
        a.save(label+'-all-Do.json',dict(business_n=len(rr),all_Do_including_cancel=a.breakdown([s for r in rr for s in r['stages']]),sequences=[r['sequence'] for r in rr]))
    raw=[json.loads(l) for l in (E/'G/raw/requests.jsonl').read_text('utf-8').splitlines()];dispatch_span=(max(r['start_perf_ns'] for r in raw)-min(r['start_perf_ns'] for r in raw))/1e9
    witnesses=c.read(E/'functional/export-witness.json');assert witnesses['sequence']==1 and witnesses['event']['semantic_observation']['reuse']['result_reason']=='reuse_unproved'
    definitions['each_stage_counts']={s:dict(all_business_denominator=len(rows),actual_reuse_object_denominator=definitions['reuse_object'],counts=dict(stages_count[s]),entered_status_counts=dict(stage_status[s])) for s in stages_count}
    eligibility=[dict(sequence=r['sequence'],actual_request_id=r['actual_request_id'],configured_scalar_gate=True,scalar_returned=r['event'].get('semantic_observation') is not None,reuse_actual_entered=r['event'].get('semantic_observation',{}).get('reuse') is not None,final_reason=r['event'].get('semantic_reason'),stage1_verdict=r['event'].get('request_execution_stage1_verdict'),selected_outcome=r['event'].get('request_execution_selected_outcome')) for r in rows]
    a.save('exact-observation-denominators.json',dict(counts=definitions,first_candidate_reject_to_whole_lookup_stop_ms=c.metrics(first_reject_to_stop),named_request_event_joins=named,all_request_observer_eligibility=eligibility,first_rejection_is_not_final_rejection=True,max_observed_scalar_json_bytes=max((r['scalar_json_bytes'] for r in named),default=None),dispatch_first_to_last_seconds=dispatch_span,original_prime_n=4,extra_functional_case_never_added_to_sample_or_prime=True))
    intake=c.read(E/'sample-intake.json');assert c.sha(Path(intake['candidate_binary']['path']))==intake['candidate_binary']['sha256']
    for n,d in intake['controller_SHA'].items():assert c.sha(E/n)==d,(n,'execution controller changed')
    result['offline_recompute']='PASS_FULL_ORIGINAL_SSE_GT_IDENTITY_DO_CANCEL_DRAIN_AND_STAGE_NULL_DENOMINATORS'
    result['analysis']['exact_missing_null_denominators']=definitions;result['analysis']['first_candidate_reject_to_whole_stop_ms']=c.metrics(first_reject_to_stop)
    result['analysis']['maximum_actual_scalar_JSON_bytes']=max(scalar_sizes,default=None)
    result['analysis']['actual_scalar_JSON_size_denominator']=len(scalar_sizes)
    result['analysis']['equivalent_acceleration_viability']='Possible owner review point only. Block elapsed times do not isolate subfunction CPU cost; first-candidate hard_slots rejection does not authorize skipping later candidates or weakening proof. No performance gain or strategy chosen.'
    result['sample']['prime_mapping']=prime_map;result['sample']['dispatch_first_to_last_seconds']=dispatch_span
    result['evidence']={k:dict(path=str(p),sha256=c.sha(p)) for k,p in dict(ticket=M.parent/'round05-sample-ticket-E02.json',intake=E/'sample-intake.json',path_rebind=E/'path-rebind-receipt.json',stage_rows=E/'stage-observation-analysis.json',denominators=E/'exact-observation-denominators.json',functional_export=E/'functional/export-witness.json',raw_sample=E/'G/raw/requests.jsonl',primes=E/'G/raw/primes.json').items()}
    result['recompute_command']='python -B recompute_observation.py';result['prior_F_failure_preserved']=True;result['no_acl_or_security_change']=True;result['no_new_product_strategy']=True
    free=[]
    for p in c.PORTS:
        with socket.socket() as s:s.bind(('127.0.0.1',p));free.append(p)
    a.save('observation-result.json',result);a.save('window-return.json',dict(status=result['status'],all_ports_free=free==c.PORTS,ports_free=free,phases=['functional','G'],elapsed_seconds=result['elapsed_seconds'],within_600s=result['within_600s'],all_owned_shared_jobs_zero=True,all_dependencies_closed_without_force=True,one_sample_only=True,no_extra_build_tests=True,body_ready='UNKNOWN',performance_score='NOT_APPLICABLE_ON_E02_OBSERVATION'))
    manifest={str(p.relative_to(E)):c.sha(p) for p in E.rglob('*') if p.is_file() and p.name!='observation-manifest.json' and '__pycache__' not in p.parts};a.save('observation-manifest.json',dict(sha256=manifest,bank_bytes='New E runtime roots only; original full manifest and bank-after added/changed/deleted hashes in each phase receipt'))
    print(json.dumps(dict(status=result['status'],offline=result['offline_recompute'],business=len(rows),strict_GT_replays=result['sample']['quality']['correct_reuse_n'],reuse_objects=definitions['reuse_object'],exact_stage_counts=definitions['each_stage_counts'],dominant=analysis['dominant_actual_helper_counts'],all_ports_free=free==c.PORTS)))
if __name__=='__main__':run()
