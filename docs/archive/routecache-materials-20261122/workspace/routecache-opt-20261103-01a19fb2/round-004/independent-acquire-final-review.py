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
ROOT=BASE/'diagnostic-acquire-001'
sys.path.insert(0,str(BASE))
EXPECTED={
 'acquire_timeout_diagnostic.py':'bb1f26b89edf332f3580b7bf388d318289c68ab4a6fa8da14fd5e2f0c4842b14',
 'acquire_timeout_diagnostic_runner.py':'996ca30b8a20202a81632bc962a85e5100c2912e03c143f3f30a4c97494e186d',
 'acquire_timeout_diag_verify.py':'96bc719252839acf2c4d2e6d7e0e83f34a6c35320a7252f651e83d1eae8da39f',
 'test_acquire_timeout_diagnostic.py':'46017604797c6872aad0ccf63e8e0dc8273856f6a4d0b5ff72997e4bac6a1077'}

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')

def main():
    before={name:sha(BASE/name) for name in EXPECTED}
    assert before==EXPECTED
    assert sha(BASE/'acquire-timeout-diagnostic-plan.json')=='62a3d52f1ca09f6b76dcb47a5b8e212fae35187ccbeb609eb2101800ba08fb7e'
    import acquire_timeout_diagnostic as driver
    import acquire_timeout_diagnostic_runner as runner
    import acquire_timeout_diag_verify as verifier
    import test_acquire_timeout_diagnostic as owner
    from helpers import utc
    native=read(HERE/'candidate-v15.json')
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
    log=HERE/'independent-acquire-final-fixtures.log'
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

    source_after={name:sha(source/name) for name in native['source_files']}
    after={name:sha(BASE/name) for name in EXPECTED}
    check('source30_unchanged',source_before==source_after==native['source_files'])
    check('four_scripts_exact_frozen_before_after',before==after==EXPECTED)
    check('shared_ledger_still30112',driver.bench.charged()==30112)
    check('full_perarm_prediction384MiB',sum(driver.PREDICTION_MIB.values())==384 and driver.PREDICTION==384*1024**2)
    check('candidate_source_review_bench_gate',identity['candidate']['candidate_receipt_sha256']=='063a8324d2b8290c92f9ae1e4d6e8e4339b05707928169e7853ce298935bc76e')
    check('no_dispatch_or_protocol_created',not any((ROOT/name).exists() for name in ('dispatch-lock.json','protocol.json','checkpoint.json')))
    accepted=tested.wasSuccessful() and tested.testsRun==23 and all(item['passed'] for item in checks)
    summary={'schema':'independent_acquire_timeout_controller_review_v15','at_utc':utc(),'accepted':accepted,
       'scope':'nonscore_control2ms_treatment8ms8192_each_controller_only',
       'script_sha256':EXPECTED,'plan_sha256':sha(BASE/'acquire-timeout-diagnostic-plan.json'),
       'candidate_receipt_sha256':'063a8324d2b8290c92f9ae1e4d6e8e4339b05707928169e7853ce298935bc76e',
       'build_receipt_sha256':sha(HERE/'build-receipt-v15.json'),'binary_sha256':native['binary']['sha256'],
       'source_sha256_before':source_before,'source_sha256_after':source_after,
       'source_review':{'path':str(HERE/'independent-review-v15.json'),'sha256':sha(HERE/'independent-review-v15.json')},
       'owner_fixtures_independently_run':{'tests':tested.testsRun,'failures':len(tested.failures),'errors':len(tested.errors),
          'log':str(log),'sha256':sha(log)},'independent_hard_cases':checks,
       'contracts':contracts,'inheritance':{'native_source_and_cli_freeze_checked':True,
           'frozen_full_input_sha256':inherited['workload_sha256'],'frozen_labels_sha256':inherited['labels_sha256'],
           'bench_closed_window_gate':'6d5b550fe7a2cf1050f899797a36c38c1515112bfd9b4498adf6e8402717d8d7'},
       'reviewed_controls':['Same global dispatch guard and consumed-root marker; shared ledger500 precharge before activation, no refund, formal hold14640 unchanged',
          'Two real fresh L3 Gateway+Mock processes/collections, same four primes and exact8192/4096+4096 byte prefix, serial2ms then8ms',
          'Native C1024/workers16/trace/raw metrics unchanged; same single Mock metrics HTTP poll; no custom pressure hooks',
          'Before timing/admin403 blocks native launch; after capture failure blocks seal and second window via unchanged native_complete',
          'Strict L3 perwindow provenance/integrity after owned closure, resource/freeze checks before and after seal; scalar verify only after pair closed',
          'Hash-bound actual private YAML checked before exact redacted view; only timeout plus declared fresh identities normalize, URL scheme/path/query/fragment retained',
          'Admin Stats uses actual owned admin Bearer only, encoded/decoded8MiB caps; no business fallback',
          'Canonical freshbuilt v15 only, full dynamic30-source and exact build receipt pin; GOTMP empty gate; no copied diagnostic binary',
          'Future collection only768MiB pair forecast includes384MiB perarm audit112+finish64, canonical build already in stock; original872MiB forecast remains historical'],
       'prior_rejections_retained':{name:{'path':str(HERE/name),'sha256':sha(HERE/name)} for name in (
          'independent-acquire-static-tests.json','independent-acquire-workflow-limit-review.json','independent-acquire-pool-null-review.json')},
       'expectation_amendment':{'old_unobserved_join_pool_reject_expectation':'Retained as original reviewer negative; withdrawn as an unsupported cross-fact inference after owner/root public-contract clarification. No old file or real capture was changed.',
          'current':'Nonpool blank/memo/speculative/refresh_retry modes require pool null; direct/new/join preserve independently nullable pool and RPC facts. Null never implies false/zero/no work.',
          'evidence_scope':'Allowed independent-null combinations are schema fixtures and public-contract acceptance, not a claim that every combination was emitted by this producer.'},
       'admission_or_execution_authorized_by_review':False,'score_eligible':False,'formal_acceptance':False,
       'limitations':['Fresh global resource admission remains required immediately before dispatch',
          'This review starts no HTTP/service/native load and spends no load seconds',
          'Pool snapshots sampled at distinct moments; slot counters observer_workers_only/non-atomic fields; unfinished/cross-window lifetimes retained, no occupancy integral or unique RPC estimate',
          'No diagnosis outcome, performance improvement, screen replacement or target achievement is certified']}
    detailed=HERE/'independent-acquire-final-checks.json';save(detailed,summary)
    if accepted:
        save(ROOT/'controller-review.json',summary)
        driver.verify_controller_review(ROOT)
    print(json.dumps({'accepted':accepted,'owner_fixtures':tested.testsRun,'checks':len(checks),
       'failed_checks':[item for item in checks if not item['passed']],
       'review_path':str(ROOT/'controller-review.json') if accepted else str(detailed),
       'sha256':sha(ROOT/'controller-review.json') if accepted else sha(detailed)},ensure_ascii=False))

if __name__=='__main__':main()
