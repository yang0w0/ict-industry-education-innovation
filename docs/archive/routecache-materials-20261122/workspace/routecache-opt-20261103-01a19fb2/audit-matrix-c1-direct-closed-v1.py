"""Read-only independent closed C1 direct audit; preserves original failed gate."""
from collections import Counter
import datetime
import hashlib
import json
from pathlib import Path
import types

from archive_replace import original_process_state
import matrix_timed_verify_v1 as v
import native_end_functional_pilot as parent
from record_end_observation_gate_v2 import verify as marker_verify

BASE=Path(__file__).resolve().parent
ROOT=BASE/'matrix-001'
BATCH=ROOT/'batches/c001-direct'
DATA=ROOT/'data/c001'
OUT=BASE/'matrix-c1-direct-closed-independent-audit-v1.json'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def main():
    original_paths=[ROOT/'checkpoint.json',ROOT/'protocol-c001.json',BASE/'matrix-C1-plan.json',
        BASE/'load-ledger.jsonl',BATCH/'window.json',BATCH/'matrix-integrity-verification.json']
    original={str(p):sha(p) for p in original_paths}
    checkpoint=read(ROOT/'checkpoint.json');window=read(BATCH/'window.json')
    assert checkpoint['state']=='incomplete' and checkpoint['completed_windows']==0
    assert window['state']=='complete' and window['exit_code']==0 and not window['owned_children_still_alive']
    assert read(BATCH/'matrix-integrity-verification.json')['passed'] is False
    assert not (ROOT/'batches/c001-gateway').exists()
    log_path=BATCH/'artifacts/logs/aiperf.log'
    log=log_path.read_text(encoding='utf-8')
    counter=v.notices(log,600)
    assert counter['issued']==counter['completed_including_errors']==108
    assert counter['cancelled']==counter['errors']==0
    assert counter['issued_snapshot_completed']==107 and counter['issued_snapshot_in_flight']==1
    assert 'timeout_triggered=True' in log
    console='\n'.join((BATCH/name).read_text(encoding='utf-8') for name in ('aiperf.stdout.log','aiperf.stderr.log'))
    console_rejected=False
    try:v.notices(console,600)
    except ValueError:console_rejected=True
    assert console_rejected
    requests=list(v.rows(DATA/'requests.jsonl'));labels=list(v.rows(DATA/'labels.jsonl'))
    raw=list(v.rows(BATCH/'artifacts/profile_export_raw.jsonl'));trace=list(v.rows(BATCH/'artifacts/profile_export.jsonl'))
    assert len(raw)==len(trace)==108
    expected={};details={};ordinals=set();cohorts=Counter();raw_status=Counter()
    for row in raw:
        meta=row['metadata'];i=meta['session_num'];u=meta['x_request_id'];start=row['start_perf_ns']
        assert type(i) is int and 0<=i<108 and i not in ordinals
        assert meta['conversation_id']==requests[i]['session_id']==labels[i]['session_id']
        assert u not in expected and type(start) is int and start>0 and row['status']==200
        assert meta['benchmark_phase']=='profiling' and not meta.get('was_cancelled')
        ordinals.add(i);expected[u]=start;details[u]={'id':meta['conversation_id'],'ordinal':i,'processor':meta['record_processor_id']}
        cohorts[labels[i]['cohort']]+=1;raw_status[str(row['status'])]+=1
    assert ordinals==set(range(108)) and cohorts=={'NEW':54,'REPEAT':54}
    seen=set()
    for row in trace:
        meta=row['metadata'];u=meta['x_request_id'];ref=details[u]
        assert u not in seen and meta['session_num']==ref['ordinal'] and meta['conversation_id']==ref['id']
        assert row['trace_data']['response_status_code']==200 and not row.get('error')
        seen.add(u)
    assert seen==set(expected)
    owned=types.ModuleType('_independent_closed_C1_strict');owned.__file__=str(Path(v.strict.__file__))
    owned.__dict__.update(_CAP=600,_ACTIVE_IDS={requests[i]['session_id'] for i in range(108)})
    exec(compile(v.strict_source(),str(Path(__file__))+'::strict','exec'),owned.__dict__)
    full=owned.verify(BATCH,'baseline',108,labels=DATA/'labels.jsonl',inputs=DATA/'requests.jsonl',protocol=ROOT/'protocol-c001.json')
    assert full['passed'] is True
    closure=parent.native_parent_closure(BATCH)
    marker=marker_verify(BATCH/'artifacts/native-record-end-v1',expected,expected_count=108)
    assert marker['passed'] is True
    parent.bind_parent_closure_to_gate(closure,marker)
    from matrix_timed_controller_v1 import processor_links
    ownership=processor_links(BATCH,{'strict_result':full,'expected_UUID_start':expected},marker)
    assert ownership['passed'] is True and ownership['covered_requests']==108
    role=read(ROOT/'nc/role-closed.json');assert role['closed'] and not role['surviving_owned_pids'] and role['error'] is None
    assert {p['name'] for p in role['processes']}=={'mock','qdrant','embedding','reranker'}
    backend=[]
    for p in role['processes']:
        observed=original_process_state(p['pid'],p['create_time'])
        assert observed['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited')
        backend.append({**p,'current_original_state':observed})
    assert all(sha(p)==h for p,h in original.items())
    result={'schema':'C1_direct_closed_independent_component_audit_v1','component_audit_passed':True,
        'original_matrix_checkpoint_state':'incomplete','original_completed_windows':0,'original_failed_integrity_preserved':True,
        'pair_completed':False,'gateway_started':False,'charged_total_seconds':33012,'formal_pairs_completed':0,
        'failure_cause_proven':'The native NOTICE events exist in artifacts/logs/aiperf.log; the failed auxiliary reader consumed only stdout/stderr where these events are absent. Existing pure parser accepts the actual native file.',
        'native_NOTICE_source':{'path':str(log_path),'sha256':sha(log_path),'events':[{'line':i+1,'text':line} for i,line in enumerate(log.splitlines()) if ' - PhaseRunner - NOTICE - ' in line],
            'console_without_events_rejected':console_rejected,'counter':counter,'logger_wall_start_to_sending_seconds':59.982,
            'scope':'Logger timestamps are asynchronous wall-clock prefixes; do not use59.982 or complete elapsed60.57 as direct perf-domain issuance duration. duration60/timeout_triggered/complete0error/source-bound stop evidence retained; direct sent_end_perf_ns remains unexported.'},
        'full_population':{'issued':108,'raw':108,'trace':108,'observer':108,'actual_cohorts':dict(cohorts),'HTTP_status_counts':dict(raw_status),'unused_master':492,
            'UUID_ordinal_ID_set_exact':True,'error_cancel_counts_from_native':{'errors':0,'cancelled':0},
            'native_error_request_count_export':read(BATCH/'artifacts/profile_export_aiperf.json').get('error_request_count')},
        'offline_full_SSE_usage_headers_provenance_checks':full,'native_parent_closure':closure,'observer_read_marker':marker,'processor_ownership':ownership,
        'backend_originals_closed':backend,'original_artifact_sha256_before_after':original,
        'no_original_file_write_pressure_service_preflight_or_charge':True,'full_HTTP_return_Gamma':None,
        'audit_script_sha256':sha(Path(__file__)),'at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    with OUT.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({'component_audit_passed':True,'audit_sha256':sha(OUT),'issued':108,'original_matrix_incomplete':True,
                      'native_identities_closed':len(closure['actual_native_identities']),'backend_originals_closed':len(backend)}))


if __name__=='__main__':main()
