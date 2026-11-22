"""Offline independent raw packet/units/GT/model/resource diagnosis. No requests."""
import collections,hashlib,json,math
from pathlib import Path
import controller as c
R=c.R
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def rows(p):return [json.loads(x) for x in p.read_text('utf-8').splitlines() if x.strip()]
result=read(R/'result.json');prep=read(R/'preparation.json');allrows={};summaries={};checks={};resources={};phaseproof={}
assert result['status']=='COMPLETE_NEW_ESTIMATED_DG_DIAGNOSIS'
for name in ('functional','D','G'):
    a=R/name
    assert read(a/'cleanup.json')['all_ports_free'] and read(a/'shared-closure.json')['job_after']['active_processes']==0
    assert read(a/'shared-closure.json')['exit_code']==0 and not read(a/'shared-closure.json')['forced']
    if (a/'closures.json').exists():assert all(not p['forced'] and p['exit_code'] in (0,3221225786) for p in read(a/'closures.json'))
    profile_initial=read(a/'backend-initial.json');final=read(a/('backend-post-cancel.json' if name=='functional' else 'backend-final.json'))
    assert all(c.idle(s) and s['failed']==s['dropped_stage_logs']==0 for s in final)
    assert all(c.idle(s) and s['completed']==s['cancelled']==0 for s in profile_initial)
    phaseproof[name]=dict(backend_start_zero=True,backend_final_zero=True,shared_job_zero=True,ports_free=True,actual_initial=profile_initial,actual_final=final)
    if name!='D':
        cfg=read(a/'G0.json');assert cfg['cache']['read_only'] is False and cfg['routing']['ttft_normalize_ms']==3000 and cfg['routing']['log_decisions'] is False
        cfgcache=read(a/'cache-before.json');assert cfgcache['lookups']==cfgcache['hits']==cfgcache['stores']==0
        assert cfgcache['semantic_l3']['stage1_index']['entries']==cfgcache['semantic_l3']['vectorwarm_entries']==33000
        assert cfgcache['semantic_l3']['vectorwarm_ready'] and cfgcache['semantic_l3']['vectorwarm_errors']==0
        log=(a/'logs/gateway.log').read_text('utf-8');drains=[json.loads(l) for l in log.splitlines() if l.startswith('{') and '"semantic_shutdown_drained"' in l]
        assert len(drains)==1 and drains[0]['pending_semantic_tasks']==drains[0]['active_work_after_join']==0 and drains[0]['worker_joined'] and not drains[0]['forced_cancel']
        phaseproof[name]['drain']=drains[0];phaseproof[name]['bank_manifest']=read(a/'bank-binding.json')['receipt_sha256']
        phaseproof[name]['bank_mutation_files']={k:len(v) for k,v in read(a/'bank-after.json').items() if k in ('added','changed','deleted')}
        phaseproof[name]['private_collection_before']=read(a/'collection-before.json')
        phaseproof[name]['private_collection_after_drain']=read(a/'collection-after-drain.json')
        instances=read(a/'debug-instances.json')['instances']
        assert len(instances)==8 and all(x['signals']['metrics_scrape_success'] and x['signals']['gpu_valid'] and x['signals']['backend_running_valid'] and x['signals']['backend_decoding_tokens_valid'] for x in instances)
        phaseproof[name]['M5_actual_metrics_success']=dict(instances=8,gpu_valid=8,running_valid=8,decoding_tokens_valid=8,backend_tpot_valid=sum(bool(x['signals']['backend_tpot_valid']) for x in instances),prefix_queries_valid=sum(bool(x['signals']['backend_prefix_cache_queries_valid']) for x in instances))
    samples=rows(a/'resources.jsonl');by=collections.defaultdict(list)
    for sample in samples:
        for p in sample['processes']:by[(p['name'],p['pid'],p['creation_filetime'])].append(p)
    resources[name]=dict(samples=len(samples),peak_sampled_tree_RSS=max(sum(p['rss'] or 0 for p in x['processes']) for x in samples),processes=[dict(name=k[0],pid=k[1],creation_filetime=k[2],samples=len(v),peak_RSS=max(x['rss'] or 0 for x in v),observed_cumulative_CPU_seconds=max(x['cpu_user_seconds']+x['cpu_kernel_seconds'] for x in v if x['cpu_user_seconds'] is not None and x['cpu_kernel_seconds'] is not None)) for k,v in by.items()],limit='sampled1s; includes phase startup/shutdown; no true GPU resources observed')
for name in ('D','G'):
    a=R/name;data=rows(a/'raw/requests.jsonl');stage=read(a/'stages.json');index=collections.defaultdict(list)
    for s in stage:index[s['request_id']].append(s)
    out=[]
    for i,row in enumerate(data,1):
        label=dict(cohort=row['cohort'],expected_answer=row['expected_answer']);old_ttft=row['TTFT_ms'];old_tpot=row['TPOT_ms']
        x=c.audit(dict(row),label,row['sent_payload'],name);assert x['success'] and not x['wrong_reuse'] and not x['NEW_reuse']
        assert x['TTFT_ms']==old_ttft and x['TPOT_ms']==old_tpot
        h={k.lower():v for k,v in row['headers'].items()};rid=h['x-request-id'];actual=index[rid]
        if not x['reused']:
            assert len(actual)==1 and actual[0]['status']=='completed' and actual[0]['output_work_units']==128
            assert x['actual_input_units']==x['expected_input_units'] and x['TPOT_ms'] is not None
        out.append(dict(sequence=x['sequence'],raw_line=i,client_request_id=x['request_id'],actual_request_id=rid,cohort=x['cohort'],
            reused=x['reused'],correct_reuse=x['correct_reuse'],cache_layer=h.get('x-cache-layer'),cache_status=x['cache_status'],TTFT_ms=x['TTFT_ms'],TPOT_ms=x['TPOT_ms'],mean_ITL_ms=x['mean_ITL_ms'],
            delivered_usage=x['usage'],origin_sim_input_units=x['actual_input_units'] if not x['reused'] else None,HIT_usage_is_old_cached_envelope=x['reused'],
            expected_input_units=x['expected_input_units'],messages_sha256=x['messages_sha256'],nonmodel_parameters_sha256=x['nonmodel_parameters_sha256'],semantic_query_ms=float(h['x-semantic-query-ms']) if h.get('x-semantic-query-ms') else None,actual_stages=actual))
    assert sorted(x['sequence'] for x in out)==list(range(len(out)))
    assert len({x['actual_request_id'] for x in out})==len(out)
    primes=read(a/'raw/primes.json');assert len(primes)==4 and all(x['success'] and not x['reused'] for x in primes)
    allrows[name]=out;origin=[x for x in out if not x['reused']];span=(max(x['end_perf_ns'] for x in data)-min(x['start_perf_ns'] for x in data))/1e9
    summaries[name]=dict(n=len(out),success=len(out),errors=0,wrong_reuse=0,NEW_reuse=0,prime_excluded=4,TTFT_ms=c.metrics(x['TTFT_ms'] for x in out),all_request_TPOT_ms=c.metrics(x['TPOT_ms'] for x in out),origin_TPOT_ms=c.metrics(x['TPOT_ms'] for x in origin),origin_request_mean_ITL_ms=c.metrics(x['mean_ITL_ms'] for x in origin),RPS=len(out)/span,origin_RPS=len(origin)/span,replay_n=len(out)-len(origin),cohorts=dict(collections.Counter(x['cohort'] for x in out)),actual_origin_replicas=dict(collections.Counter(s['backend_id'] for x in origin for s in x['actual_stages'])),actual_origin_GPU_groups=dict(collections.Counter(s['gpu_id'] for x in origin for s in x['actual_stages'])),first32_TTFT_ms=c.metrics(x['TTFT_ms'] for x in out if x['sequence']<32),after_first32_TTFT_ms=c.metrics(x['TTFT_ms'] for x in out if x['sequence']>=32))
    tail=[x for x in out if x['TTFT_ms']>=summaries[name]['TTFT_ms']['p99']]
    summaries[name]['own_P99_tail']=dict(n=len(tail),first32=sum(x['sequence']<32 for x in tail),sources=dict(collections.Counter(('HIT' if x['reused'] else x['actual_stages'][0]['gpu_id']+'/'+x['actual_stages'][0]['backend_id'])+' '+x['cohort'] for x in tail)))
    summaries[name]['cache_reuse_correctness_scope']='NOT_APPLICABLE_DIRECT_ARM' if name=='D' else 'STRICT_ORIGINAL_GT_ON_ALL_HIT_MERGED'
    summaries[name]['cache_reuse_evaluated_n']=len(out)-len(origin)
    c.save(Path(name)/'requests-recomputed.json',out)
d,g=summaries['D'],summaries['G'];byD={x['sequence']:x for x in allrows['D']};matched=[x for x in allrows['G'] if x['sequence'] in byD]
assert all(x['messages_sha256']==byD[x['sequence']]['messages_sha256'] and x['nonmodel_parameters_sha256']==byD[x['sequence']]['nonmodel_parameters_sha256'] for x in matched)
assert all(x['origin_sim_input_units']==byD[x['sequence']]['origin_sim_input_units'] for x in matched if not x['reused'])
line=.6*d['TTFT_ms']['p99'];over=[x for x in allrows['G'] if x['TTFT_ms']>line];counts=collections.Counter(('HIT' if x['reused'] else x['actual_stages'][0]['gpu_id']+'/'+x['actual_stages'][0]['backend_id'])+' '+x['cohort'] for x in over)
cache=read(R/'G/cache-after.json');tailrows=[x for x in allrows['G'] if x['TTFT_ms']>=g['TTFT_ms']['p99']]
for x in tailrows:
    x['engine_first_content_ms']=None if x['reused'] else x['actual_stages'][0].get('first_content_elapsed_ms')
    x['outside_engine_first_content_window_ms']=x['TTFT_ms']-x['engine_first_content_ms'] if x['engine_first_content_ms'] is not None and x['engine_first_content_ms']>=0 else None
c.save('G-tail.json',tailrows);c.save('G-over-reference-line.json',over)
reductions=dict(TTFT_P99=1-g['TTFT_ms']['p99']/d['TTFT_ms']['p99'],all_request_mean_TPOT=1-g['all_request_TPOT_ms']['mean']/d['all_request_TPOT_ms']['mean'],origin_mean_TPOT=1-g['origin_TPOT_ms']['mean']/d['origin_TPOT_ms']['mean'],RPS_ratio=g['RPS']/d['RPS'])
fn=read(R/'functional/result.json');cancel=next(x for x in fn['records'] if x['intentional_cancel']);assert cancel['actual_stages'][0]['status']=='cancelled_or_incomplete' and 0<cancel['actual_stages'][0]['output_work_units']<128
cancel_logs=[]
for i,l in enumerate((R/'functional/logs/gateway.log').read_text('utf-8').splitlines(),1):
    if not l.startswith('{'):continue
    try:j=json.loads(l)
    except ValueError:continue
    if j.get('request_id')==cancel['headers'].get('X-Request-Id') or (j.get('status')==499):cancel_logs.append(dict(line=i,event=j))
diagnosis=dict(status='CLOSED_NEW_ESTIMATED_DG_DIAGNOSIS_RECOMPUTED',target=read(R/'target-freeze.json'),new_scene_only=True,formal_pairs=0,arms=summaries,diagnostic_comparison=reductions,
    all_request_input_equivalence=dict(common_prefix_requests=len(matched),messages_and_nonmodel_parameters_equal=True,origin_usage_units_equal=True,mock_input_units_absent_both=True,HIT_cached_prompt_usage_not_used_as_current_origin_witness=True),
    same_pair_40percent_reference_line_ms=line,G_over_reference_line_count=len(over),G_over_reference_line_sources=dict(counts),G_tail=tailrows,
    G_semantic_query_ms=c.metrics(x['semantic_query_ms'] for x in allrows['G']),G_tail_semantic_query_ms=c.metrics(x['semantic_query_ms'] for x in tailrows),
    G_backend_actual_stage_counters=dict(statuses=dict(collections.Counter(s['status'] for s in read(R/'G/stages.json'))),generated_output_work_units=sum(s['output_work_units'] for s in read(R/'G/stages.json'))),
    cache_before=read(R/'G/cache-before.json'),cache_after_pre_shutdown=cache,phase_proof=phaseproof,resources=resources,functional_cancel_native_events=cancel_logs,
    ranked_bottlenecks=[dict(rank=1,item='native G first-content tail',requests=len(tailrows),first32=sum(x['sequence']<32 for x in tailrows),source= 'G-tail.json; same-attempt M13 windows and semantic query header supplied; beforeDo/overlap decomposition not observable with loggingOFF'),dict(rank=2,item='all origin TPOT and one-request ITL',ratio=g['origin_TPOT_ms']['mean']/d['origin_TPOT_ms']['mean'],source='new shared profile equalGPU groups; no legacyfast/slow classification'),dict(rank=3,item='private write/profile lifecycle and speculative GPU work',source='cache-after,bank-after,collection-after-drain and exact stage terminal counters; preserve write-on, do not claim acceptedstores==durablewrites')],
    guardrails=dict(all_native_http_and_reuse_quality_pass=True,new_P99_target_met=reductions['TTFT_P99']>=.4,new_meanTPOT_target_met=reductions['all_request_mean_TPOT']>=.3,not_formal_acceptance=True),
    limitations=['One C32/60s fresh pair only, no formal600s3pairs and no realGPU/token performance','Profile checkpoint representative, complete pinnedstructural metadata/cell calibration gaps remain','Stage first-content is scheduler-event time; native client stop is first actual nonempty response content. Their duration difference is unattributed outside-window time, not causal cacheoverhead','No actualDo-start or decision score snapshots with loggingOFF; queue samples of unchosen replicas and physical counterfactuals UNKNOWN','Cache counters include4primes; new point count/file churn and successfuldrain do not by themselves prove perpoint body provenance','Some shared M13 prefix/pureTPOT metrics absent; actual M5validity snapshots retain unavailable as unavailable'],
    validation=dict(raw_complete_and_gt_recomputed=True,origin_prompt_and_output_units_recomputed=True,stage_identity_joined=True,all_three_phases_closed=True,no_new_load_from_recomputation=True))
c.save('diagnosis.json',diagnosis)
first32=[x for x in allrows['G'] if x['sequence']<32]
diagnosis['startup_burst_evidence']=dict(first32_attempt_GPU_groups=dict(collections.Counter(s['gpu_id'] for x in first32 for s in x['actual_stages'])),
    first32_delivered_origin_GPU_replica=dict(collections.Counter(s['gpu_id']+'/'+s['backend_id'] for x in first32 if not x['reused'] for s in x['actual_stages'])),
    all7_P99_tail_gpu1=all(not x['reused'] and all(s['gpu_id']=='gpu-1' for s in x['actual_stages']) for x in tailrows),
    tail_engine_first_content_ms=c.metrics(x['engine_first_content_ms'] for x in tailrows),tail_semantic_query_ms=c.metrics(x['semantic_query_ms'] for x in tailrows),
    interpretation='Observed first32 dispatch skew and actual scheduler first-content delays, not proofwhy M7 selected them or that unusedGPU0 could accept a particular request safely.')
diagnosis['actual_prime_mapping']={}
for armname in ('D','G'):
    stages_by_id=collections.defaultdict(list)
    for s in read(R/armname/'stages.json'):stages_by_id[s['request_id']].append(s)
    prime=[]
    for row in read(R/armname/'raw/primes.json'):
        headers={k.lower():v for k,v in row['headers'].items()}
        prime.append(dict(client_request_id=row['request_id'],actual_request_id=headers.get('x-request-id'),G_logical_backend=headers.get('x-backend-id'),actual_stages=stages_by_id[headers.get('x-request-id')],usage=row['usage']))
    diagnosis['actual_prime_mapping'][armname]=prime
diagnosis['ranked_bottlenecks'][0]=dict(rank=1,item='first32 actual sharedGPU scheduling / dispatch concentration',tail_requests=7,all_first32=True,all_gpu1=True,
    first32_actual_attempts_gpu1=28,first32_actual_attempts_gpu0=4,tail_engine_first_content_range_ms=[min(x['engine_first_content_ms'] for x in tailrows),max(x['engine_first_content_ms'] for x in tailrows)],
    tail_semantic_query_range_ms=[min(x['semantic_query_ms'] for x in tailrows),max(x['semantic_query_ms'] for x in tailrows)],
    causation_limit='Same-attempt scheduler wait dominates these7 tails; exact Pick scores/admission chronology and counterfactual group capacity absent. Do not treat all elapsed minus queue/prefill fields as an identified wait stage.')
c.save('diagnosis.json',diagnosis)
result['independent_recompute']='PASS';result['diagnosis_path']=str(R/'diagnosis.json');result['next_action']='Return window; coordinator discussions choose any next factor based only on this new-scene evidence. No further load authorized.'
result['conclusions']=[f"新estimated场景D/G=480/681条，G233次严格GT复用、错复用/NEW复用0；P99{d['TTFT_ms']['p99']:.3f}→{g['TTFT_ms']['p99']:.3f}ms，未达到降低40%的目标。",f"等请求TPOT{d['all_request_TPOT_ms']['mean']:.3f}→{g['all_request_TPOT_ms']['mean']:.3f}ms/模拟工作单位；仅同场景诊断，不是正式验收。",'7条G-P99尾部全部位于首32条且回源GPU1；首32次尝试GPU1/GPU0=28/4。该7条backend首正文491–640ms，L3仅2–11ms，先研讨同卡冷启动派发/调度等待；M7具体评分原因仍UNKNOWN。','cache.read_only=false保持写入/画像，G预停止452次semantic store包括4prime；functional与G各完整私有bank，原GT/守卫不改。三阶段均正常退出、资源与端口归零。']
c.save('result.json',result)
print(json.dumps(dict(status=diagnosis['status'],comparison=reductions,over_line=len(over),over_sources=dict(counts),G_tail_first32=sum(x['sequence']<32 for x in tailrows),G_tail=len(tailrows)),ensure_ascii=False))
