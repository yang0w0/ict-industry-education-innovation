"""One closed-only independent decision for the fixed512 repaired routing diagnostic."""
from pathlib import Path
import json,math,sys,types
BASE=Path(__file__).resolve().parent;ROOT=BASE/'replica-policy-diagnostic-002';sys.path.insert(0,str(ROOT))
import controller as c
import verify_replica_v1 as verify
import replica_stack_v1 as stack_code
from metrics_identity import validate_node_metrics
import independent_verify as strict
import matrix_report_v1 as reporter
from matrix_timed_verify_v2 import rows,gateway_observations
from native_phase_log_gate_v1 import verify as phase_verify
from record_end_observation_gate_v2 import verify as marker_verify


def main():
    target=ROOT/'independent-pair-review.json';assert not target.exists()
    protocol,g=c.verify_frozen();plan=c.read(c.PLAN);report=c.read(ROOT/'result/pair-summary.json');ledger=c.sha(BASE/'load-ledger.jsonl')
    checkpoint=c.read(ROOT/'checkpoint.json');assert checkpoint['state']=='complete' and checkpoint['completed_windows']==checkpoint['expected_windows']==2 and checkpoint['formal_pairs_completed']==0
    source={str(ROOT/'checkpoint.json'):c.sha(ROOT/'checkpoint.json'),str(c.PROTOCOL):c.sha(c.PROTOCOL),str(c.PLAN):c.sha(c.PLAN),str(ROOT/'result/pair-summary.json'):c.sha(ROOT/'result/pair-summary.json')}
    arms={};details={};stages={};observations={};normalized=[]
    for policy,state in (('weighted_cost','nc'),('first_token','nt')):
        batch=ROOT/'batches'/policy;base=ROOT/'s'/state
        full=strict.verify(batch,'l3',512,labels=ROOT/'labels.jsonl',inputs=ROOT/'requests.jsonl',protocol=c.PROTOCOL)
        assert full['passed'] is True
        phase=phase_verify(batch,cap=512,duration=None);assert phase['passed'] is True
        counter=phase['native_counters'];assert (counter['issued'],counter['completed_including_errors'],counter['errors'],counter['cancelled'])==(512,512,0,0)
        owned=verify.owned_resources_closed(batch,base);assert owned['passed'] is True
        raw=list(rows(batch/'artifacts/profile_export_raw.jsonl'));assert len(raw)==512
        expected={r['metadata']['x_request_id']:r['start_perf_ns'] for r in raw};assert len(expected)==512
        marker=marker_verify(batch/'artifacts/native-record-end-v1',expected,expected_count=512);assert marker['passed'] is True
        c.parent.parent_gate.bind_parent_closure_to_gate(phase['parent_closure'],marker)
        links=c.parent.processor_links(batch,{'strict_result':full,'expected_UUID_start':expected,'issued_count':512},marker);assert links['passed'] is True and links['covered_requests']==512
        traces=list(rows(batch/'artifacts/profile_export.jsonl'));stage=verify.stage_union(batch,traces,full);assert stage['passed'] is True
        observed=gateway_observations(batch,traces);assert observed['passed'] is True
        actual=stack_code.actual_config(batch,policy,g.acquire);normalized.append(actual['normalized_config_sha256'])
        private=batch/'native/private/gateway.yaml';config=g.acquire.YAML(typ='safe').load(private.read_text('utf-8'));ports=c.read(batch/'native/ready.json')['ports']
        capture=c.read(batch/'pre-native-registry-gate.json');assert capture['passed'] is True
        population=stack_code.registry_population(c.read(batch/'pre-native-instances.json'),c.read(batch/'pre-native-explain.json'),config,ports,g.native.MODEL)
        assert population['passed'] is True and len(population['target_instance_ids'])==3
        for event in capture['captures']:
            assert event['http_status']==200 and c.sha(event['original_encoded_path'])==event['original_encoded_sha256'] and c.sha(event['decoded_path'])==event['decoded_sha256']
        models=stack_code.expected_metric_models(types.SimpleNamespace(base=base,_ports=ports))
        samples=list(rows(batch/'resources.jsonl'));assert samples
        for sample in samples:
            assert sample['inventory_errors']==[] and sample['available_memory_bytes']>=c.LIMITS['memory_floor_bytes']+c.LIMITS['next_action_memory_reserve_bytes']
            assert sample['aggregate_evidence_bytes']<c.LIMITS['aggregate_early_bytes'] and sample['evidence_bytes']<c.LIMITS['arm_early_bytes']
            nodes=sample['mock_nodes'];assert len(nodes)==3
            for (key,node),record in zip(stack_code.NODES,nodes):assert record['node']==node and validate_node_metrics(record,node=node,model=models[key])['mock_node_identity_valid'] is True
        head=c.read(batch/'native-start-headroom.json');assert head['admitted'] is True and head['available_memory_bytes']>=c.HEADROOM
        for name in ('final-resource-check.json','final-role-resource-check.json'):
            value=c.read(batch/name);assert value['passed'] is True and value['failures']==[]
        adapter=ROOT/f'result/{policy}-report-input.json';view=c.read(adapter)
        assert view['passed'] is True and view['issued_count']==512 and view['native_counters']==counter and view['strict_result']['counts']==full['counts']
        out,detail=reporter.arm(batch,adapter,batch/'record-end-observation-verification.json')
        assert out==report['arms'][policy]
        assert out['whole_request_TPOT_mean_ms_per_Mock_unit']==full['independent_request_arithmetic_mean_tpot_ms']
        assert len(detail)==512 and sum(r['cohort']=='NEW' for r in detail)==sum(r['cohort']=='REPEAT' for r in detail)==256
        assert all(r['path']=='MISS' for r in detail if r['cohort']=='NEW')
        assert all(out['groups'][key]['requests']==0 for key in ('L1','L2','MERGED'))
        arms[policy]={'native_TTFT_mean_P50_P90_P95_P99_ms':{key:out['native_TTFT_ms'][key] for key in ('avg','p50','p90','p95','p99')},
            'NEW_TTFT_P99_ms':out['groups']['NEW']['ttft_ms']['p99'],'MISS_TTFT_P99_ms':out['groups']['MISS']['ttft_ms']['p99'],
            'full_request_TPOT_mean_ms_per_Mock_unit':out['whole_request_TPOT_mean_ms_per_Mock_unit'],
            'NEW_window_P99_ms_per_Mock_unit':out['NEW_generation_window_P99_ms_per_Mock_unit'],
            'effective_completion_RPS':512/counter['elapsed_seconds_including_drain'],'native_phase_elapsed_including_drain_seconds':counter['elapsed_seconds_including_drain'],
            'native_credits':counter,'NEW':256,'REPEAT':256,'real_REPEAT_L3':out['groups']['REPEAT/L3']['requests'] if 'REPEAT/L3' in out['groups'] else 0,
            'output_counts':full['counts'],'error_classification':full['request_error_classification'],
            'per_node_generation':stage['per_node_generation_counts'],'registry_three_targets':population,
            'owned_PIDctime_closed':len(owned['actual_observed_identities']),'resource_samples':len(samples),
            'minimum_available_memory_bytes':min(s['available_memory_bytes'] for s in samples),'prePopen_headroom_bytes':head['available_memory_bytes'],
            'read_marker_concurrency':out['observed_read_marker_concurrency_by_tier'],'normalized_configuration_sha256':actual['normalized_config_sha256']}
        details[policy]=detail;stages[policy]={r['request_id']:r['stage'] for r in stage['requests']};observations[policy]={r['request_id']:r for r in observed['scalar_records']}
        for name in ('window.json','whole-verification.json','resources.jsonl','owned-resource-identity-closure.json','native-phase-log-verification.json','independent-verification.json','record-end-observation-verification.json','native-processor-ownership-verification.json','three-node-stage-verification.json','pre-native-registry-gate.json','configuration-verification.json','final-resource-check.json','final-role-resource-check.json'):source[str(batch/name)]=c.sha(batch/name)
        source.update(phase['source_artifact_sha256']);source.update(stage['source_sha256'])
    assert normalized[0]==normalized[1]
    old,new=arms['weighted_cost'],arms['first_token'];comparisons={};checks={}
    for label,key in (('ALL','native_TTFT_mean_P50_P90_P95_P99_ms'),('NEW','NEW_TTFT_P99_ms'),('MISS','MISS_TTFT_P99_ms')):
        a=old[key]['p99'] if label=='ALL' else old[key];b=new[key]['p99'] if label=='ALL' else new[key]
        relative=(a-b)/a;absolute=a-b;comparisons[label]={'control_ms':a,'first_token_ms':b,'relative_improvement':relative,'absolute_improvement_ms':absolute}
        checks[label+'_TTFT']=relative>=c.VALUE_GATE['ALL_NEW_MISS_TTFT_P99_min_relative_improvement'] and absolute>=c.VALUE_GATE['ALL_NEW_MISS_TTFT_P99_min_absolute_improvement_ms']
    for label,key,limit in (('full_mean_TPOT','full_request_TPOT_mean_ms_per_Mock_unit',c.VALUE_GATE['max_full_mean_TPOT_regression']),('NEW_window_P99','NEW_window_P99_ms_per_Mock_unit',c.VALUE_GATE['max_NEW_window_P99_regression'])):
        a,b=old[key],new[key];comparisons[label]={'control':a,'first_token':b,'relative_improvement':(a-b)/a};checks[label+'_regression']=b<=a*(1+limit)
    ratio=new['effective_completion_RPS']/old['effective_completion_RPS'];comparisons['completion_RPS_ratio']=ratio;checks['completion_throughput']=ratio>=c.VALUE_GATE['min_effective_completion_throughput_ratio'];checks['full_integrity_zero_error_contamination']=True
    passed=all(checks.values());assert passed==report['value_gate_passed']==report['worth_60second_D_O_validation']
    waiting={}
    for policy in c.ROLES:
        waiting[policy]={}
        for group in ('NEW','MISS'):
            chosen=sorted([r for r in details[policy] if r['cohort']=='NEW' or group=='MISS' and r['path']=='MISS'],key=lambda r:r['ttft_ms'])[math.ceil(.99*sum(r['cohort']=='NEW' or group=='MISS' and r['path']=='MISS' for r in details[policy]))-1]
            scalar=observations[policy][chosen['response_request_id']];attempts=scalar['segments_ns'].get('attempts',[])
            waiting[policy][group]={'request_id':chosen['response_request_id'],'cohort':chosen['cohort'],'client_TTFT_ms':chosen['ttft_ms'],'semantic_reason':scalar['semantic_reason'],
                'handler_to_dispatch_ns':attempts[0].get('handler_to_dispatch_ns') if attempts else None,'gateway_first_visible':scalar['gateway_observation'].get('upstream_first_visible'),
                'same_request_Mock_stages':stages[policy].get(chosen['response_request_id'])}
    for name,digest in source.items():assert c.sha(name)==digest
    assert c.sha(BASE/'load-ledger.jsonl')==ledger
    result={'accepted_integrity':True,'scope':'Independent completed same3Mock fixed512 two-strategy auxiliary decision only',
        'protocol_sha256':c.sha(c.PROTOCOL),'plan_sha256':c.sha(c.PLAN),'checkpoint_sha256':c.sha(ROOT/'checkpoint.json'),'review_script_sha256':c.sha(Path(__file__)),
        'arms':arms,'comparisons':comparisons,'frozen_value_checks':checks,'value_gate_passed':passed,'worth_60second_D_O':passed,
        'route_decision':'STOP_THIS_ROUTE_NO_MORE_PARAMETER_OR_EXPERIMENT_SCAN' if not passed else 'Only decide whether same-topology C32/C64 native60 paired comparison is worth consideration; no automatic acceptance',
        'NEW_and_MISS_nearest_P99_request_examples':waiting,'waiting_scope':'Exact same-ID source stages only. Mock decode_wall covers the full generation and is not added to prefill/queue to estimate TTFT. No subtraction of overall percentiles. Precise arrivals/inflight trajectories remainunknown.',
        'original001_kept':'incomplete0/2;250fee;resources0;unobserveddescendantctimes/terminalcreditsnull. No score reused.',
        'source_sha256':source,'ledger_sha256_unchanged':ledger,'campaign_charge_seconds':37512,'formal_hold_seconds':14640,
        'formal_pairs_added':0,'project_targets_satisfied':False,'real_PPU_Qwen_measured':False,'new_load_or_inventory_or_fixture':False}
    with target.open('x',encoding='utf-8') as out:json.dump(result,out,ensure_ascii=False,indent=2);out.write('\n')
    print(json.dumps({'review_sha256':c.sha(target),'value_gate_passed':passed,'comparisons':comparisons,'checks':checks,'L3':[arms[p]['real_REPEAT_L3'] for p in c.ROLES],
        'waiting':{policy:{group:{k:v for k,v in entry.items() if k!='same_request_Mock_stages'}|{'Mock_queue_wall_ms':(entry['same_request_Mock_stages'] or {}).get('queue_wall_ms'),'Mock_prefill_wall_ms':(entry['same_request_Mock_stages'] or {}).get('prefill_wall_ms')} for group,entry in groups.items()} for policy,groups in waiting.items()}},ensure_ascii=False))


if __name__=='__main__':main()
