"""R11 offline transfer verification on a temporary ledger (approved offline scope only).

Real ledger and the sealed packages stay read-only. Scenarios:
  S1 atomic 230s single-destination transfer (protected->unreserved only) + conservation
  S2 duplicate activation neither transfers nor charges twice
  S3 crash recovery at the four finance interruption points (no double charge)
  S4 superseded/withdrawn/consumed authorizations rejected:
     470 proposal, 630 proposal, R8 withdrawn nonce, R10's consumed decisions,
     the REAL R10 grant replayed, and an R10-grant variant with the stale pre-R10 base
  S5 provision failure charges 230 exactly once; no following stage starts
The real ledger is asserted byte-identical before and after the whole run.
"""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPT = HERE.parents[2]
R11 = OPT / 'c32-final-restart-seal-r11'
R10WS = OPT / 'c32-final-restart-seal-r10'
REAL = OPT / 'load-ledger.jsonl'
WORK = None


def next_work():
    n = 1
    while (HERE / ('verify-transfer-run%02d' % n)).exists():
        n += 1
    return HERE / ('verify-transfer-run%02d' % n)


sys.path.insert(0, str(R11 / 'executor'))
import financial_provider as fp  # noqa: E402
import restart_authorization as ra  # noqa: E402

R11_DECISIONS = {'protected_transfer_seconds': 230, 'transfer_destination_unreserved_seconds': 230,
                 'transfer_destination_C64_seconds': 0, 'one_new_provision_attempt': True}
OLD_PROPOSALS = {
    'superseded-470': {'protected_transfer_seconds': 470, 'transfer_destination_unreserved_seconds': 440,
                       'transfer_destination_C64_seconds': 30, 'one_new_provision_attempt': True},
    'superseded-630': {'protected_transfer_seconds': 630, 'transfer_destination_unreserved_seconds': 600,
                       'transfer_destination_C64_seconds': 30, 'one_new_provision_attempt': True},
    'r10-consumed-decisions': {'protected_transfer_seconds': 635, 'transfer_destination_unreserved_seconds': 605,
                               'transfer_destination_C64_seconds': 30, 'one_new_provision_attempt': True},
}
FAULT_POINTS = ('partial_shadow', 'before_replace', 'partial_receipt', 'before_receipt_publish')
R10_GRANT_PATH = R10WS / 'runs/actual-approval/actual-user-decision-record.json'
R10_GRANT_SHA = '40693657d017bc24b400b9800f7f7584edabed88935469f857d7fd2574cd889b'


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    return True


def build_seal_fixture():
    """Fixture seal = R10 package-seal table re-hashed against current R11 disk."""
    prior_raw = (R10WS / 'runs/package-seal.json').read_bytes()
    check(hashlib.sha256(prior_raw).hexdigest() == ra.R10_SEAL_SHA, 'R10 package seal SHA drifted')
    before = json.loads(prior_raw)['files']
    check(len(before) == 2774, len(before))
    after = {}
    changed = []
    for rel in sorted(before):
        raw = (R11 / rel).read_bytes()
        entry = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
        after[rel] = entry
        if before[rel] != entry:
            changed.append(rel)
    extra = set(after) - set(before)
    check(extra == set(), 'unexpected added members: ' + str(sorted(extra)))
    check(set(changed) <= ra.CHANGED, 'drift outside the declared R11 scope: ' + str(sorted(set(changed) - ra.CHANGED)))
    for name in ('volume/provision.py', 'volume/initialize_partition.ps1', 'volume/phase_acl.ps1',
                 'volume/admin_coordinator.py', 'volume/admin_native.py'):
        check(after[name] == before[name], 'frozen member drifted: ' + name)
    check(after['volume/volume-plan.json']['sha256'] == ra.VOLUME_SHA, 'volume plan outside the revised scope')
    check(after['revision-20261107-finance-quota/QUOTA-PROPOSAL.md']['sha256'] == ra.QUOTA_SHA, 'quota proposal drifted')
    seal = {'schema': 'final_acceptance_preparation_package_seal_v1', 'status': 'PREPARED_NOT_ADMITTED',
            'identity': fp.read(R11 / 'INPUT-IDENTITY.json'), 'files': after}
    path = WORK / 'fixture-package-seal.json'
    path.write_text(json.dumps(seal, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    return path, fp.sha(path), sorted(changed)


def build_grant(seal_path, seal_sha, *, nonce=None, decisions=None):
    inherited = fp.read(ra.OLD / 'runs/approved-r2/actual-user-decision-record.json')
    grant = {
        'schema': 'routecache-explicit-financial-authorization-v1', 'origin': 'explicit_user_message',
        'is_template': False, 'test_only': True,
        'user_reply': 'TEMPORARY OFFLINE VERIFICATION FIXTURE. No permission for the real project ledger.',
        'session_nonce': nonce or ra.NONCE,
        'package_sha256': seal_sha,
        'initial_ledger_sha256': ra.BASE_SHA,
        'budget_plan_sha256': fp.sha(R11 / 'plans/budget.json'),
        'provider_sha256': fp.sha(R11 / 'executor/financial_provider.py'),
        'volume_plan_sha256': fp.sha(R11 / 'volume/volume-plan.json'),
        'quota_proposal_sha256': ra.QUOTA_SHA,
        'inherited_authorization': {'path': str(ra.OLD / 'runs/approved-r2/actual-user-decision-record.json'),
                                    'sha256': ra.OLD_GRANT_SHA},
        'inherited_decisions': inherited['decisions'],
        'prior_financial_authorization': {'path': str(ra.PRIOR / 'runs/actual-increment-8afe815050d24c739fea115df1f4bdc7/actual-user-decision-record.json'),
                                          'sha256': ra.PRIOR_GRANT_SHA},
        'old_group_closure': {'path': str(ra.OLD / 'runs/recovery-20261107/FAILED-GROUP-CLOSURE.json'),
                              'sha256': ra.OLD_CLOSURE_SHA},
        'prior_group_closure': {'path': str(ra.PRIOR / 'runs/live-8afe815050d24c739fea115df1f4bdc7/provision/provision-supervisor-result.json'),
                                'sha256': ra.PRIOR_RESULT_SHA},
        'package_seal_ref': {'path': str(seal_path), 'sha256': seal_sha},
        'decisions': decisions or R11_DECISIONS,
        'phase_fees': fp.FEES, 'initial_balances': fp.INITIAL,
    }
    return grant


def make(root, grant, *, fault=None, base_bytes=None, seal_sha=None, seal_path=None):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    base = base_bytes if base_bytes is not None else BASE
    ledger = root / 'temporary-ledger.jsonl'
    ledger.write_bytes(base)
    auth_path = root / 'temporary-user-decision.json'
    auth_path.write_bytes(fp.encoded(grant))
    auth = {'path': str(auth_path), 'sha256': fp.sha(auth_path)}
    budget = {'path': str(R11 / 'plans/budget.json'), 'sha256': fp.sha(R11 / 'plans/budget.json')}
    kwargs = dict(ledger=ledger, base_bytes=base, authorization=auth,
                  approved_user_decision_sha256=auth['sha256'], seal_sha=seal_sha, budget_ref=budget,
                  state_root=root / 'execution' / ('finance-' + grant['session_nonce']),
                  scope_root=root / 'execution', owner='verify-r11', mode='temporary', fault=fault)
    return fp.FinancialProvider(**kwargs), kwargs


def phase_items(root, provider, nonce=None):
    nonce = nonce or ra.NONCE
    items = []
    for phase in fp.PHASES[1:]:
        tdir = Path(root) / 'templates'
        tdir.mkdir(parents=True, exist_ok=True)
        tpath = tdir / (phase + '.json')
        tpath.write_bytes(fp.encoded({'phase_id': phase, 'session_nonce': nonce,
                                      'report_root': str(provider.receipt_root / phase / 'report')}))
        items.append({'phase_id': phase, 'template': {'path': str(tpath), 'sha256': fp.sha(tpath)},
                      'proof_inputs': {'mode': 'PROVIDER_SYNCHRONOUS'}})
    return items


def events_of(provider):
    return [json.loads(line) for line in provider.ledger.read_bytes()[len(BASE):].splitlines()]


def provision_pass(provider):
    provider.ensure_stage('provision', provider.state_root / 'provision-receipts')
    provider.complete_phase('provision', 'PASS')


def scenario_atomic_transfer(guard):
    root = WORK / 's1-atomic-transfer'
    p, _ = make(root, guard, seal_sha=SEAL_SHA, seal_path=SEAL_PATH)
    p.acquire_dispatch()
    with p._locked():
        p._transfer()
    raw = p.ledger.read_bytes()
    state = p._state(raw)
    check(state['transferred'] and not state['stages'] and not state['terminal'], 'S1: transfer state not reached')
    check({k: state[k] for k in fp.INITIAL} == dict(charged=65842, unreserved=8770, protected=10758,
          C64_reserved=1030, active_reserved=0), 'S1: post-transfer balances differ')
    check(sum(state[k] for k in fp.INITIAL) == 86400, 'S1: budget conservation failed after transfer')
    events = [json.loads(line) for line in raw[len(BASE):].splitlines()]
    check(len(events) == 1 and events[0]['event'] == 'PROTECTED_BUDGET_TRANSFER', 'S1: transfer is not one atomic append')
    t = events[0]
    check((t['transfer_seconds'], t['from_bucket'], t['protected_before'], t['protected_after'], t['unreserved_before'],
           t['unreserved_after'], t['C64_reserved_before'], t['C64_reserved_after']) ==
          (230, 'protected', 10988, 10758, 8540, 8770, 1030, 1030), 'S1: transfer values differ')
    check(t['destinations'] == [{'bucket': 'unreserved', 'seconds': 230, 'before': 8540, 'after': 8770}],
          'S1: single destination not recorded explicitly')
    check(t['total_ceiling'] == 86400 and t['previous_ledger_sha256'] == fp.digest(BASE), 'S1: ceiling/chain binding differs')
    check(raw == BASE + fp.encoded(t), 'S1: ledger is not base plus exactly the one transfer event')
    with p._locked():
        p._transfer()
    check(p.ledger.read_bytes() == raw, 'S1: repeated transfer call appended bytes')
    check(65842 + 9800 + 10758 == 86400 and 75642 + 10758 == 86400 and 8770 + 1030 == 9800,
          'S1: conservation identities do not hold')
    p.release_dispatch()
    return {'balances_after_transfer': {k: state[k] for k in fp.INITIAL}, 'destinations': t['destinations'],
            'events': 1, 'conservation': '65842+9800+10758=86400; 75642+10758=86400; 8770+1030=9800'}


def scenario_duplicate_activation(guard):
    root = WORK / 's2-duplicate-activation'
    p, _ = make(root, guard, seal_sha=SEAL_SHA, seal_path=SEAL_PATH)
    items = phase_items(root, p)
    provision_pass(p)
    first = p.ensure_phase(items[0])
    raw = p.ledger.read_bytes()
    check(p.ensure_phase(items[0]) == first and p.ledger.read_bytes() == raw,
          'S2: duplicate activation changed the ledger')
    p.complete_phase('diag01', 'FAIL')
    raw = p.ledger.read_bytes()
    p.complete_phase('diag01', 'FAIL')
    check(p.ledger.read_bytes() == raw, 'S2: repeated close appended bytes')
    try:
        p.ensure_phase(items[0])
        raise AssertionError('S2: activation after terminal close was accepted')
    except RuntimeError:
        pass
    events = events_of(p)
    check(sum(e['event'] == 'PROTECTED_BUDGET_TRANSFER' for e in events) == 1, 'S2: transfer executed twice')
    check(sum(e['event'] == 'LOAD_CHARGED_BEFORE_ACTIVATION' and e['phase_id'] == 'provision' for e in events) == 1,
          'S2: provision charged twice')
    state = p.recover()
    check(state['balances']['charged'] == 66722, 'S2: charged total differs (expected 65842+230+650)')
    p.close_session('duplicate_activation_verified')
    return {'charged_seconds': 66722, 'transfer_events': 1, 'provision_charge_events': 1, 'diag01_charge_events': 1}


def scenario_crash_recovery(guard):
    detail = {}
    for point in FAULT_POINTS:
        root = WORK / ('s3-crash-' + point)
        p, kwargs = make(root, guard, seal_sha=SEAL_SHA, seal_path=SEAL_PATH)
        items = phase_items(root, p)
        provision_pass(p)
        fired = []

        def fault(at, point=point, fired=fired):
            if at == point and not fired:
                fired.append(at)
                raise OSError('injected_' + point)

        p.fault = fault
        try:
            p.ensure_phase(items[0])
            raise AssertionError('S3: fault ' + point + ' never fired')
        except OSError:
            pass
        p.release_dispatch()
        kwargs = dict(kwargs, fault=None)
        q = fp.FinancialProvider(**kwargs)
        q.recover()
        ref = q.ensure_phase(items[0])
        check(Path(ref['path']).is_file(), 'S3: recovered proof receipt missing')
        events = events_of(q)
        check(sum(e['event'] == 'LOAD_CHARGED_BEFORE_ACTIVATION' and e['phase_id'] == 'diag01' for e in events) == 1,
              'S3: double charge after recovery at ' + point)
        q.complete_phase('diag01', 'FAIL')
        q.close_session('crash_recovered_' + point)
        state = q.recover()
        check(state['balances']['charged'] == 66722, 'S3: charged total after recovery differs at ' + point)
        check(state['business_retry_authorized'] is False, 'S3: recovery authorized a business retry')
        check(sum(state['balances'][k] for k in fp.INITIAL) == 86400, 'S3: conservation failed after recovery at ' + point)
        detail[point] = {'charged_seconds': 66722, 'double_charge': False, 'retry_authorized': False}
    return detail


def scenario_old_authorizations(seal_sha, seal_path):
    detail = {}
    for label, decisions in OLD_PROPOSALS.items():
        grant = build_grant(seal_path, seal_sha, decisions=decisions)
        root = WORK / ('s4-' + label)
        try:
            make(root, grant, seal_sha=seal_sha, seal_path=seal_path)
            raise AssertionError('S4: superseded proposal ' + label + ' was accepted')
        except RuntimeError:
            pass
        detail[label] = 'rejected'
    grant = build_grant(seal_path, seal_sha, nonce=ra.R8_NONCE)
    root = WORK / 's4-withdrawn-r8-nonce'
    try:
        make(root, grant, seal_sha=seal_sha, seal_path=seal_path)
        raise AssertionError('S4: withdrawn R8-nonce authorization was accepted')
    except RuntimeError:
        pass
    detail['withdrawn-r8-nonce'] = 'rejected'
    # R10's real consumed grant replayed verbatim.
    check(fp.sha(R10_GRANT_PATH) == R10_GRANT_SHA, 'R10 consumed grant bytes changed')
    grant = json.loads(R10_GRANT_PATH.read_text(encoding='utf8'))
    root = WORK / 's4-r10-consumed-grant-replay'
    try:
        make(root, grant, seal_sha=seal_sha, seal_path=seal_path)
        raise AssertionError('S4: the consumed R10 grant was replay-accepted')
    except RuntimeError:
        pass
    detail['r10-consumed-grant-replay'] = 'rejected'
    # R10-shaped grant with R11 decisions but the stale pre-R10 base.
    grant = build_grant(seal_path, seal_sha)
    grant['initial_ledger_sha256'] = 'd1c48b6591c7ff08180de1a7fedb7d8b3e08452b972e4b9e17f52c4001e04e53'
    root = WORK / 's4-r10-grant-with-stale-base'
    try:
        make(root, grant, seal_sha=seal_sha, seal_path=seal_path)
        raise AssertionError('S4: stale-base grant was accepted')
    except RuntimeError:
        pass
    detail['r10-grant-with-stale-base'] = 'rejected'
    return detail


def scenario_provision_failure(guard):
    root = WORK / 's5-provision-failure'
    p, _ = make(root, guard, seal_sha=SEAL_SHA, seal_path=SEAL_PATH)
    items = phase_items(root, p)
    p.ensure_stage('provision', p.state_root / 'provision-receipts')
    state = p.recover()
    check(state['balances']['charged'] == 66072 and state['balances']['active_reserved'] == 0,
          'S5: provision charge is not exactly 230 once')
    p.complete_phase('provision', 'FAIL')
    state = p.recover()
    check(state['terminal'] is True, 'S5: failed provision is not terminal')
    events = events_of(p)
    charges = [e for e in events if e['event'] == 'LOAD_CHARGED_BEFORE_ACTIVATION']
    check(len(charges) == 1 and charges[0]['phase_id'] == 'provision' and charges[0]['charged_seconds'] == 230,
          'S5: provision not charged exactly 230 once')
    check(not any(e['event'] in ('GROUP_RESERVED', 'LOAD_CHARGED_BEFORE_ACTIVATION') and e.get('phase_id') != 'provision'
                 for e in events), 'S5: a following stage already started')
    for item in items:
        try:
            p.ensure_phase(item)
            raise AssertionError('S5: stage ' + item['phase_id'] + ' started after provision failure')
        except RuntimeError:
            pass
    p.close_session('provision_failed_once')
    state = p.recover()
    check(state['balances'] == dict(charged=66072, unreserved=8540, protected=10758, C64_reserved=1030, active_reserved=0),
          'S5: final balances after single provision failure differ')
    check(sum(state['balances'][k] for k in fp.INITIAL) == 86400, 'S5: conservation failed after provision failure')
    return {'charged_seconds': 66072, 'provision_charge_events': 1, 'following_stages_started': 0,
            'final_balances': state['balances']}


BASE = None
SEAL_SHA = None
SEAL_PATH = None


def main():
    global BASE, SEAL_SHA, SEAL_PATH, WORK
    WORK = next_work()
    WORK.mkdir(parents=True)
    BASE = REAL.read_bytes()
    check(len(BASE) == ra.BASE_BYTES and hashlib.sha256(BASE).hexdigest() == ra.BASE_SHA,
          'real ledger base is not the authorized 140039-byte prefix')
    real_before = fp.sha(REAL)
    SEAL_PATH, SEAL_SHA, changed = build_seal_fixture()
    guard = build_grant(SEAL_PATH, SEAL_SHA)
    results = {
        'schema': 'routecache-r11-transfer-verification-v1',
        'interpreter': sys.executable,
        'work': str(WORK),
        'fixture_seal': {'path': str(SEAL_PATH), 'sha256': SEAL_SHA,
                         'members': len(json.loads(SEAL_PATH.read_text(encoding='utf8'))['files']),
                         'changed_vs_r10': changed, 'added': []},
        'scenarios': {
            's1_atomic_transfer': scenario_atomic_transfer(guard),
            's2_duplicate_activation': scenario_duplicate_activation(guard),
            's3_crash_recovery': scenario_crash_recovery(guard),
            's4_old_authorization_rejected': scenario_old_authorizations(SEAL_SHA, SEAL_PATH),
            's5_provision_failure_once': scenario_provision_failure(guard),
        },
    }
    check(fp.sha(REAL) == real_before and REAL.read_bytes() == BASE, 'the real ledger changed during verification')
    results['real_ledger'] = {'path': str(REAL), 'bytes': ra.BASE_BYTES, 'sha256_before': real_before,
                              'sha256_after': fp.sha(REAL), 'unchanged': True}
    results['passed'] = True
    out = HERE / 'VERIFY-TRANSFER-R11.json'
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps({'passed': True, 'scenarios': sorted(results['scenarios']), 'evidence': str(out)}))


if __name__ == '__main__':
    main()
