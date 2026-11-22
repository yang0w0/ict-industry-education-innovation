"""Static closeout only: hashes/metadata; no services, RPC, tests or ledger writes."""
from pathlib import Path
from datetime import datetime,timezone
import difflib,hashlib,json,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
DELIVERY=HERE.parent
BASE=DELIVERY.parent

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def record(p):
    p=Path(p);return {'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)}
def matches(row):
    actual=record(row['path'])
    assert actual['sha256']==row['sha256'] and actual['bytes']==row['bytes'],row['path']
    return actual

def main():
    source=read(BASE/'c32-online-epochs-candidate-20261106/source-identity.json')
    verified=[matches(row) for row in source['source_inputs']]
    binary=matches(source['binary'])
    assert len(verified)==453 and binary['sha256']=='943d5100e7ebb0352a390e4964083fe718c22c85442b051001c0b2b1f1cc0a7f'
    freeze=read(DELIVERY/'preparation-readiness.json')
    pinned={row['path']:row for row in freeze['frozen_artifacts']}
    own_files=[DELIVERY/'paths.py',*(DELIVERY/'runner'/name for name in ('run.py','archive_own.py','test_offline.py','test_paths.py','plan.json')),
        DELIVERY/'observer/rc_native_end_observer/observer.py']
    path_code=[matches(pinned[str(p)]) for p in own_files]
    old=BASE/'c32-online-epochs-execution-20261106'
    initial=read(DELIVERY/'initial-identity.json')
    old_index=read(old/'evidence-index.json')
    old_selected=[]
    for row in old_index['artifacts']+old_index['references']:
        if Path(row['path']) in [old/'runner/run.py',old/'runner/plan.json',old/'group-reservation.json',old/'campaign/a01/result.json']:
            old_selected.append(matches(row))
    old_state=read(old/'campaign/a01/result.json')
    assert old_state['state']=='failed' and read(old/'group-reservation.json')['remaining_reserved_seconds']==0
    formal=[]
    for index in range(1,5):
        root=BASE/'ep32'/f'a{index:02d}'
        files=[str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()]
        assert files==['protocol.json'],files
        protocol=read(root/'protocol.json')
        assert protocol['scope']!=read(old/'runner/plan.json')['scope']
        formal.append({'arm_index':index,'root':str(root),'files':files,'protocol':record(root/'protocol.json'),
            'dispatch_or_result':False,'services_or_requests_started':False})
    admission=read(DELIVERY/'resource-admission.json');diagnostic=read(DELIVERY/'diagnostic-completion.json')
    assert admission['root_admitted'] is False and admission['verdict']['failures']==['aggregate_early_gate']
    assert admission['current_group_reserved_seconds']==0 and admission['new_formal_charge_seconds']==0
    assert diagnostic['passed'] is True and diagnostic['synthetic_points']==8 and diagnostic['processes_exited'] is True
    assert not (DELIVERY/'group-reservation.json').exists()
    diffs={}
    for name in ('run.py','archive_own.py','test_offline.py'):
        a=(old/'runner'/name).read_text(encoding='utf-8').splitlines(True)
        b=(DELIVERY/'runner'/name).read_text(encoding='utf-8').splitlines(True)
        diff=''.join(difflib.unified_diff(a,b,fromfile='old-execution/runner/'+name,tofile='shortpath/runner/'+name))
        target=HERE/(name+'.diff');target.write_text(diff,encoding='utf-8');diffs[name]=record(target)
    result={'schema':'shortpath_static_patch_review_v1','at_utc':datetime.now(timezone.utc).isoformat(),
        'passed':True,'review_mode':'static hash and filesystem metadata only; no services/RPC/tests/ledger writes',
        'path_code_matches_root_freeze':path_code,'candidate_source_inputs_verified':len(verified),'candidate_binary':binary,
        'root_preparation_freeze':record(DELIVERY/'preparation-readiness.json'),'root_freeze_records':len(freeze['frozen_artifacts']),
        'old_execution_initial_full_verification':initial['old_evidence_verified'],'old_execution_selected_reverified':old_selected,
        'old_failed_A1_preserved':True,'old_failure_no_refund_seconds':1300,'prior_old_execution_index':record(old/'evidence-index.json'),
        'formal_arms_clean':formal,'new_formal_reservation_seconds':0,'new_formal_charge_seconds':0,
        'formal_scope':admission['scope'],'formal_status':'NOT_RUN_RESOURCE_NO_GO','formal_gate':record(DELIVERY/'resource-admission.json'),
        'gate_measure_bytes':admission['gate_bytes'],'full_group_forecast_bytes':admission['full_group_forecast_bytes'],
        'early_limit_bytes':admission['verdict']['limits']['aggregate_early_bytes'],'shortfall_bytes':-admission['projected_margin_bytes'],
        'diagnostic':record(DELIVERY/'diagnostic-completion.json'),'diagnostic_scope':diagnostic['scope'],
        'diagnostic_physical_owner':diagnostic['physical_owner'],'synthetic_points_retained':8,'diagnostic_separate_from_formal':True,
        'charged_total_seconds':diagnostic['charged_total_seconds'],'stop_without_retry_or_cleanup_workaround':True,
        'review_diffs':diffs,'unverified':['Exact original failing OS call remains untraced; old long-path cause stays strong inference.',
            'No new ABBA performance, stable-memory gate or native AIPerf evidence exists; storage failure stopped before these stages.']}
    (HERE/'minimal-patch-identity.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':True,'source_inputs':len(verified),'root_freeze_records':len(freeze['frozen_artifacts']),
        'formal_arms_clean':4,'formal_started':0,'shortfall_bytes':result['shortfall_bytes']}))

if __name__=='__main__':main()
