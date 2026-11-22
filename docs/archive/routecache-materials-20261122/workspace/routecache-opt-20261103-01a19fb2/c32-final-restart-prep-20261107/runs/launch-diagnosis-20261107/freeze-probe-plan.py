"""Freeze only review inputs. Never creates an actual approval or runs a probe."""
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
EVIDENCE=HERE.parents[2]
NONCE='a49b7c4725854e72826d7763258b1829'
def ref(path):return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
def main():
    ledger=EVIDENCE/'load-ledger.jsonl'
    assert ledger.stat().st_size==122044 and ref(ledger)['sha256']=='ba9f5afcb7621d1223147071efaba55c1b82d9580470993e802dbfbdd19923c0'
    names=['probe_parent.py','probe_helper.py','boundary_journal.py','traced_native.py','probe_finance.py','record_probe_approval.py']
    plan=dict(schema='routecache-zero-business-probe-plan-v1',status='PREPARED_NOT_APPROVED',nonce=NONCE,
        trusted_python=ref(HERE.parents[3]/'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Scripts/python.exe'),
        files={name:ref(HERE/name) for name in names},working_directory=str(ROOT/'volume'),
        budget=dict(fee_seconds=60,work_seconds=40,observe_seconds=50,account_seconds=60),
        deadline_origin='earlier_of_entry_and_committed_charge',
        base_ledger=dict(path=str(ledger),bytes=122044,sha256=ref(ledger)['sha256']),
        output_root=str(HERE/('probe-run-'+NONCE)),
        initial_balances=dict(charged=65372,unreserved=8405,protected=11623,C64_reserved=1000,active_reserved=0),
        proposed_balances_after_charge=dict(charged=65432,unreserved=8345,protected=11623,C64_reserved=1000,active_reserved=0),
        additional_transfer_seconds=0,maximum_new_RunAs=1,maximum_business_requests=0,maximum_volumes_created=0,
        administrator_scope=dict(executable='trusted_python',script='probe_helper.py',
            allowed='Only self PID/FILETIME/SID/session/elevation reads and bounded fixed-directory receipts; no privilege adjustment.',
            added_role_count=1,prior16_business_helpers_unchanged=True),
        fixed_argv=['<trusted_python>','-E','-S','-B','<fixed_probe_helper>',
            '--input-sha256','<bound-start-input-sha256>',
            '--work-deadline-unix-ns','<original-work-wall>',
            '--observe-deadline-unix-ns','<original-observe-wall>',
            '--account-deadline-unix-ns','<original-account-wall>',
            '--work-monotonic-ns','<original-work-mono>',
            '--observe-monotonic-ns','<original-observe-mono>',
            '--account-monotonic-ns','<original-account-mono>'],
        shell_flags=dict(verb='runas',mask=0x40|0x400|0x100,show=0,COM_initialize_flags=6),
        receipts_maximum=dict(total_conservative_bytes=3*1024**2,finance_bytes=512*1024,journal_bytes_each=256*1024),
        refusal=['missing actual diagnostic reply','wrong code/plan/base/nonce','existing fixed output root or marker',
            'mutex or dispatch conflict','nonordinary parent','wrong helper identity','deadline or log cap exceeded'],
        stop='Any failure ends this one probe; consumed fee is retained, no retry, no volume/business activation.',
        evidence_scope='Before-call ENTER is durable intent, not instruction-pointer proof of OS entry. Missing interpreter/earliest import/global IO evidence remains UNKNOWN.',
        old_group_cancellation='UNKNOWN; exact old helpers are blocked before volume APIs by stale complete payment SHA',
        old_failures=[ref(EVIDENCE/'c32-final-executable-prep-20261107/runs/recovery-20261107/FAILED-GROUP-CLOSURE.json'),
                      ref(ROOT/'runs/execution-20261107/FAILED-GROUP-CLOSURE.json')],
        engineering_validation='REUSED; do not repeat Go build/race/clean-copy/B24',
        current_approval=False,current_RunAs_calls=0,current_ledger_mutations=0)
    path=HERE/'PROBE-PLAN.json'
    with path.open('x',encoding='utf8') as stream:json.dump(plan,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps({'plan':ref(path),'code_files':len(names),'current_RunAs_calls':0,'current_ledger_writes':0}))

if __name__=='__main__':main()
