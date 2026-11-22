"""Offline saved-Pick audit; never calls Explain, HTTP or a native executable."""
import collections,datetime as dt,json,math
from pathlib import Path
import base as c
R=c.R
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def rows(p):return [json.loads(l) for l in p.read_text('utf-8').splitlines() if l.strip()]
def finite(v):return isinstance(v,(int,float)) and math.isfinite(v)
def clamp(v):return max(0,min(1,v))
def gpuid(backend):return 'gpu-0' if int(backend.rsplit('-',1)[1])<=2 else 'gpu-1'
raw=rows(R/'G/raw/requests.jsonl');primes=read(R/'G/raw/primes.json');events=[];logs=collections.defaultdict(list)
for i,l in enumerate((R/'G/logs/gateway.log').read_text('utf-8').splitlines(),1):
    if not l.startswith('{'):continue
    o=json.loads(l);events.append(o)
    if o.get('msg')=='request':o['evidence_log_line']=i;logs[o['request_id']].append(o)
stage=c.stages(R/'G');by_stage=collections.defaultdict(list)
for s in stage:by_stage[s['request_id']].append(s)
medium=read(c.TEAM/'member-cache/effective-routing-assembly.json')['configuration']['medium_weights_full_schema']
assert medium==dict(gpu=.22,concurrency=.22,ewma_ttft=.2,queue=.13,context_mismatch=.13,prefix_affinity=.2,tpot=.05,decode_queue=.05,decode_tokens=0,long_request=0)
positive_sum=sum(v for k,v in medium.items() if k!='prefix_affinity');assert positive_sum==1
bound=[];missing=[];projection_failures=[];requests=[]
for row in primes+raw:
    prime=row['cohort']=='PRIME';label=None if prime else dict(cohort=row['cohort'],expected_answer=row['expected_answer'])
    verify=c.audit(dict(row),label,row['sent_payload'],'G');assert verify['success'] and not verify['wrong_reuse'] and not verify['NEW_reuse']
    rid={k.lower():v for k,v in row['headers'].items()}['x-request-id'];access=logs[rid]
    assert len(access)==1,(rid,'missing/duplicate native access')
    access=access[0];actual=by_stage[rid];do_calls=access.get('semantic_overlap_do_calls')
    if do_calls is not None:assert len(actual)==do_calls,(rid,'Do/stage count mismatch')
    if do_calls==1:
        logical=access.get('semantic_overlap_attempt_backend_id');assert logical is not None and actual[0]['backend_id']=='mock-'+logical.rsplit('-',1)[1]
        assert actual[0]['gpu_id']==gpuid(logical)
    if not row['reused']:
        assert len(actual)==1 and actual[0]['status']=='completed' and actual[0]['output_work_units']==128
    decisions=access.get('route_decision_evidence')
    item=dict(sequence=row['sequence'],prime=prime,request_id=rid,client_request_id=row['request_id'],reused=row['reused'],correct_reuse=row['correct_reuse'],
        native_access_log_line=access['evidence_log_line'],actual_stages=actual,actual_Do_calls=do_calls,actual_Do_backend=access.get('semantic_overlap_attempt_backend_id'),
        actual_Do_start_elapsed_ns=access.get('semantic_overlap_do_start_elapsed_ns'),request_start_to_decision_complete_ms=access.get('gateway_decision_completed_elapsed_ms'),
        guard=access.get('decode_guard_decision'),output_class=access.get('output_class'),semantic_query_ms=access.get('semantic_query_ms'),saved_Picks=[],missing=[])
    if not isinstance(decisions,list) or not decisions:item['missing'].append('saved route_decision_evidence')
    for ix,e in enumerate(decisions or []):
        ids=e.get('candidate_backend_ids',[]);scores=e.get('candidate_scores',[]);fields=e.get('fields',[])
        f={(x['candidate_backend_id'],x['field']):x for x in fields};full=len(scores)==len(ids)==4 and set(ids)=={x['backend_id'] for x in scores}
        candidates=[]
        for score in scores:
            assert score['output_class']=='medium'
            backend=score['backend_id'];inputs={name:f.get((backend,name)) for name in ('gpu_usage','ewma_ttft_ms','effective_inflight','concurrency_scale','gateway_concurrency','queue_depth','decode_queue_depth','effective_tpot_ms')}
            absent=[name for name,x in inputs.items() if x is None]
            full=full and not absent and finite(score.get('cost')) and isinstance(score.get('contributions'),dict)
            derived={};consistency={}
            if inputs['ewma_ttft_ms'] and finite(inputs['ewma_ttft_ms'].get('value')):
                value=inputs['ewma_ttft_ms']['value'];norm=clamp(value/3000)
                derived.update(RawTTFTMS_as_saved_field=value,TTFTNorm=norm,TTFTNormalizeMS=3000,TTFT_clamped=value<0 or value>3000)
                consistency['TTFT_contribution']=abs(score['contributions']['ewma_ttft']-.2*norm)<1e-10
            if inputs['gpu_usage'] and finite(inputs['gpu_usage'].get('value')):
                value=inputs['gpu_usage']['value'];derived['GPUNorm']=clamp(value)
                consistency['GPU_contribution']=abs(score['contributions']['gpu']-.22*clamp(value))<1e-10
            if inputs['effective_inflight'] and inputs['concurrency_scale']:
                num=inputs['effective_inflight']['value'];den=inputs['concurrency_scale']['value']
                if finite(num) and finite(den) and den>0:
                    derived.update(concurrency_numerator=num,concurrency_denominator=den,ConcurrencyNorm=clamp(num/den))
                    consistency['concurrency_contribution']=abs(score['contributions']['concurrency']-.22*clamp(num/den))<1e-10
            known=score.get('contributions',{});post_residual=None
            if known and all(finite(x) for x in known.values()):post_residual=score['cost']-(sum(v for k,v in known.items() if k!='affinity')-known.get('affinity',0))
            if not all(consistency.values()):projection_failures.append(dict(request_id=rid,backend=backend,consistency=consistency))
            candidates.append(dict(backend=backend,physical_GPU_group=gpuid(backend),cost=score.get('cost'),contributions=known,observed_score=score,saved_inputs=inputs,
                derived_from_saved_values=derived,contribution_checks=consistency,cost_minus_known_positive_minus_affinity=post_residual,
                cost_residual_limit='Nonzero residual retains postscore/bonus unknown; do not fabricate full cost reconstruction from incomplete projection',missing=absent))
        best=min((x['cost'] for x in candidates if finite(x['cost'])),default=None)
        tie=[x['backend'] for x in candidates if finite(x['cost']) and best is not None and x['cost']-best<=.02] if full else None
        pick=dict(index=ix,snapshot_timestamp=e.get('snapshot_timestamp'),decision_timestamp=e.get('decision_timestamp'),selected=e.get('selected_backend'),
            decision_backend_matches_scheduler_choice=e.get('decision_backend_matches_scheduler_choice'),candidate_ids=ids,candidates=candidates,
            full_candidate_projection=full,rejected_candidates=e.get('rejected_candidates'),tie_pool_derived_from_saved_costs=tie,tie_epsilon=.02,
            tie_random_draw='UNKNOWN_NOT_EXPORTED',source_event=e)
        selected_score=[x['backend_id'] for x in scores if x.get('selected_by_scheduler')]
        assert selected_score==[e['selected_backend']]
        if item['guard'] and do_calls==1:assert item['guard']['Chosen']==item['actual_Do_backend']
        item['saved_Picks'].append(pick)
        if full:bound.append(item)
        else:missing.append(dict(request_id=rid,pick_index=ix,missing=[dict(backend=x['backend'],fields=x['missing']) for x in candidates if x['missing']]))
    requests.append(item)
c.save('saved-Pick-audit.json',requests)
measured=[x for x in requests if not x['prime']];complete=[x for x in measured if len(x['saved_Picks'])==1 and x['saved_Picks'][0]['full_candidate_projection']]
first32=[x for x in measured if x['sequence']<32]
for x in measured:
    x['engine_first_content_ms']=max((s['first_content_elapsed_ms'] for s in x['actual_stages'] if s.get('first_content_elapsed_ms',-1)>=0),default=None)
examples=[]
for x in sorted((x for x in complete if not x['reused'] and x['engine_first_content_ms'] is not None),key=lambda x:x['engine_first_content_ms'],reverse=True):
    p=x['saved_Picks'][0];chosen=next((y for y in p['candidates'] if y['backend']==x['actual_Do_backend']),None)
    if chosen is None:continue
    chosen_ttft=chosen['derived_from_saved_values'].get('RawTTFTMS_as_saved_field')
    fast=[y for y in p['candidates'] if y['backend']!=chosen['backend'] and y['saved_inputs']['ewma_ttft_ms']['valid'] and y['derived_from_saved_values'].get('RawTTFTMS_as_saved_field',float('inf'))<chosen_ttft]
    if not fast:continue
    other_group=[y for y in fast if y['physical_GPU_group']!=chosen['physical_GPU_group']]
    alternative=min(other_group or fast,key=lambda y:y['derived_from_saved_values']['RawTTFTMS_as_saved_field'])
    examples.append(dict(sequence=x['sequence'],request_id=x['request_id'],native_log_line=x['native_access_log_line'],actual_engine_first_content_ms=x['engine_first_content_ms'],
        complete_same_Pick=p,actual_slow_origin=chosen,lower_observed_TTFT_candidate=alternative,guard=x['guard'],actual_Do_backend=x['actual_Do_backend'],actual_Do_calls=x['actual_Do_calls'],actual_stages=x['actual_stages'],
        scope='Alternative lower observed RawTTFT is not measured counterfactual service time or safe physical spare capacity. This single samePick is mechanism evidence only.'))
    if len(examples)==2:break
c.save('score-examples.json',examples)
before=read(R/'G/pre-dispatch-M13.json');registry=read(R/'G/pre-dispatch-M5-registry.json');anchor=read(R/'G/clock-anchor.json')
first=min(rows(R/'G/raw/requests.jsonl'),key=lambda x:x['start_perf_ns']);prime_end=before['last_prime_end_perf_ns'];firstid={k.lower():v for k,v in first['headers'].items()}['x-request-id'];firstaccess=logs[firstid][0]
timing=dict(last_prime_end_perf_ns=prime_end,first_client_dispatch_perf_ns=first['start_perf_ns'],lastprime_to_first_client_dispatch_ms=(first['start_perf_ns']-prime_end)/1e6,
    last_native_snapshot_end_to_first_client_dispatch_ms=(first['start_perf_ns']-before['snapshots'][-1]['acquisition_end_perf_ns'])/1e6,
    registry_snapshot_end_to_first_client_dispatch_ms=(first['start_perf_ns']-registry['acquisition_end_perf_ns'])/1e6,
    first_actual_Do_gateway_elapsed_ns=firstaccess.get('semantic_overlap_do_start_elapsed_ns'),first_decision_timestamp=firstaccess['route_decision_evidence'][0].get('decision_timestamp'),
    first_snapshot_timestamp=firstaccess['route_decision_evidence'][0].get('snapshot_timestamp'),clock_anchor=anchor,
    exact_lastprime_to_firstDo_ms='UNKNOWN_NO_EXPLICIT_ABSOLUTE_REQUEST_START_ANCHOR; exact raw client and gatewayDo-elapsed clocks retained, not conflated')
drains=[e for e in events if e.get('msg')=='semantic_shutdown_drained'];assert len(drains)==1 and drains[0]['pending_semantic_tasks']==drains[0]['active_work_after_join']==0 and drains[0]['worker_joined'] and not drains[0]['forced_cancel']
final=read(R/'G/backend-final.json');assert all(c.idle(s) and s['dropped_stage_logs']==s['failed']==0 for s in final)
assert read(R/'G/cleanup.json')['all_ports_free'] and read(R/'G/shared-closure.json')['job_after']['active_processes']==0 and not read(R/'G/shared-closure.json')['forced']
quality=dict(measured_requests=len(raw),primes_separate=len(primes),transport_success=len(raw),strict_GT_reuse_n=sum(x['correct_reuse'] for x in raw),wrong_reuse=sum(x['wrong_reuse'] for x in raw),NEW_reuse=sum(x['NEW_reuse'] for x in raw),intentional_cancel_requests=0,
    actual_Do_requests=sum(x['actual_Do_calls'] or 0 for x in measured),Do_zero=sum(x['actual_Do_calls']==0 for x in measured),Do_missing=sum(x['actual_Do_calls'] is None for x in measured),
    HIT_cancel_or_incomplete_Do=sum(s['status']=='cancelled_or_incomplete' for x in measured if x['reused'] for s in x['actual_stages']),dropped_stage_logs=0)
result=read(R/'probe-result.json');result.update(status='PASS_MECHANISM_CAPTURE_ONLY' if not missing and not projection_failures and examples else 'CLOSED_CAPTURE_WITH_UNKNOWN_FIELDS',quality=quality,
    score_denominators=dict(native_request_logs=len(requests),prime_logs=sum(x['prime'] for x in requests),measured_logs=len(measured),complete_single_Pick_measured=len(complete),missing_projection=missing,contribution_failures=projection_failures,rejected_stage='NOT_EXERCISED when rejected_candidates empty, not imputed tofilter',HIT_absent_decisions=sum(not x['saved_Picks'] for x in measured if x['reused'])),
    actual_first32_attempt_groups=dict(collections.Counter(s['gpu_id'] for x in first32 for s in x['actual_stages'])),pre_dispatch_native=before,pre_dispatch_registry=registry,timing=timing,
    effective_medium=dict(full10_coefficients=medium,positive_normalization_sum=1,prefix_affinity_excluded_from_sum=True,normalizer3000=True,source='owner assembly + M7 default confirmed; per-candidate norm derived only from samePick saved input values'),
    example_files=str(R/'score-examples.json'),examples_count=len(examples),scoring='SAVED actual route_decision_evidence nested in request logs; route_explain is preserved text, no Explain call performed',
    findings=['实际wire有完整同Pick候选分数/贡献/fields，位于request.route_decision_evidence，并非独立msg事件。',
        '首批评分可见GPU0 usage=1、GPU1=0；GPU项有效medium系数.22，TTFT项由Raw/3000×.20形成约.002级贡献。当前实例可直接比较，不推广为稳态机会率。',
        'prime后M13四端点running/waiting均0；GPU0过去1秒busy仍约.99、GPU1为0。M5保留约172ms前的busy1/0及一条backend_running=1，不能把recentbusy当当前可用容量。',
        '并发分子/分母来自同Pick局部ledger；高并发候选可归一到1而贡献.22。tie集合按实际Cost/epsilon.02可重建，抽签本身UNKNOWN；guard是稍后独立live快照。'],
    missing_or_limits=['Exactabsolute firstDo vs lastprime duration lacks explicitabsolute requeststart anchor; rawDo elapsed andall acquisition clocks retained','Norms arederived, notdirect wire fields; postscore Cost residuals retainedUNKNOWN','RawTTFT samplecount integer/randomdraw/rejectedstage paths notexported or notexercised','logON can perturb this10s startup sample; no observer costqualification/benefit/P99 comparison/steadystate percentage/alternativeGPUcapacity claim'],
    drain=drains[0],resources_returned=True,next_action='Returnwindow. Coordinator/owners review conditional samePick mechanism; no parameter or policy selected and no extra load authorized.')
c.save('probe-result.json',result)
print(json.dumps(dict(status=result['status'],quality=quality,complete_scores=len(complete),examples=len(examples),first32=result['actual_first32_attempt_groups'],contribution_failures=len(projection_failures)),ensure_ascii=False))
