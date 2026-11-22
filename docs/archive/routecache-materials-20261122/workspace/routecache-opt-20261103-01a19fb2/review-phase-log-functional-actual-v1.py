"""Read-only independent review of the one already-closed native8 probe002."""
from pathlib import Path
import json
import psutil
import phase_log_functional_probe_v2 as p
import independent_verify as strict
from matrix_timed_verify_v2 import rows
from native_phase_log_gate_v1 import verify as phase_verify
from record_end_observation_gate_v2 import verify as marker_verify


def main():
    root=p.ROOT;batch=root/'batches'/p.CASE
    result_path=root/'independent-functional-review-v1.json'
    if result_path.exists():raise FileExistsError('Preserve previous independent result')
    protected=[path for path in root.rglob('*') if path.is_file() and 'qdrant-storage' not in path.parts]
    original={str(path):p.sha(path) for path in protected}
    ledger=p.sha(p.BASE/'load-ledger.jsonl')
    protocol,g=p.verify_frozen(root)
    checkpoint=p.read(root/'checkpoint.json');window=p.read(batch/'window.json')
    assert checkpoint['state']=='complete' and checkpoint['completed_windows']==checkpoint['expected_windows']==1
    assert checkpoint['score_eligible'] is False and checkpoint['formal_pairs_completed']==0
    assert window['state']=='complete' and window['exit_code']==0 and not window['owned_children_still_alive']
    assert p.sha(p.COMMON)=='67b66c6b58fd79d8160835a28dfa8b0df4eb07895506c798b83a21a68b677d47'
    assert p.sha(root/'protocol.json')=='f5e68f632edc0368d26a29c5e1ddde6ddd563ed2e02c9fcc1d88d70a7d8bfad2'
    runtime=p.verify_runtime_graph(protocol,g)
    stack_base=root/'c002/nt'
    audit=p.verify_stack_assets(protocol,g,type('ClosedStack',(),{'base':stack_base})())
    binding=p.read(root/'preactivation-runtime-binding.json')
    assert binding['runtime']['selected_sha256']==p.EXPECTED_RUNTIME_SHA
    assert binding['Stack_assets']['asset_verification_sha256']==audit['asset_verification_sha256']
    lifecycle=list(rows(stack_base/'lifecycle.jsonl'))
    launched=[row for row in lifecycle if row.get('event')=='PROCESS_PREPARED' and row.get('name')=='gateway']
    assert len(launched)==1 and Path(launched[0]['argv'][0]).resolve()==p.EXPECTED_RUNTIME_PATH.resolve()
    phase=phase_verify(batch,cap=8,duration=None)
    assert phase['passed'] is True and phase['failures']==[]
    counters=phase['native_counters']
    assert (counters['issued'],counters['completed_including_errors'],counters['cancelled'],counters['errors'])==(8,8,0,0)
    assert counters['duration_seconds'] is None
    saved_phase=p.read(batch/'native-phase-log-verification.json')
    assert phase['messages']==saved_phase['messages'] and counters==saved_phase['native_counters']
    full=strict.verify(batch,'l3',8,labels=root/'labels.jsonl',inputs=root/'requests.jsonl',protocol=root/'protocol.json')
    assert full['passed'] is True,full.get('issues')
    raw=list(rows(batch/'artifacts/profile_export_raw.jsonl'))
    assert len(raw)==8
    expected={r['metadata']['x_request_id']:r['start_perf_ns'] for r in raw}
    assert len(expected)==8 and all(type(n) is int and n>0 for n in expected.values())
    labels={r['session_id']:r for r in rows(root/'labels.jsonl')}
    sessions=[r['metadata']['conversation_id'] for r in raw]
    assert len(set(sessions))==8 and set(sessions)==set(labels)
    cohorts={kind:sum(labels[session]['cohort']==kind for session in sessions) for kind in ('NEW','REPEAT')}
    assert cohorts=={'NEW':4,'REPEAT':4}
    marker=marker_verify(batch/'artifacts/native-record-end-v1',expected,expected_count=8)
    assert marker['passed'] is True and marker['rows']==marker['unique_UUIDs']==8
    p.parent_gate.bind_parent_closure_to_gate(phase['parent_closure'],marker)
    ownership=p.controller().processor_links(batch,{'strict_result':full,'expected_UUID_start':expected,'issued_count':8},marker)
    assert ownership['passed'] is True and ownership['covered_requests']==8
    for writer in ownership['writers']:
        assert writer['raw_processor_ownership_observed'] is True and writer['records']==2
    assert len(ownership['writers'])==4
    closed=p.read(stack_base/'role-closed.json');assert closed['closed'] is True and closed['error'] is None and closed['surviving_owned_pids']==[]
    assert len(closed['processes'])==5
    closed_now=[]
    for process in closed['processes']:
        assert process['stopped'] is True
        try:
            assert psutil.Process(process['pid']).create_time()!=process['create_time'],'Original backend still alive'
            state='PID_reused_original_exited'
        except psutil.NoSuchProcess:state='PID_absent_original_exited'
        closed_now.append({**process,'independent_current_state':state})
    config=g.acquire.verify_actual_config(batch,'control-2ms')
    resources={name:p.read(batch/name) for name in ('final-resource-check.json','final-role-resource-check.json')}
    assert all(report['passed'] is True and report['failures']==[] for report in resources.values())
    for name,digest in original.items():assert p.sha(Path(name))==digest,('Original modified',name)
    assert p.sha(p.BASE/'load-ledger.jsonl')==ledger
    review={
        'accepted':True,'scope':'actual_closed_native8_C2_phase_tap_and_readmarker_functional_qualification_only',
        'at_utc':p.utc(),'protocol_sha256':p.sha(root/'protocol.json'),'common_source_plan_sha256':p.sha(p.COMMON),
        'checkpoint_sha256':p.sha(root/'checkpoint.json'),'source_sha256':p.sha(Path(p.__file__)),
        'review_script_sha256':p.sha(Path(__file__)),'phase_gate_source_sha256':p.sha(p.BASE/'native_phase_log_gate_v1.py'),
        'full_strict_source_sha256':p.sha(p.BASE/'independent_verify.py'),
        'native_phase_verification_sha256':p.sha(batch/'native-phase-log-verification.json'),
        'full_strict_verification_sha256':p.sha(batch/'independent-verification.json'),
        'marker_verification_sha256':p.sha(batch/'record-end-observation-verification.json'),
        'processor_ownership_verification_sha256':p.sha(batch/'native-processor-ownership-verification.json'),
        'unchanged_original_non_DB_sha256':original,'ledger_sha256_before_after':ledger,
        'runtime':runtime,'actual_constructor_assets':audit,'actual_gateway_launch':launched[0],
        'native_counters':counters,'original_native_messages':phase['messages'],
        'native_capture_artifact_sha256':phase['source_artifact_sha256'],
        'native_emitter':phase['emitter'],'native_closed_identities':phase['parent_closure']['actual_native_identities'],
        'actual_backend_closure':closed_now,'whole_requests':8,'cohorts':cohorts,'full_SSE_HTTP_trace_header_access_usage_provenance_passed':True,
        'strict_independent_recomputed':full,'processor_ownership':ownership,
        'Gamma_read_marker_total_ns':marker['Gamma_read_marker_total_ns'],
        'observed_read_marker_concurrency':marker['observed_read_marker_concurrency'],
        'full_HTTP_call_return_Gamma':None,'timing_scope':marker['timing_scope'],
        'final_resource_checks_sha256':{name:p.sha(batch/name) for name in resources},
        'original_files_unchanged':True,'new_load_or_budget_change':False,
        'performance_or_stability_qualified':False,'formal_acceptance':False,
        'retained_failure':'Probe001 remains incomplete with original250s charge. This actual functional pass does not recover C8 or change any earlier invalid window.',
        'limitations':'One count8 functional window qualifies passive capture and gates; it provides no60s stability/performance result. End marker is before HTTP context return. Tap fsync overhead remains disclosed in frozen package plan.',
    }
    p.write_new(result_path,review)
    print(json.dumps({'accepted':True,'review_sha256':p.sha(result_path),'requests':8,'native_credit_cancelled':counters['cancelled'],'native_identities':len(phase['parent_closure']['actual_native_identities']),'backend_identities':len(closed_now),'Gamma_read_marker_total_ns':marker['Gamma_read_marker_total_ns']}))


if __name__=='__main__':main()
