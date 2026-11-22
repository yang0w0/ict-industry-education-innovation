"""Create immutable review materials only; no live approval or runtime action."""
from pathlib import Path
import difflib
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'runs'
sys.path.insert(0,str(ROOT/'executor'))
from core import read,require,sha
from prepare import seal
from build_bindings import build
from build_session_review import build as review
from admit import validate_package
from restart_entry import NONCE,load_index

def ref(path):return {'path':str(path),'sha256':sha(path)}
def save(name,value):
    path=OUT/name
    with path.open('x',encoding='utf8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')
    return ref(path)

def main():
    context=read(OUT/'PREPARATION-CONTEXT.json');old=Path(context['old_root'])
    require(sha(ROOT.parent/'load-ledger.jsonl')==context['base_ledger']['sha256'],'Canonical ledger drifted')
    target=OUT/'package-seal.json';seal(target)
    current=read(target);before=read(context['old_seal']['path'])
    changed={n:{'before':before['files'][n],'after':v} for n,v in current['files'].items()
             if n in before['files'] and before['files'][n]!=v}
    added={n:v for n,v in current['files'].items() if n not in before['files']}
    require(not set(before['files'])-set(current['files']),'Preserved members removed')
    from restart_authorization import CHANGED,ADDED
    require(set(changed)<=CHANGED and set(added)==ADDED,'Unexpected preparation source difference')
    patch=[]
    for relative in sorted(set(changed)|set(added)):
        prior=(old/relative).read_text(encoding='utf8').splitlines(True) if relative in changed else []
        after=(ROOT/relative).read_text(encoding='utf8').splitlines(True)
        patch.extend(difflib.unified_diff(prior,after,fromfile='preserved/'+relative,tofile='restart/'+relative))
    with (OUT/'SOURCE-DIFF.patch').open('x',encoding='utf8') as stream:stream.write(''.join(patch))
    delta=save('SOURCE-DIFF.json',dict(old_seal=context['old_seal'],new_seal=ref(target),changed=changed,added=added,
        volume_plan_byte_identical=True,administrator_helper_count=16,volume_count=18))
    build(OUT/'bindings',target)
    review(OUT/'bindings',target,OUT/'session-review')
    packet=read(OUT/'session-review/finance-packet-review.json')
    packet.pop('warning',None)
    finance=save('pending-finance-packet.json',packet)
    audit=old/'runs/restart-preparation-20261107/OLD-EXECUTOR-AUDIT.json'
    require(sha(audit)=='6d761bcd6da2a9ef39b484c7cb5f2bfe4864e127d672a53738e601ffb3fc3d43','Old executor audit changed')
    index=dict(schema='routecache-once-restart-entry-v1',session_nonce=NONCE,seal_ref=ref(target),
        finance_packet=finance,binding=ref(OUT/'bindings/diag01.json'),
        bootstrap_source=ref(ROOT/'executor/bootstrap_host.py'),supervisor_source=ref(ROOT/'executor/provision_supervisor.py'),
        old_executor_audit=ref(audit),invocation_marker=str(OUT/('invocation-'+NONCE+'.json')),
        provision_out=str(OUT/('live-'+NONCE)/'provision'),runtime_out=str(OUT/('live-'+NONCE)/'runtime'))
    pending=save('pending-entry-index.json',index)
    load_index(pending['path'],pending['sha256'])
    for item in read(OUT/'bindings/binding-index.json')['bindings']:
        validate_package(read(item['path']),sha(target))
    decision=dict(schema='routecache-one-increment-decision-v1',status='AWAITING_ACTUAL_INCREMENT_APPROVAL',session_nonce=NONCE,
        increment={'protected_transfer_seconds':230,'one_new_provision_attempt':True},new_seal=ref(target),
        entry_script=ref(ROOT/'executor/restart_entry.py'),recording_script=ref(OUT/'record_increment.py'),
        pending_index=pending,source_difference=delta,source_patch=ref(OUT/'SOURCE-DIFF.patch'),
        base_ledger=context['base_ledger'],original_authorization=context['original_grant'],old_group_closure=context['old_failure'],
        old_executor_audit=ref(audit),source_reuse=ref(OUT/'SOURCE-EVIDENCE-REUSE.json'),
        budget=dict(total_seconds=9635,fees={'provision':230,'diag01':605,'C32_six':7800,'C64_two':1000},
            current={'charged':65142,'unreserved':8405,'protected':11853,'C64_reserved':1000,'active_reserved':0},
            after_new_transfer={'unreserved':8635,'protected':11623},
            final_if_all_consumed={'charged':74777,'unreserved':0,'protected':11623,'C64_reserved':0,'active_reserved':0}),
        inherited_scope='Original four technical decisions remain valid; no repeated2787, no rewritten old approval.',
        unchanged={'volumes':18,'admin_helper_roles':16,'provision_work_seconds':180,'cleanup_latest_seconds':220,
            'accounting_seconds':230,'group_seconds':9635,'aggregate_early_bytes':27917287424,'aggregate_hard_bytes':34359738368,
            'C32_native_seconds_each':600,'C32_concurrency':32,'C32_workers':4,'C32_result_processes':2,
            'pair_TTFT_P99_reduction_min':0.4,'pair_full_request_mean_TPOT_reduction_min':0.3},
        refusal_rules=['missing actual reply','wrong grant/nonce/base/seal','existing invocation marker','old helper/source/proof drift',
            'global dispatch conflict','fresh complete inventory or stable RAM failure','any formal stage failure'],
        runtime_admission='NOT_RUN_REQUIRED_AFTER_APPROVAL; no current resource GO',
        past_runas_cancellation='UNKNOWN; exact late old request rejected before volume APIs by stale full-ledger SHA',
        execution_guard='Group mutex plus permanent marker; byte0 held during provisioning, reacquired by actual host before WAIT/UAC/phase; conflict fails without retry.',
        risks=['Thread repair is offline tested; actual ShellExecuteEx return and all volume/runtime behavior remain unverified.',
               'Any charged failure stays charged; no replacement business arm or automatic provisioning retry.'],
        real_financial_writes=0,real_RunAs_calls=0,real_volume_operations=0,actual_increment_approved=False)
    decision_ref=save('INCREMENT-DECISION.json',decision)
    receipt=save('PREPARATION-RECEIPT.json',dict(status='ASSEMBLY_PASS_PENDING_APPROVAL',decision=decision_ref,
        pending_index=pending,new_seal=ref(target),validated_static_templates=9,changed_members=len(changed),added_members=len(added),
        canonical_ledger_sha256=sha(ROOT.parent/'load-ledger.jsonl'),real_financial_writes=0,real_RunAs_calls=0,
        invocation_marker_exists=Path(index['invocation_marker']).exists(),source_difference=delta))
    print(json.dumps(dict(receipt=receipt,decision=decision_ref,pending_index=pending,seal=ref(target))))

if __name__=='__main__':main()
