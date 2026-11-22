"""Read-only closure review for failed three-Mock diagnostic001; no performance score."""
from pathlib import Path
import gzip,json
from archive_replace import original_process_state,sha

BASE=Path(__file__).resolve().parent;ROOT=BASE/'replica-policy-diagnostic-001';BATCH=ROOT/'batches/weighted_cost'
def read(p):return json.loads(Path(p).read_text('utf-8'))


def main():
    target=ROOT/'independent-failure-closure-v1.json';assert not target.exists()
    originals={str(p):sha(p) for p in ROOT.rglob('*') if p.is_file() and 'qdrant-storage' not in p.parts}
    ledger=(BASE/'load-ledger.jsonl').read_bytes();window=read(BATCH/'window.json');checkpoint=read(ROOT/'checkpoint.json')
    assert checkpoint['state']=='incomplete' and checkpoint['completed_windows']==0 and checkpoint['expected_windows']==2
    assert window['state']=='failed' and window['failure']=="AttributeError(\"'dict' object has no attribute 'memory_info'\")"
    assert (BATCH/'resources.jsonl').stat().st_size==0 and window['owned_children_still_alive']==[]
    code=(ROOT/'controller.py').read_text('utf-8')
    assert "for child in owned.get('children',[]):" in code and "roles[child['pid']]" in code
    known={(window['aiperf_pid'],window['aiperf_create_time']):'native_root'}
    lifecycle=[json.loads(line) for line in (ROOT/'s/nc/lifecycle.jsonl').read_text('utf-8').splitlines()]
    starts=[row for row in lifecycle if row.get('event')=='PROCESS_STARTED']
    assert len(starts)==7 and {row['name'] for row in starts}=={'qdrant','embedding','reranker','mock','mock-2','mock-3','gateway'}
    role=read(ROOT/'s/nc/role-closed.json');assert role['closed'] is True and role['error'] is None and role['surviving_owned_pids']==[]
    assert {(r['name'],r['pid'],r['create_time']) for r in starts}=={(r['name'],r['pid'],r['create_time']) for r in role['processes']}
    for row in starts:
        identity=(row['pid'],row['create_time']);known[identity]=row['name']
        stops=[r for r in lifecycle if r.get('event')=='PROCESS_STOPPED' and (r['pid'],r['create_time'])==identity]
        assert len(stops)==1 and stops[0]['surviving_owned_pids']==stops[0]['unknown_owned_pids']==[]
    assert lifecycle[-1]['event']=='STACK_CLOSED' and all(r['stopped'] is True and r['state']=='exited' for r in lifecycle[-1]['process_states'])
    current=[]
    for (pid,created),kind in known.items():
        observation=original_process_state(pid,created)
        assert observation['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited')
        current.append({'pid':pid,'create_time':created,'kind':kind,'current':observation})
    import psutil
    sampled_pid_only=set()
    for path in (BATCH/'native-snapshots').glob('*/snapshot.json'):sampled_pid_only.update(read(path).get('live_pids',[]))
    missing_ctime=[]
    for pid in sorted(sampled_pid_only-{pid for pid,created in known}):
        try:
            process=psutil.Process(pid);state='currently_present_historical_creation_identity_unknown';now=process.create_time()
        except psutil.NoSuchProcess:state='PID_absent_currently_no_process';now=None
        missing_ctime.append({'pid':pid,'historical_create_time':None,'current_state':state,'current_create_time_if_present':now})
    assert all(r['current_state']=='PID_absent_currently_no_process' for r in missing_ctime)
    backend_receipts=read(BATCH/'native/closed.json')['process_exits']
    assert len(backend_receipts)==4 and {r['name'] for r in backend_receipts}=={'gateway','mock','mock-2','mock-3'}
    assert all(r['surviving_owned_pids']==r['unknown_owned_pids']==[] and all(c['alive'] is False and c['error'] is None for c in r['log_capture']) for r in backend_receipts)
    gate=read(BATCH/'pre-native-registry-gate.json');assert gate['passed'] is True and len(gate['target_instance_ids'])==3
    prime_ids={read(BATCH/f'native/prime/source-{i:02d}.json')['response_request_id'] for i in range(1,5)}
    requests=[]
    with gzip.open(BATCH/'native/gateway.stdout.log.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            if not line.lstrip().startswith('{'):continue
            row=json.loads(line)
            if row.get('msg')=='request' and row.get('path')=='/v1/chat/completions':requests.append(row['request_id'])
    assert len(requests)==4 and set(requests)==prime_ids
    mock_ids=[]
    for name in ('mock','mock-2','mock-3'):
        with gzip.open(BATCH/f'native/{name}.stderr.log.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                index=line.find('{')
                if index<0:continue
                row=json.loads(line[index:])
                if row.get('event')=='mock_request_stages':mock_ids.append(row['request_id'])
    assert len(mock_ids)==4 and set(mock_ids)==prime_ids
    stderr=(BATCH/'aiperf.stderr.log').read_text('utf-8')
    for name,digest in originals.items():assert sha(Path(name))==digest
    assert (BASE/'load-ledger.jsonl').read_bytes()==ledger
    result={'accepted_failure_closure_audit':True,'scope':'failed diagnostic001 original evidence/observed process closure only',
        'checkpoint_preserved':'incomplete0/2','primary_observed_failure':window['failure'],
        'code_cause':'New nested roles loop bound child to a backend-descendant dict, shadowing the outer psutil.Process child before memory_info(). Minimal fix is inner-name rename only.',
        'fully_witnessed_PID_creation_identities_currently_closed':current,
        'additional_snapshot_PID_only_observations':missing_ctime,'resource_file_bytes':0,
        'resource_process_samples':0,'complete_native_descendant_PID_creation_trace':None,
        'closure_limit':'stop_benchmark persisted owned_children_still_alive[] and root PID/ctime, but resource sampling failed before first write. In-memory Native descendant identities were not saved; no full identity/ancestry coverage or worker facts are fabricated. PID-only backend snapshot entries are currently absent.',
        'observed_Gateway_business_requests':4,'observed_three_Mock_stage_requests':4,'all_observed_business_requests_exact_four_primes':True,
        'native_issued_or_terminal_credit_counts':None,'native_request_error_or_cancel_count':None,
        'additional_native_stderr_preserved':stderr,
        'stderr_attribution':'Native multiprocessing DuplicateHandle WinError5 is present, but it has no timing/terminal attribution proving whether independent startup or induced cleanup caused it. Preserve; do not relabel primary collector failure.',
        'preNative_three_target_registry_gate_passed':True,'performance_metrics':None,'formal_pairs_added':0,
        'activated_arm_charge_retained_seconds':250,'campaign_charge_seconds':37012,'formal_hold_seconds':14640,
        'unchanged_original_nonDB_sha256':originals,'review_script_sha256':sha(Path(__file__)),'ledger_unchanged_by_audit':True,
        'new_service_profile_process_stop_or_inventory':False,'next_scope':'Only same-group collector type fix plus necessary fresh peer namespace/budget floor. Preserve diagnostic001; no performance-based rerun or added experiment.'}
    with target.open('x',encoding='utf-8') as out:json.dump(result,out,ensure_ascii=False,indent=2);out.write('\n')
    print(json.dumps({'accepted_failure_closure_audit':True,'sha256':sha(target),'complete_PIDctime_identities_closed':len(current),'additional_PID_only_absent':len(missing_ctime),'resource_rows':0,'native_terminal_counts':None}))


if __name__=='__main__':main()
