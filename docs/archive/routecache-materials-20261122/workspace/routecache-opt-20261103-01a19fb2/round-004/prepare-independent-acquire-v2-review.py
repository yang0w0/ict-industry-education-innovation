"""Derive a new review harness; preserve the previous001 harness and receipts."""
from pathlib import Path
import re

here=Path(__file__).resolve().parent
text=(here/'independent-acquire-final-review.py').read_text(encoding='utf-8')
expected={
 'acquire_timeout_diagnostic_v2.py':'d6bc242eb69081f88ba583307eaf2f49f0514f646d9eb09c1ffe9af1202c1b5d',
 'acquire_timeout_diagnostic_runner_v2.py':'6f2aa244935e9b12ced3c59e047c1a78f78ba7b01f3c584513685cda253eb198',
 'acquire_timeout_diag_verify_v2.py':'c241aa82a2a451f2e7df3a1e6c175b87d9b713b06d4013c0872ac0a179befc82',
 'test_acquire_timeout_diagnostic_v2.py':'d4c8d886597181a51bed7e5ea34ba9e7b592d23479fb13cb621613a54498d75e'}
text=re.sub(r'EXPECTED=\{.*?\}\n','EXPECTED='+repr(expected)+'\n',text,count=1,flags=re.S)
replacements={
 "ROOT=BASE/'diagnostic-acquire-001'":"ROOT=BASE/'diagnostic-acquire-002'",
 'import acquire_timeout_diagnostic as driver':'import acquire_timeout_diagnostic_v2 as driver',
 'import acquire_timeout_diagnostic_runner as runner':'import acquire_timeout_diagnostic_runner_v2 as runner',
 'import acquire_timeout_diag_verify as verifier':'import acquire_timeout_diag_verify_v2 as verifier',
 'import test_acquire_timeout_diagnostic as owner':'import test_acquire_timeout_diagnostic_v2 as owner',
 'acquire-timeout-diagnostic-plan.json':'acquire-timeout-diagnostic-v2-plan.json',
 '62a3d52f1ca09f6b76dcb47a5b8e212fae35187ccbeb609eb2101800ba08fb7e':'a20359abcd6df899452a27b8138fe31361d30de162e97228f7c330cfaecfc9bc',
 'candidate-v15.json':'candidate-v16.json','build-receipt-v15.json':'build-receipt-v16.json',
 'independent-review-v15.json':'independent-review-v16.json',
 '063a8324d2b8290c92f9ae1e4d6e8e4339b05707928169e7853ce298935bc76e':'0bfdd2dc27e4d8cee6d16f939c0adcd2e26fa06afcf6f0a695ae45eff7646dcb',
 'tested.testsRun==23':'tested.testsRun==29',
 "driver.bench.charged()==30112":"driver.bench.charged()==30612",
 'shared_ledger_still30112':'shared_ledger_still30612',
 'independent-acquire-final-fixtures.log':'independent-acquire-v2-final-fixtures.log',
 'independent-acquire-final-checks.json':'independent-acquire-v2-final-checks.json',
 'independent_acquire_timeout_controller_review_v15':'independent_acquire_timeout_controller_review_v2_candidate16',
 'This review starts no HTTP/service/native load and spends no load seconds':'Only synthetic loopback HTTP fixture servers; no candidate Gateway/Mock/dependency startup or native load. No load seconds spent',
 'Admin Stats uses actual owned admin Bearer only, encoded/decoded8MiB caps; no business fallback':'GET Stats and timing use actual owned business Bearer checked in private api_keys; admin-only is not a fallback. HTTPError raw encoded body/bounded prefix persists with status/hash/cap fields',
 'Two real fresh L3 Gateway+Mock processes/collections, same four primes and exact8192/4096+4096 byte prefix, serial2ms then8ms':'Every role uses a separate NativeStack with fresh embedding/reranker/Qdrant+Gateway+Mock and data directories; full close barrier before next. Same model flags/CPU4/GPU0/four primes and byte prefix',
 '768MiB pair forecast includes384MiB perarm audit112+finish64':'768MiB pair forecast includes both batch and role dependency trees within384MiB perarm audit112+finish64',
}
for old,new in replacements.items():
    assert old in text,old
    text=text.replace(old,new)
extra='''    check('pure_load500_and_wall4000_separate',driver.CHARGE==500 and driver.WALL_FORECAST_SECONDS==4000 and sum(driver.ROLE_WALL_SECONDS.values())==2000)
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
'''
needle='    source_after={name:sha(source/name) for name in native[\'source_files\']}\n'
assert needle in text
text=text.replace(needle,extra+'\n'+needle)
metadata='''    summary['layered_auth_scope']={'router_receipt':{'path':str(BASE/'m11-v16-auth-contract-review.json'),'sha256':sha(BASE/'m11-v16-auth-contract-review.json')},'python_HTTP_evidence_sha256':driver.verify_collector_auth_evidence(),'candidate_executable_probe_executed':False,'independent_owner29_fixture_rerun_includes_real_loopback_HTTP':True}
    summary['fresh_role_review']={'stack_names':driver.ROLE_STACK_NAMES,'scope':'Fresh process/data isolation, not observed KV/cache benefit or OS page-cache coldness','close_barrier':'All five process stopped/closed/live-empty before next role; same-name dependency PID+create_time reuse rejected by full reader','resource_scope':'Both disjoint batch and corresponding dependency dir enter sampler and final per-window inventory; global roots unchanged'}
    summary['load_wall_separation']={'inherited_charged':30612,'pure_load_precharge':500,'after_next_pair':31112,'formal_hold':14640,'aux_wall_forecast':4000,'actual_wall_scope':'Full phase/role elapsed includes native wall; do not add it a second time when calculating project elapsed'}
    summary['old001_history']={'failure_audit_sha256':sha(BASE/'diagnostic-acquire-001/failure-audit.json'),'state':'incomplete setup401, zero completed native windows','old500_refunded':False,'old_controller_acceptance_inherited':False}
'''
needle="    detailed=HERE/'independent-acquire-v2-final-checks.json';save(detailed,summary)\n"
assert needle in text
text=text.replace(needle,metadata+needle)
target=here/'independent-acquire-v2-final-review.py'
with target.open('x',encoding='utf-8') as stream:stream.write(text)
print(str(target))
