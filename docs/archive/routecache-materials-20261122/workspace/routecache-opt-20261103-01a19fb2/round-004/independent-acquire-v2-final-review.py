"""Final controller review: offline fixtures and bindings only; no admission/load."""
import contextlib
import copy
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
ROOT=BASE/'diagnostic-acquire-002'
sys.path.insert(0,str(BASE))
EXPECTED={'acquire_timeout_diagnostic_v2.py': 'd6bc242eb69081f88ba583307eaf2f49f0514f646d9eb09c1ffe9af1202c1b5d', 'acquire_timeout_diagnostic_runner_v2.py': '6f2aa244935e9b12ced3c59e047c1a78f78ba7b01f3c584513685cda253eb198', 'acquire_timeout_diag_verify_v2.py': 'c241aa82a2a451f2e7df3a1e6c175b87d9b713b06d4013c0872ac0a179befc82', 'test_acquire_timeout_diagnostic_v2.py': 'd4c8d886597181a51bed7e5ea34ba9e7b592d23479fb13cb621613a54498d75e'}

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')

def main():
    before={name:sha(BASE/name) for name in EXPECTED}
    assert before==EXPECTED
    assert sha(BASE/'acquire-timeout-diagnostic-v2-plan.json')=='a20359abcd6df899452a27b8138fe31361d30de162e97228f7c330cfaecfc9bc'
    import acquire_timeout_diagnostic_v2 as driver
    import acquire_timeout_diagnostic_runner_v2 as runner
    import acquire_timeout_diag_verify_v2 as verifier
    import test_acquire_timeout_diagnostic_v2 as owner
    from helpers import utc
    native=read(HERE/'candidate-v16.json')
    source=Path(native['source_root'])
    source_before={name:sha(source/name) for name in native['source_files']}
    assert source_before==native['source_files'] and len(source_before)==30
    identity=driver.verify_identity(ROOT)
    contracts=driver.scalar_schema_bindings(identity)
    inherited,_=driver.collection_sources()
    output=io.StringIO()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(owner.AcquireDiagnostic)
    with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output):
        tested=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
    log=HERE/'independent-acquire-v2-final-fixtures.log'
    with log.open('x',encoding='utf-8') as stream:stream.write(output.getvalue())
    checks=[]

    def check(name,passed,details=None):
        checks.append({'name':name,'passed':bool(passed),'details':details})

    # Complete native/raw/trace/access tiny chains, not a shape-only fixture.
    for label,limit,memo,want in [('cold',4,False,True),('hot',1024,True,True),
          ('unknown_cold',4,None,True),('unknown_hot',1024,None,True),
          ('wrong_vector_capacity',32,False,False),('wrong_cold_branch',1024,False,False),
          ('wrong_hot_branch',4,True,False)]:
        with tempfile.TemporaryDirectory(prefix='acquire-review-final-') as temporary:
            root=Path(temporary);owner.dual_pair(root)
            for role in driver.ROLES:
                path=root/'batches'/('acquire-'+role)/'native/gateway.stdout.log.gz'
                with gzip.open(path,'rt',encoding='utf-8') as stream:rows=[json.loads(line) for line in stream]
                for row in rows:row['semantic_observation']['workflow'].update(selected_limit=limit,memo_hit=memo)
                owner.write_fixture_jsonl(path,rows)
            result=verifier.verify_pair(root,expected=2)
            extra=True
            if memo is None and want:
                field=result['arms']['control-2ms']['coverage']['fields']['semantic.workflow.memo_hit']
                extra=field['observed']==0 and field['eligible_unknown']==2
            check('full_pair_workflow_'+label,result['passed']==want and extra,{'issues':result['issues'],'expected_pass':want})

    # The public contract treats gate/pool and HTTP RPC facts independently.
    dep={'mode':'','status':'','gate':'',**{key:None for key in (*verifier.DURATION_FIELDS,*verifier.RPC_FIELDS)}}
    base={'v':1,'admission':{'site':'','subgate':'','wait_ns':None,'remaining_ns':None},
          **{name:copy.deepcopy(dep) for name in verifier.DEPENDENCIES},
          'workflow':None,'workflow_pool':None,'rerank_pool':{'used':0,'limit':4,'continuations':-1}}
    for mode in ('','memo','speculative','refresh_retry','direct','new','join'):
        snapshot=copy.deepcopy(base)
        snapshot['rerank'].update(mode=mode,status='canceled' if mode else '',caller_ns=1 if mode else None)
        if mode=='memo':snapshot['rerank'].update(rpc_started=False,rpc_done=False)
        clean,issues=verifier.validate_semantic(snapshot)
        allowed=mode in ('direct','new','join')
        check('pool_rpc_independent_'+(mode or 'blank'),bool(issues)!=allowed,
              {'expected_valid':allowed,'issues':issues,'rpc_preserved_null':clean['rerank']['rpc_started'] is None if mode!='memo' else None})

    with tempfile.TemporaryDirectory(prefix='acquire-review-uuid-') as temporary:
        root=Path(temporary);owner.dual_pair(root)
        path=root/'batches/acquire-treatment-8ms/artifacts/profile_export.jsonl.gz'
        with gzip.open(path,'rt',encoding='utf-8') as stream:rows=[json.loads(line) for line in stream]
        first,second=rows[0]['metadata'],rows[1]['metadata']
        first['x_request_id'],second['x_request_id']=second['x_request_id'],first['x_request_id']
        owner.write_fixture_jsonl(path,rows)
        result=verifier.verify_pair(root,expected=2)
        check('same_count_uuid_trace_identity_swap_rejected',not result['passed'] and 'raw_uuid_trace_identity_join_failed' in result['issues'],result['issues'])

    with tempfile.TemporaryDirectory(prefix='acquire-review-before403-') as temporary:
        root=Path(temporary);stack=Mock()
        stack.snapshot.side_effect=[RuntimeError('fixture before administrative403'),None]
        with patch.object(runner.subprocess,'Popen') as popen,contextlib.redirect_stdout(io.StringIO()):
            try:runner.run_arm(stack,root,'control-2ms',root/'requests.jsonl',{},pilot=True)
            except RuntimeError:pass
            check('before403_blocks_native_Popen',not popen.called and stack.stop_arm.call_count==1)

    check('pure_load500_and_wall4000_separate',driver.CHARGE==500 and driver.WALL_FORECAST_SECONDS==4000 and sum(driver.ROLE_WALL_SECONDS.values())==2000)
    check('layered_auth_evidence_exact',driver.verify_collector_auth_evidence()=='3eed8d5733ced5de64c00655f02b3b98cd930d13e12a46c21bed8c89c3fb1aa9')
    check('failed001_audit_unchanged',sha(BASE/'diagnostic-acquire-001/failure-audit.json')=='98b10572a0bb5941b5bd2756cb230e3281001b197d8443b6fca9d16ba11178e8')
    with tempfile.TemporaryDirectory(prefix='review-close-unknown-') as temporary:
        root=Path(temporary);stack=owner.mock_role_stack(root,'native-stack-control2')
        stack.close.side_effect=RuntimeError('fixture UNKNOWN old process')
        rejected=False
        try:driver.close_role_stack(stack,'control-2ms')
        except RuntimeError:rejected=True
        check('unknown_process_blocks_role_closed_receipt',rejected and not (stack.base/'role-closed.json').exists())
    with tempfile.TemporaryDirectory(prefix='review-malformed-close-') as temporary:
        root=Path(temporary);owner.dual_pair(root)
        path=root/driver.ROLE_STACK_NAMES['treatment-8ms']/'role-closed.json'
        closure=read(path);closure['processes'][0]['stopped']=False;owner.put(path,closure)
        result=verifier.verify_pair(root,expected=2)
        check('full_pair_unstopped_dependency_rejected',not result['passed'] and 'fresh_role_dependency_closure_not_complete' in result['issues'],result['issues'])
    with tempfile.TemporaryDirectory(prefix='review-role-storage-') as temporary:
        root=Path(temporary);batch=root/'batch';batch.mkdir();dep=root/'native-stack-control2';dep.mkdir()
        owner.put(batch/'window.json',{'state':'complete'})
        (batch/'raw.bin').write_bytes(b'b'*128);(dep/'qdrant.bin').write_bytes(b'd'*256)
        with patch.object(driver,'frozen_roots',return_value=[root]),patch.object(driver.psutil,'virtual_memory',return_value=Mock(available=16*1024**3)),patch.object(driver.psutil,'disk_usage',return_value=Mock(free=100*1024**3)):
            counted=driver.final_role_resources(batch,dep)
        check('actual_two_tree_FileId_inventory_included',counted['passed'] and counted['role_roots']==[str(batch),str(dep)] and counted['window_with_dependencies']['logical_bytes']>=384)

    source_after={name:sha(source/name) for name in native['source_files']}
    after={name:sha(BASE/name) for name in EXPECTED}
    check('source30_unchanged',source_before==source_after==native['source_files'])
    check('four_scripts_exact_frozen_before_after',before==after==EXPECTED)
    check('shared_ledger_still30612',driver.bench.charged()==30612)
    check('full_perarm_prediction384MiB',sum(driver.PREDICTION_MIB.values())==384 and driver.PREDICTION==384*1024**2)
    check('candidate_source_review_bench_gate',identity['candidate']['candidate_receipt_sha256']=='0bfdd2dc27e4d8cee6d16f939c0adcd2e26fa06afcf6f0a695ae45eff7646dcb')
    check('no_dispatch_or_protocol_created',not any((ROOT/name).exists() for name in ('dispatch-lock.json','protocol.json','checkpoint.json')))
    accepted=tested.wasSuccessful() and tested.testsRun==29 and all(item['passed'] for item in checks)
    summary={'schema':'independent_acquire_timeout_controller_review_v2_candidate16','at_utc':utc(),'accepted':accepted,
       'scope':'nonscore_control2ms_treatment8ms8192_each_controller_only',
       'script_sha256':EXPECTED,'plan_sha256':sha(BASE/'acquire-timeout-diagnostic-v2-plan.json'),
       'candidate_receipt_sha256':'0bfdd2dc27e4d8cee6d16f939c0adcd2e26fa06afcf6f0a695ae45eff7646dcb',
       'build_receipt_sha256':sha(HERE/'build-receipt-v16.json'),'binary_sha256':native['binary']['sha256'],
       'source_sha256_before':source_before,'source_sha256_after':source_after,
       'source_review':{'path':str(HERE/'independent-review-v16.json'),'sha256':sha(HERE/'independent-review-v16.json')},
       'owner_fixtures_independently_run':{'tests':tested.testsRun,'failures':len(tested.failures),'errors':len(tested.errors),
          'log':str(log),'sha256':sha(log)},'independent_hard_cases':checks,
       'contracts':contracts,'inheritance':{'native_source_and_cli_freeze_checked':True,
           'frozen_full_input_sha256':inherited['workload_sha256'],'frozen_labels_sha256':inherited['labels_sha256'],
           'bench_closed_window_gate':'6d5b550fe7a2cf1050f899797a36c38c1515112bfd9b4498adf6e8402717d8d7'},
       'reviewed_controls':['Same global dispatch guard and consumed-root marker; shared ledger500 precharge before activation, no refund, formal hold14640 unchanged',
          'Every role uses a separate NativeStack with fresh embedding/reranker/Qdrant+Gateway+Mock and data directories; full close barrier before next. Same model flags/CPU4/GPU0/four primes and byte prefix',
          'Native C1024/workers16/trace/raw metrics unchanged; same single Mock metrics HTTP poll; no custom pressure hooks',
          'Before timing/admin403 blocks native launch; after capture failure blocks seal and second window via unchanged native_complete',
          'Strict L3 perwindow provenance/integrity after owned closure, resource/freeze checks before and after seal; scalar verify only after pair closed',
          'Hash-bound actual private YAML checked before exact redacted view; only timeout plus declared fresh identities normalize, URL scheme/path/query/fragment retained',
          'GET Stats and timing use actual owned business Bearer checked in private api_keys; admin-only is not a fallback. HTTPError raw encoded body/bounded prefix persists with status/hash/cap fields',
          'Canonical freshbuilt v15 only, full dynamic30-source and exact build receipt pin; GOTMP empty gate; no copied diagnostic binary',
          'Future collection only768MiB pair forecast includes both batch and role dependency trees within384MiB perarm audit112+finish64, canonical build already in stock; original872MiB forecast remains historical'],
       'prior_rejections_retained':{name:{'path':str(HERE/name),'sha256':sha(HERE/name)} for name in (
          'independent-acquire-static-tests.json','independent-acquire-workflow-limit-review.json','independent-acquire-pool-null-review.json')},
       'expectation_amendment':{'old_unobserved_join_pool_reject_expectation':'Retained as original reviewer negative; withdrawn as an unsupported cross-fact inference after owner/root public-contract clarification. No old file or real capture was changed.',
          'current':'Nonpool blank/memo/speculative/refresh_retry modes require pool null; direct/new/join preserve independently nullable pool and RPC facts. Null never implies false/zero/no work.',
          'evidence_scope':'Allowed independent-null combinations are schema fixtures and public-contract acceptance, not a claim that every combination was emitted by this producer.'},
       'admission_or_execution_authorized_by_review':False,'score_eligible':False,'formal_acceptance':False,
       'limitations':['Fresh global resource admission remains required immediately before dispatch',
          'Only synthetic loopback HTTP fixture servers; no candidate Gateway/Mock/dependency startup or native load. No load seconds spent',
          'Pool snapshots sampled at distinct moments; slot counters observer_workers_only/non-atomic fields; unfinished/cross-window lifetimes retained, no occupancy integral or unique RPC estimate',
          'No diagnosis outcome, performance improvement, screen replacement or target achievement is certified']}
    summary['layered_auth_scope']={'router_receipt':{'path':str(BASE/'m11-v16-auth-contract-review.json'),'sha256':sha(BASE/'m11-v16-auth-contract-review.json')},'python_HTTP_evidence_sha256':driver.verify_collector_auth_evidence(),'candidate_executable_probe_executed':False,'independent_owner29_fixture_rerun_includes_real_loopback_HTTP':True}
    summary['fresh_role_review']={'stack_names':driver.ROLE_STACK_NAMES,'scope':'Fresh process/data isolation, not observed KV/cache benefit or OS page-cache coldness','close_barrier':'All five process stopped/closed/live-empty before next role; same-name dependency PID+create_time reuse rejected by full reader','resource_scope':'Both disjoint batch and corresponding dependency dir enter sampler and final per-window inventory; global roots unchanged'}
    summary['load_wall_separation']={'inherited_charged':30612,'pure_load_precharge':500,'after_next_pair':31112,'formal_hold':14640,'aux_wall_forecast':4000,'actual_wall_scope':'Full phase/role elapsed includes native wall; do not add it a second time when calculating project elapsed'}
    summary['old001_history']={'failure_audit_sha256':sha(BASE/'diagnostic-acquire-001/failure-audit.json'),'state':'incomplete setup401, zero completed native windows','old500_refunded':False,'old_controller_acceptance_inherited':False}
    detailed=HERE/'independent-acquire-v2-final-checks.json';save(detailed,summary)
    if accepted:
        save(ROOT/'controller-review.json',summary)
        driver.verify_controller_review(ROOT)
    print(json.dumps({'accepted':accepted,'owner_fixtures':tested.testsRun,'checks':len(checks),
       'failed_checks':[item for item in checks if not item['passed']],
       'review_path':str(ROOT/'controller-review.json') if accepted else str(detailed),
       'sha256':sha(ROOT/'controller-review.json') if accepted else sha(detailed)},ensure_ascii=False))

if __name__=='__main__':main()
