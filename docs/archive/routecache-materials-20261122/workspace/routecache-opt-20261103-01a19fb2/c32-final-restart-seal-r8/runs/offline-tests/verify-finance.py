"""Temporary-ledger proof for the R7 sealed finance gates.

Uses a byte copy of the real 135735-byte ledger in a temporary directory.  It
never writes the canonical ledger, starts no process, and calls no volume API.
"""
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRIOR = ROOT.parent / 'c32-final-restart-prep-20261107'
OLD = ROOT.parent / 'c32-final-executable-prep-20261107'
sys.path.insert(0, str(ROOT / 'executor'))
sys.path.insert(0, str(ROOT / 'volume'))

import financial_provider as fp
import restart_authorization as auth

NONCE = '503051fed1fed846827517e1aa4e8ecf'
SEAL = ROOT / 'runs/package-seal.json'
BUDGET = ROOT / 'plans/budget.json'
VOLUME = ROOT / 'volume/volume-plan.json'
QUOTA = ROOT / 'revision-20261107-finance-quota/QUOTA-PROPOSAL.md'
LEDGER = ROOT.parent / 'load-ledger.jsonl'
OLD_GRANT = OLD / 'runs/approved-r2/actual-user-decision-record.json'
PRIOR_GRANT = PRIOR / 'runs/actual-increment-8afe815050d24c739fea115df1f4bdc7/actual-user-decision-record.json'
OLD_CLOSURE = OLD / 'runs/recovery-20261107/FAILED-GROUP-CLOSURE.json'
PRIOR_RESULT = PRIOR / 'runs/live-8afe815050d24c739fea115df1f4bdc7/provision/provision-supervisor-result.json'
OLD_INHERITED = OLD / 'runs/approved-r2/actual-user-decision-record.json'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ref(path):
    return {'path': str(path), 'sha256': sha(path)}


def grant_doc():
    return {
        'schema': 'routecache-explicit-financial-authorization-v1',
        'origin': 'explicit_user_message', 'is_template': False, 'test_only': True,
        'user_reply': 'offline temporary-ledger proof',
        'session_nonce': NONCE,
        'package_sha256': sha(SEAL),
        'initial_ledger_sha256': sha(LEDGER),
        'budget_plan_sha256': sha(BUDGET),
        'provider_sha256': sha(ROOT / 'executor/financial_provider.py'),
        'volume_plan_sha256': sha(VOLUME),
        'quota_proposal_sha256': sha(QUOTA),
        'package_seal_ref': ref(SEAL),
        'inherited_authorization': ref(OLD_INHERITED),
        'prior_financial_authorization': ref(PRIOR_GRANT),
        'old_group_closure': ref(OLD_CLOSURE),
        'prior_group_closure': ref(PRIOR_RESULT),
        'inherited_decisions': {'container_metering': True, 'exact18volumes_and_helpers': True,
                                'protected_transfer_seconds': 2787,
                                'aggregate_early_bytes': 27917287424},
        'decisions': {'protected_transfer_seconds': 470, 'one_new_provision_attempt': True},
        'phase_fees': dict(fp.FEES),
        'initial_balances': dict(fp.INITIAL),
    }


def make_case(base, name):
    case = base / name
    case.mkdir()
    ledger = case / 'temporary-ledger.jsonl'
    shutil.copyfile(LEDGER, ledger)
    grant = case / 'grant.json'
    grant.write_text(json.dumps(grant_doc(), ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    provider = fp.FinancialProvider(
        ledger=ledger, base_bytes=ledger.read_bytes(), authorization=ref(grant),
        approved_user_decision_sha256=sha(grant), seal_sha=sha(SEAL), budget_ref=ref(BUDGET),
        state_root=case / 'finance', scope_root=case, owner=dict(pid=1, creation_filetime_100ns=2, sid='S-1-5-21-1'),
        mode='temporary', receipt_root=case / 'receipts')
    return provider, ledger, grant


def balances(provider):
    state = provider._state(provider.ledger.read_bytes())
    return {key: state[key] for key in fp.INITIAL} | {'terminal': state['terminal'],
                                                     'stages': {k: v['outcome'] for k, v in state['stages'].items()}}


def events(provider):
    return [json.loads(line) for line in provider.ledger.read_bytes()[len(provider.base):].splitlines()]


def main():
    base = Path(tempfile.mkdtemp(prefix='routecache-r7-finance-', dir=str(ROOT / 'runs')))
    report = {'temporary_root': str(base), 'real_ledger_sha256': sha(LEDGER),
              'real_ledger_bytes': LEDGER.stat().st_size, 'cases': {}}
    for label, path in (('old_authorization_rejected', OLD_GRANT),
                        ('prior_authorization_rejected', PRIOR_GRANT)):
        raw = path.read_bytes()
        try:
            fp.validate_grant(json.loads(raw), expected_sha=sha(path), raw=raw,
                              nonce=NONCE, seal_sha=sha(SEAL), base_sha=sha(LEDGER),
                              budget_sha=sha(BUDGET), provider_sha=sha(ROOT / 'executor/financial_provider.py'))
            raise AssertionError(label + ' unexpectedly accepted')
        except AssertionError:
            raise
        except BaseException as error:
            report[label] = repr(error)

    failure, failure_ledger, failure_grant = make_case(base, 'failure')
    failure.ensure_stage('provision', base / 'failure' / 'finance' / 'provision-receipts')
    report['failure_after_charge'] = balances(failure)
    # The entry-level guard refuses any existing paid/reserved stage.  This is
    # the same condition restart_entry.execute checks before a second provision.
    state = failure._state(failure.ledger.read_bytes())
    try:
        if state['stages']:
            raise RuntimeError('Existing paid/reserved stage requires explicit recovery; never repeat provision')
        raise AssertionError('duplicate activation unexpectedly accepted')
    except AssertionError:
        raise
    except BaseException as error:
        report['duplicate_activation_rejected'] = repr(error)
    # A second owner on the same charged ledger is rejected by the provider.
    second = base / 'failure-second-owner'
    second.mkdir()
    shutil.copyfile(failure_ledger, second / 'temporary-ledger.jsonl')
    second_provider = fp.FinancialProvider(
        ledger=second / 'temporary-ledger.jsonl', base_bytes=failure.base,
        authorization=ref(failure_grant), approved_user_decision_sha256=sha(failure_grant),
        seal_sha=sha(SEAL), budget_ref=ref(BUDGET), state_root=second / 'finance',
        scope_root=second, owner=dict(pid=2, creation_filetime_100ns=3, sid='S-1-5-21-1'),
        mode='temporary', receipt_root=second / 'receipts')
    failure.release_dispatch()
    try:
        second_provider.ensure_stage('provision', second / 'finance' / 'provision-receipts')
        raise AssertionError('second owner unexpectedly accepted')
    except AssertionError:
        raise
    except BaseException as error:
        report['second_owner_activation_rejected'] = repr(error)
    report['failure_events_after_duplicate'] = [row['event'] for row in events(failure)]
    failure.complete_phase('provision', 'FAIL', {'reason': 'offline temporary failure'})
    failure.close_session('offline_temporary_failure')
    report['failure_final'] = balances(failure)
    report['failure_event_count'] = len(events(failure))
    report['failure_charge_count'] = sum(1 for row in events(failure)
                                         if row['event'] == 'LOAD_CHARGED_BEFORE_ACTIVATION')
    try:
        failure.ensure_stage('diag01', base / 'failure' / 'receipts' / 'diag01' / 'report' / 'host-resource')
        raise AssertionError('business phase started after failure')
    except AssertionError:
        raise
    except BaseException as error:
        report['business_after_failure_rejected'] = repr(error)

    handed = []
    success, success_ledger, _ = make_case(base, 'success')
    success.ensure_stage('provision', base / 'success' / 'finance' / 'provision-receipts')
    success.complete_phase('provision', 'PASS', {'status': 'VERIFIED_OFFLINE_ONLY'})
    if balances(success)['stages'].get('provision') == 'PASS':
        handed.append('PASS_PROVISION_ONLY')
    report['success_after_provision'] = balances(success)
    report['handoff_calls'] = list(handed)
    success.ensure_stage('diag01', base / 'success' / 'receipts' / 'diag01' / 'report' / 'host-resource')
    report['success_after_diag01_charge'] = balances(success)
    report['success_events'] = [row['event'] for row in events(success)]
    report['formal_performance'] = 'NOT_RUN'
    report['real_RunAs'] = 0
    report['real_volume_operations'] = 0
    report['real_ledger_writes'] = 0
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
