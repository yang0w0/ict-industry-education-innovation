"""One closed runtime23 pair; source-bound costs/resources and complete access coverage."""
from pathlib import Path
import collections,datetime as dt,gzip,hashlib,importlib.util,json,math,re,sys
import psutil

BASE=Path(__file__).resolve().parents[2];RUN=BASE/'t-01a1a60b/b3'
SEAL=BASE/'dual-track-20261104-01a1a60b/route-b23';OUT=Path(__file__).resolve().parent
for p in (BASE,SEAL,BASE/'takeover-20261104-01a1a514/overlap-v19'):sys.path.insert(0,str(p))
import overlap_do_verifier_v1 as original_metrics
import overlap_do_cost_v1 as original_cost
read=lambda p:json.loads(Path(p).read_text('utf-8-sig'))
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rows(path):
    opening=gzip.open if str(path).endswith('.gz') else open
    with opening(path,'rt',encoding='utf-8') as stream:
        for line in stream:
            text=re.sub(r'^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2} ','',line,count=1)
            if text.lstrip().startswith('{'):yield json.loads(text)
def stats(values):
    values=[v for v in values if type(v) in (int,float) and math.isfinite(v)]
    if not values:return {'observed':0,'mean':None,'p99_nearest_rank':None,'min':None,'max':None}
    ordered=sorted(values)
    return {'observed':len(values),'mean':sum(values)/len(values),'p99_nearest_rank':ordered[math.ceil(.99*len(ordered))-1],'min':ordered[0],'max':ordered[-1]}

ledger_sha=sha(BASE/'load-ledger.jsonl');decision=read(RUN/'DO-value-and-cost-decision.json')
checkpoint=read(RUN/'checkpoint-c064-route-b-modular-do-v23-v1.json')
spec=importlib.util.spec_from_file_location('independent_closed_runtime23',SEAL/'native_do_binding_v23.py')
binding=importlib.util.module_from_spec(spec);spec.loader.exec_module(binding)
protocol,graph=binding.c.verify_frozen(64,RUN)
labels={r['session_id']:r['cohort'] for r in rows(RUN/'data/c064/labels.jsonl')}
checks={'frozen_source_binary_config_collector_bindings_current':True,'complete_two_new_windows':checkpoint['state']=='complete' and checkpoint['completed_windows']==2 and checkpoint['reused_direct_closed_evidence'] is False and checkpoint['capture_integrity'] is True,'same_C64_native60_workload':protocol['tier']=={'C':64,'workers':8,'record_processors':4,'cap':6000,'duration':60,'grace':120}}
metrics={};costs={};gates={};access={};cohorts={};resources={};owned={};sources={};windows={}
for role,sub in [('direct','nc'),('gateway','nt')]:
    batch=RUN/'batches'/('c064-'+role);gate=read(batch/'matrix-integrity-verification.json');gates[role]=gate
    cost=original_cost.verify(batch,gate,role);saved=read(batch/'overlap-cost-verification.json');costs[role]=cost
    checks[role+'_cost_reparsed_pass_complete']=cost['passed'] is True and cost['count_complete'] is True and not cost['issues'] and all(cost[k]==saved[k] for k in ['all_observed_Mock_records','all_executed_Mock_work_units','unknown_Do_only_or_stage_only_IDs'])
    for p,h in saved['source_sha256'].items():assert sha(p)==h;sources[p]=h
    metrics[role]=original_metrics.metrics(batch,gate,RUN/'data/c064/labels.jsonl')
    checks[role+'_metrics_match_original_decision']=metrics[role]==decision['metrics'][role]
    checks[role+'_original_capture_SSE_zero_errors_cancel']=gate['passed'] is True and gate['strict_result']['passed'] is True and gate['native_counters']['errors']==gate['native_counters']['cancelled']==0 and gate['raw_HTTP_status_counts']=={'200':gate['issued_count']} and gate['all_raw_SSE_complete_count']==gate['issued_count']
    checks[role+'_C64_actual_peak']=gate['strict_result']['http_observed_concurrency_all_responses']['peak']==64
    checks[role+'_TPOT_complete_denominator']=gate['strict_result']['valid_tpot_requests']==gate['issued_count']
    windows[role]=read(batch/'window.json')
    tracefile=batch/'artifacts/profile_export.jsonl.gz';mapping={};native=set()
    for trace in rows(tracefile):
        meta=trace['metadata'];uuid=meta['x_request_id'];assert uuid not in native;native.add(uuid)
        headers={k.lower():v for k,v in trace['trace_data']['response_headers'].items()}
        rid=uuid if role=='direct' else headers['x-request-id']
        assert rid not in mapping;mapping[rid]=labels[meta['conversation_id']]
    assert native==set(gate['expected_UUID_start']) and len(mapping)==gate['issued_count'];cohorts[role]=mapping
    if role=='gateway':
        selected={r['request_id'] for r in gate['gateway_scalar_observations']['scalar_records']}
        data=[x for x in rows(batch/'native/gateway.stdout.log.gz') if x.get('request_id') in selected]
        assert len(data)==len({x['request_id'] for x in data})==gate['issued_count'] and {x['request_id'] for x in data}==set(mapping)
        access={x['request_id']:x for x in data}
        config=read(batch/'configuration-verification.json')
        checks['gateway_actual_modular_overlap_false']=config['execution_core']=='modular' and config['overlap_upstream'] is False
        checks['NEW_all_MISS_no_cache_reuse']=all(x['cache_status']=='MISS' for rid,x in access.items() if mapping[rid]=='NEW')
    live=list(rows(batch/'resources.jsonl'));final=read(batch/'final-resource-check.json');role_final=read(batch/'final-role-resource-check.json');start=read(batch/'native-start-headroom.json')
    checks[role+'_saved_final_resource_pass']=final['passed'] is True and role_final['passed'] is True and not final['failures'] and not role_final['failures']
    checks[role+'_native12GiB_guard']=start['admitted'] is True and start['available_memory_bytes']>=12*1024**3
    checks[role+'_sampled_live_floors']=bool(live) and all(x['available_memory_bytes']>=7.5*1024**3 and x['volume_free_bytes']>=32*1024**3 and x['evidence_bytes']<768*1024**2 and x['aggregate_evidence_bytes']<24*1024**3 and not x['inventory_errors'] for x in live)
    resources[role]={'samples':len(live),'RAM_available_bytes':stats(x['available_memory_bytes'] for x in live),'disk_free_bytes':stats(x['volume_free_bytes'] for x in live),'window_evidence_bytes':stats(x['evidence_bytes'] for x in live),'global_evidence_bytes':stats(x['aggregate_evidence_bytes'] for x in live),'Mock_running_point_samples':stats(x.get('mock_running') for x in live),'native_start':start,'precise_continuous_occupancy':None,'cpu_scope':'Resource role samples retained in original resources.jsonl; point sampling is not continuous occupancy or exact arrival rate.'}
    close=read(RUN/f'c064/{sub}/role-closed.json');observer=read(batch/'native-observer-parent-closure.json');marker=read(batch/'record-end-observation-verification.json');processor=read(batch/'native-processor-ownership-verification.json')
    checks[role+'_saved_owner_and_native_closure']=close['closed'] is True and not close['surviving_owned_pids'] and close['error'] is None and observer['passed'] is True and marker['passed'] is True and processor['passed'] is True
    for p in [*close['processes'],*observer['actual_native_identities']]:owned[(p['pid'],p['create_time'])]=p
    for name in ['matrix-integrity-verification.json','overlap-cost-verification.json','resources.jsonl','final-resource-check.json','final-role-resource-check.json','native-start-headroom.json','native-observer-parent-closure.json','record-end-observation-verification.json','native-processor-ownership-verification.json','window.json']:sources[str(batch/name)]=sha(batch/name)

data=list(access.values());abandoned=[x for x in data if x.get('request_execution_lookup_abandoned') is True]
coverage={'denominator':len(data),'cohorts':dict(collections.Counter(cohorts['gateway'].values())),'core_modes':dict(collections.Counter(x.get('request_execution_core','ABSENT') for x in data)),'headers_abandoned_count':len(abandoned),'headers_abandoned_fraction':len(abandoned)/len(data),'outcomes':dict(collections.Counter(x.get('request_execution_selected_outcome','ABSENT') for x in data)),'explicit_late_HIT_counts':dict(collections.Counter(str(x.get('request_execution_discarded_lookup_hit','ABSENT')) for x in data)),'explicit_late_panic_counts':dict(collections.Counter(str(x.get('request_execution_discarded_lookup_panic','ABSENT')) for x in data)),'explicit_join_counts':dict(collections.Counter(str(x.get('request_execution_lookup_joined','ABSENT')) for x in data)),'callback_entry_counts':dict(collections.Counter(str(x.get('request_execution_pre_adapter_callback_entered','ABSENT')) for x in data)),'Do_counts':dict(collections.Counter(x.get('semantic_overlap_do_calls','ABSENT') for x in data)),'skip_field_counts':dict(collections.Counter(str(x.get('request_execution_pre_adapter_skips','ABSENT')) for x in data)),'pre_adapter_skip_branch_observed':0,'skip_zero_basis':'All1952 explicitly entered callback and each Do_count=1; field absence alone is not converted to0.','semantic_writeback_skip_counts':dict(collections.Counter(str(x.get('request_execution_semantic_writeback_skipped','ABSENT')) for x in data)),'cleanup_ns':stats(x.get('request_execution_cleanup_ns') for x in data),'cleanup_zero_note':'Observed zero durations are clock measurements, not proof that cleanup is free.','abandoned_requests':[]}
checks['complete_modular_core_and_terminal_cleanup']=all(x.get('request_execution_core')=='modular' and x.get('request_execution_lookup_joined') is True and type(x.get('request_execution_cleanup_ns')) is int and x['request_execution_cleanup_ns']>=0 for x in data)
checks['all_callback_entry_counts_consistent']=all(x.get('request_execution_pre_adapter_callback_entered') is True and x.get('semantic_overlap_do_calls')==1 and x.get('request_execution_pre_adapter_skips') is None for x in data)
for x in abandoned:
    coverage['abandoned_requests'].append({'request_id':x['request_id'],'cohort':cohorts['gateway'][x['request_id']],'path':x['cache_status'],'actual_Do_return_elapsed_ns':x.get('semantic_overlap_do_return_elapsed_ns'),'returned_status':x.get('semantic_overlap_returned_status'),'synthetic_selection_elapsed_ns':x.get('semantic_overlap_lookup_done_elapsed_ns'),'actual_lookup_finished_elapsed_ns':x.get('request_execution_lookup_finished_elapsed_ns'),'actual_lookup_finished_minus_Do_return_ns':x['request_execution_lookup_finished_elapsed_ns']-x['semantic_overlap_do_return_elapsed_ns'],'actual_final_lookup_reason':x.get('request_execution_abandoned_lookup_reason'),'actual_failed':x.get('request_execution_abandoned_lookup_failed'),'actual_timed_out':x.get('request_execution_abandoned_lookup_timed_out'),'semantic_writeback_skipped':x.get('request_execution_semantic_writeback_skipped'),'discarded_hit':x.get('request_execution_discarded_lookup_hit'),'discarded_panic':x.get('request_execution_discarded_lookup_panic')})
coverage['lookup_vs_actual_adapter_return_order']=dict(collections.Counter('before' if x['request_execution_lookup_finished_elapsed_ns']<x['semantic_overlap_do_return_elapsed_ns'] else 'equal' if x['request_execution_lookup_finished_elapsed_ns']==x['semantic_overlap_do_return_elapsed_ns'] else 'after' for x in data))
coverage['timing_scope']='Do return is actual adapter return, not a wire-header timestamp; for3 abandoned2xx cases response availability precedes selection. No headers are inferred from firstbody. Actual lookup finish and synthetic selection are separate fields.'

stage_summary={}
fields=['queue_wall_ms','prefill_wall_ms','decode_wall_ms','decode_sleep_sum_ms','first_content_elapsed_ms','generation_done_elapsed_ms','output_work_units']
for role in ['direct','gateway']:
    selected=[x for x in costs[role]['requests'] if x['request_id'] in cohorts[role]]
    groups={'NEW':[x for x in selected if cohorts[role][x['request_id']]=='NEW'],'DIRECT' if role=='direct' else 'MISS':[x for x in selected if role=='direct' or x['actual_delivery_path']=='MISS']}
    stage_summary[role]={}
    for name,requests in groups.items():
        stages=[x['raw_stage_records'][0] for x in requests if len(x['raw_stage_records'])==1]
        stage_summary[role][name]={'requests':len(requests),'single_stage_coverage':len(stages),'metrics':{key:stats(x.get(key) for x in stages) for key in fields},'first_content_to_generation_done_ms':stats(x['generation_done_elapsed_ms']-x['first_content_elapsed_ms'] for x in stages if type(x.get('generation_done_elapsed_ms')) in (int,float) and type(x.get('first_content_elapsed_ms')) in (int,float)),'scope':'Existing backend stage durations/work units only. The derived same-clock post-first-content span is not the primary client NEW TPOT metric or exact remote lifetime; missing values remain unknown.'}

stable=[]
for path in sorted(RUN.glob('stable-headroom-*.json')):
    x=read(path);sources[str(path)]=sha(path)
    if x['schema']=='B22_b2_stable_prearm_headroom_v1':
        okay=x['admitted'] is True and len(x['samples'])==7 and all(s['available_memory_bytes']>=16*1024**3 for s in x['samples']) and x['samples'][-1]['elapsed_seconds']>=30
        stable.append({'remaining_arms':x['remaining_arms'],'seven_sample30s_pass':okay,'minimum_RAM_bytes':min(s['available_memory_bytes'] for s in x['samples']),'span_seconds':x['samples'][-1]['elapsed_seconds'],'path':str(path)})
    else:assert x['admitted'] is True and x['available_memory_bytes']>=16*1024**3 and sha(x['stable_window_witness']['path'])==x['stable_window_witness']['sha256']
checks['both_actual_stable_precharge_windows_pass']=len(stable)==2 and {x['remaining_arms'] for x in stable}=={1,2} and all(x['seven_sample30s_pass'] for x in stable)
for path in RUN.glob('admission-*.json'):
    x=read(path);assert x['admitted'] is True and not x['failures'];sources[str(path)]=sha(path)
current=[]
for (pid,created),p in owned.items():
    try:
        actual=psutil.Process(pid);state='PID_reused_original_exited' if abs(actual.create_time()-created)>.02 else ('original_alive' if actual.is_running() else 'original_exited')
    except psutil.NoSuchProcess:state='PID_absent_original_exited'
    except psutil.AccessDenied:state='unknown_access_denied'
    current.append({'pid':pid,'create_time':created,'state':state})
checks['all_known_owned_original_identities_currently_exited']=all(x['state'] in ['PID_reused_original_exited','PID_absent_original_exited','original_exited'] for x in current)
ledger=list(rows(BASE/'load-ledger.jsonl'));charges=[x for x in ledger if x.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION' and Path(x.get('path',''))==RUN];total=22402+sum(x['charged_seconds'] for x in ledger if x.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION')
checks['pair500_total40762_hold_unchanged']=len(charges)==2 and sum(x['charged_seconds'] for x in charges)==500 and total==40762 and protocol['formal_hold_seconds']==14640
checks['new_arms_serial']=windows['direct']['finished_at_utc']<windows['gateway']['started_at_utc']
checks['review_did_not_change_ledger']=sha(BASE/'load-ledger.jsonl')==ledger_sha
metric_gate=original_metrics.value_gate(metrics['direct'],metrics['gateway'])
report={'schema':'runtime23_b3_closed_pair_independent_review_v1','at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'integrity_accepted_with_declared_scope':all(checks.values()),'checks':checks,'classification':'COMPLETE_SAME_PAIR_DIAGNOSTIC_INTEGRITY_PASS_PERFORMANCE_TARGET_FAIL','valid_qualified_goal_pair':False,'formal_pairs_added':0,'qualified_independent_pairs_added':0,'project_complete':False,'metrics':metrics,'three_metric_gate':metric_gate,'native_throughput_relative_increase':metrics['gateway']['native_complete_throughput']/metrics['direct']['native_complete_throughput']-1,'core_coverage':coverage,'finite_NEW_and_MISS_upstream_stage_diagnostics':stage_summary,'resource_summary':resources,'actual_precharge_stability':stable,'owned_process_current_identity_checks':current,'cost_scope':{role:{k:costs[role].get(k) for k in ['passed','count_complete','count_complete_scope','count_complete_scope','all_observed_Mock_records','all_executed_Mock_work_units','total_known_Do_calls_including_four_primes','Mock_status_counts','unknown_Do_only_or_stage_only_IDs','duplicate_backend_IDs','unexpected_backend_IDs','invalid_backend_records','conditional_no_channel_overflow','shutdown_flush_ACK','precise_remote_lifetime_complete']} for role in costs},'budget':{'before':40262,'pair_charge_seconds':500,'after':total,'formal_hold_seconds':14640,'refund':False},'evidence_sha256':sources,'ledger_sha256':ledger_sha,'limitations':['Count-complete remote stage accounting is accepted only in the original declared scope. Precise per-request remote lifetime/stop ACK remains incomplete; D four anonymous primes have aggregate cost only.','Native read markers are after SSE-reader loop and before HTTP contexts exit; complete HTTP-call-return timing is not reconstructed.','Resource samples are discrete and cannot prove continuous RAM/occupancy or an exact arrival rate.','TPOT improvement includes cache delivery; it is not backend generation acceleration. Mock work units are not actual model tokens.','Only3/1952 headers-abandon decisions and0 pre-adapter skip branches were exercised; unchanged candidate repetition or unsupported parameter sweeps are not recommended.','Two main performance gates fail. This local60s pair does not satisfy3 qualified independent pairs, official long tests or realPPU qualification.','Minecraft was not closed/paused/trimmed; reviewer launched no services, compilation or new load. Goal tool status is not changed or asserted active.']}
assert report['integrity_accepted_with_declared_scope'],[k for k,v in checks.items() if not v]
with (OUT/'b23-b3-pair-review-v1.json').open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=True,indent=2)
summary={'classification':report['classification'],'integrity_accepted_with_declared_scope':True,'metrics':metrics,'reductions':metric_gate['reductions'],'core_coverage':{k:coverage[k] for k in ['denominator','core_modes','headers_abandoned_count','headers_abandoned_fraction','outcomes','explicit_late_HIT_counts','explicit_late_panic_counts','explicit_join_counts','callback_entry_counts','Do_counts','pre_adapter_skip_branch_observed','semantic_writeback_skip_counts','cleanup_ns','abandoned_requests','lookup_vs_actual_adapter_return_order']},'stage_diagnostics':stage_summary,'budget':report['budget'],'qualified_pairs_added':0}
with (OUT/'b23-b3-summary-v1.json').open('x',encoding='utf-8') as f:json.dump(summary,f,ensure_ascii=True,indent=2)
print(json.dumps({'integrity_accepted':True,'failed_checks':[],'coverage':summary['core_coverage'],'reductions':metric_gate['reductions'],'NEW_stage_means':{role:{k:v['mean'] for k,v in stage_summary[role]['NEW']['metrics'].items()} for role in stage_summary},'budget':report['budget']},ensure_ascii=True))
