"""Exact22 owned immutable input aliases; prepare retains all originals."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import psutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import owned_build_storage as core
from archive_replace import LockedFile, reject_reparse, save, sha, stat_identity, stream_sha
from admission import LIMITS
from storage_inventory import allocated_file_bytes, frozen_roots, inventory, utc

BASE = Path(__file__).resolve().parents[1]
WORK_NAME = 'owned-matrix-input-dedup-001'
SCOPE = 'exact22_owned_immutable_request_label_aliases_only'
METADATA_CAP = 8 * 1024**2
RESERVE = METADATA_CAP + LIMITS['audit_reserve_bytes'] + LIMITS['finish_reserve_bytes']
# Literal groups: canonical, exact size, frozen SHA, alias roots.
GROUPS = (
 ('requests.jsonl',17141110,'52140fa5d4f63fe08c4b50f1caed05c9c436bae0b05926c5148da381d3a86f25',('round-001/screen','round-002/screen','round-003/screen','round-001/pilot','round-002/pilot','round-003/pilot')),
 ('labels.jsonl',30250863,'f457404f694e76052573705cc493b4710e3e396e10c72ec3db148f7e24678700',('round-001/screen','round-002/screen','round-003/screen','round-001/pilot','round-002/pilot','round-003/pilot')),
 ('diagnostic-connection-001/requests.jsonl',535910,'b7216852deaac3729945fb294cf9ae6ca34850e2322452a71e827500b48915ad',('diagnostic-connection-002',)),
 ('diagnostic-connection-001/labels.jsonl',938970,'1a3ad414baa32c3be282001b29f5eb6bb26b1a4ab64e12eab922d296421443ef',('diagnostic-connection-002',)),
 ('diagnostic-miss-001/requests.jsonl',2136374,'fc0ccf5cf58a861489249da1ffc1bf039845b0974cdbc2661fb42c76dc4d857d',('diagnostic-acquire-001','diagnostic-acquire-002','diagnostic-acquire-003','diagnostic-acquire-004')),
 ('diagnostic-miss-001/labels.jsonl',3759018,'dea46327738c57fdd5688720911a86d479a60f846d4c75453dee9e7461f71ded',('diagnostic-acquire-001','diagnostic-acquire-002','diagnostic-acquire-003','diagnostic-acquire-004')),
)
LINKS=tuple((str(Path(root)/Path(canonical).name),canonical,size,digest)
            for canonical,size,digest,roots in GROUPS for root in roots)
CLOSED_STACKS=('round-001/pilot/native-stack','round-001/screen/native-stack','round-002/pilot/native-stack',
 'round-002/screen/native-stack','round-003/pilot/native-stack','round-003/screen/native-stack',
 'diagnostic-connection-001/native-stack','diagnostic-connection-002/native-stack','diagnostic-miss-001/native-stack',
 'diagnostic-acquire-001/native-stack','diagnostic-acquire-002/native-stack-control2',
 'diagnostic-acquire-003/nc','diagnostic-acquire-003/nt','diagnostic-acquire-004/nc','diagnostic-acquire-004/nt')
SCRIPT='owned-matrix-input-dedup-001/matrix_input_dedup_001.py'
TEST='owned-matrix-input-dedup-001/test_matrix_input_dedup_001.py'
IMPLEMENTATIONS=(SCRIPT,TEST,'binary_dedup_002.py','owned_build_storage.py','archive_replace.py',
 'storage_inventory.py','admission.py','bench.py')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def work_path(base):
    base = Path(base).resolve(strict=True)
    reject_reparse(base)
    fixture_parent = BASE / WORK_NAME / 'fixtures'
    if base != BASE.resolve() and fixture_parent.resolve() not in base.parents:
        raise RuntimeError('Base outside this Goal or explicitly owned fixture root')
    return base / WORK_NAME


def process_witness(paths):
    selected={os.path.normcase(str(Path(p).resolve())) for p in paths}
    matches=[];unavailable=0
    for process in psutil.process_iter(['pid','exe','cmdline']):
        try:
            info=process.info;argv=info.get('cmdline') or []
            native=(any(argv[i]=='-m' and argv[i+1]=='aiperf' for i in range(len(argv)-1))
                    or (argv and Path(argv[0]).name.lower() in ('aiperf','aiperf.exe')))
            if native:matches.append({'pid':info['pid'],'kind':'native_aiperf_active'})
            if not info.get('exe'):unavailable+=1
            elif os.path.normcase(str(Path(info['exe']).resolve())) in selected:matches.append({'pid':info['pid'],'kind':'selected_executable_active'})
        except (psutil.NoSuchProcess,psutil.AccessDenied):unavailable+=1
    if matches:raise RuntimeError('Native AIPerf or selected input executable is active; never stop it: '+str(matches))
    return {'at_utc':utc(),'native_aiperf_matches':matches,'system_process_metadata_unavailable_count':unavailable,
            'limitation':'Native CLI enumeration plus exact registered producer PID/ctime closure and exclusive input handles. No process stopped.'}


def closed_proof(base):
    from archive_replace import original_process_state
    observations=[]
    for name in CLOSED_STACKS:
        path=base/name/'lifecycle.jsonl';reject_reparse(path)
        rows=[json.loads(x) for x in path.read_text(encoding='utf-8').splitlines()]
        starts=[x for x in rows if x.get('event')=='PROCESS_STARTED'];ends=[x for x in rows if x.get('event')=='STACK_CLOSED']
        if not starts or len(ends)!=1 or rows[-1]!=ends[0]:raise RuntimeError('Unique final producer closure is missing')
        states=ends[0].get('process_states',[])
        if len(states)!=len(starts) or {x['pid'] for x in states}!={x['pid'] for x in starts} or any(x.get('state')!='exited' or x.get('stopped') is not True for x in states):raise RuntimeError('Producer closure population mismatch')
        observed=[]
        for x in starts:
            stops=[r for r in rows if r.get('event')=='PROCESS_STOPPED' and (r.get('name'),r.get('pid'),r.get('create_time'))==(x.get('name'),x.get('pid'),x.get('create_time'))]
            if len(stops)!=1 or stops[0].get('exit_code') is None or stops[0].get('surviving_owned_pids') or stops[0].get('unknown_owned_pids'):raise RuntimeError('Producer stop identity incomplete')
            state=original_process_state(x['pid'],x.get('create_time'))
            if state['state'] not in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'):raise RuntimeError('Producer still live or unknown')
            observed.append({'producer':x,'current_original_process_observation':state})
        observations.append({'path':str(path),'sha256':sha(path),'closed_producers':observed})
    return observations


def immutable_bindings(base):
    names=['constraints-audit.json','budget-inheritance.json','load-ledger.jsonl','candidate-budget-interpretation-v2.json','matrix-budget-resource-plan.json']
    roots=sorted({str(Path(x[0]).parent) for x in LINKS}|{str(Path(x[1]).parent) for x in LINKS})
    for root in roots:
        for name in ('protocol.json','checkpoint.json','failure-audit.json','workload-audit.json','independent-pair-review.json'):
            if (base/root/name).is_file():names.append(str(Path(root)/name))
    names.extend(str(Path(x)/'lifecycle.jsonl') for x in CLOSED_STACKS)
    return {str(base/name):sha(base/name) for name in names if (base/name).is_file()}


def verify_immutable(plan, *, include_live_ledger=True):
    for path, digest in plan['protected_sha256'].items():
        if not include_live_ledger and Path(path).name == 'load-ledger.jsonl':
            continue  # Restoration never edits the legitimately advancing ledger.
        if sha(path) != digest:
            raise RuntimeError('Protected provenance changed: ' + path)


def exact_plan(base, plan):
    expected = [(str(base / row[0]), str(base / row[1])) for row in LINKS]
    if plan.get('scope') != SCOPE or plan.get('archives') != []:
        raise RuntimeError('Plan scope mismatch')
    if [(row['source'], row['canonical']) for row in plan['hardlinks']] != expected:
        raise RuntimeError('Plan must contain the exact22 literal input duplicates')
    for name, digest in plan['implementation_sha256'].items():
        if name not in IMPLEMENTATIONS or sha(base / name) != digest:
            raise RuntimeError('Frozen dedup implementation changed')
    if set(plan['implementation_sha256']) != set(IMPLEMENTATIONS):
        raise RuntimeError('Incomplete implementation binding')


def prepare(base=BASE, guard=None):
    base = Path(base).resolve(strict=True)
    guard = guard or core.Guard(base, reserve=RESERVE)
    work = work_path(base)
    if (work/'plan.json').exists() or (work/'preparation-state.json').exists():
        raise FileExistsError('Preparation already attempted; preserve it')
    protected, rows = immutable_bindings(base), []
    closures=closed_proof(base)
    witness = process_witness([base / name for row in LINKS for name in row[:2]])
    identities = set()
    for source_name, canonical_name, expected_size, expected_sha in LINKS:
        source, canonical = base / source_name, base / canonical_name
        expected={'path':str(source),'bytes':expected_size,'sha256':expected_sha}
        row, target = core.file_info(source, expected, guard), core.file_info(canonical, expected, guard)
        source_id = (row['source_stat_before']['device'], row['source_stat_before']['inode'])
        canonical_id = (target['source_stat_before']['device'], target['source_stat_before']['inode'])
        if source_id in identities or source_id == canonical_id or source_id[0] != canonical_id[0]:
            raise RuntimeError('Expected separate unique same-volume duplicates')
        if (row['source_sha256'], row['source_bytes']) != (target['source_sha256'], target['source_bytes']):
            raise RuntimeError('Source/canonical bytes differ')
        allocated, allocation_links = allocated_file_bytes(source)
        if allocation_links != 1:
            raise RuntimeError('Source allocation shows an unknown hardlink')
        identities.add(source_id)
        row.update(canonical=str(canonical), canonical_stat=target['source_stat_before'],
                   allocated_bytes=allocated)
        rows.append(row)
        protected[str(canonical)] = sha(canonical)
    guard()
    whole = inventory(frozen_roots(base / 'constraints-audit.json'))
    if whole['errors']:
        raise RuntimeError('Global inventory incomplete')
    plan = {'schema': 'owned_binary_exact22_dedup_plan_v2', 'at_utc': utc(), 'scope': SCOPE,
            'state': 'prepared_no_originals_replaced', 'hardlinks': rows, 'archives': [],
            'protected_sha256': protected, 'implementation_sha256': {name: sha(base / name) for name in IMPLEMENTATIONS},
            'process_witness': witness, 'closed_proofs':closures, 'full_preparation_reserve_bytes': RESERVE,
            'audit_reserve_bytes': LIMITS['audit_reserve_bytes'], 'finish_reserve_bytes': LIMITS['finish_reserve_bytes'],
            'inventory_before': whole, 'projected_logical_saving_bytes': sum(row['source_bytes'] for row in rows),
            'projected_allocated_saving_bytes': sum(row['allocated_bytes'] for row in rows),
            'projection_not_actual_reclaimed': True, 'ledger_or_limits_changed': False}
    verify_immutable(plan)
    work.mkdir(exist_ok=True)
    save(work / 'restore-map.json', {'schema': 'owned_binary_exact22_restore_map_v2', 'hardlinks': rows, 'archives': []})
    save(work / 'plan.json', plan)
    save(work / 'preparation-state.json', {'state': plan['state'], 'at_utc': utc(), 'plan_sha256': sha(work / 'plan.json'),
        'restore_map_sha256': sha(work / 'restore-map.json'), 'resource_observations': getattr(guard, 'observations', [])})
    return plan


def reviewed_plan(base, review_path):
    work = work_path(base)
    plan, review = read(work / 'plan.json'), read(review_path)
    exact_plan(base, plan)
    if (review.get('accepted') is not True or review.get('scope') != SCOPE
            or review.get('plan_sha256') != sha(work / 'plan.json')
            or review.get('script_sha256') != sha(base / SCRIPT)):
        raise RuntimeError('No independent acceptance of this exact plan and wrapper')
    mapping = read(work / 'restore-map.json')
    if mapping.get('hardlinks') != plan['hardlinks'] or mapping.get('archives') != []:
        raise RuntimeError('Durable restoration mapping differs')
    verify_immutable(plan)
    return plan


def apply(base=BASE, review_path=None, guard=None, checkpoint=lambda stage, row: None):
    base = Path(base).resolve(strict=True)
    guard = guard or core.Guard(base, reserve=RESERVE)
    work = work_path(base)
    review_path = review_path or work / 'independent-review.json'
    plan = reviewed_plan(base, review_path)
    closed_proof(base)
    journal = work / 'apply-state.json'
    if journal.exists():
        raise RuntimeError('Apply already attempted; do not erase partial evidence')
    process_witness([row[key] for row in plan['hardlinks'] for key in ('source', 'canonical')])
    for row in plan['hardlinks']:
        with LockedFile(row['source'], delete=True) as source:
            core.verify_source(row, source, guard)
    state = {'schema': 'owned_binary_exact22_application_v2', 'state': 'mapping_verified_before_removal',
             'started_at_utc': utc(), 'plan_sha256': sha(work / 'plan.json'),
             'restore_map_sha256': sha(work / 'restore-map.json'), 'review_sha256': sha(review_path), 'completed': []}
    save(journal, state)
    try:
        for row in plan['hardlinks']:
            guard()
            with core.canonical_locked(row, state, guard) as canonical:
                if stream_sha(canonical.stream, guard) != (row['source_sha256'], row['source_bytes']):
                    raise RuntimeError('Canonical bytes changed')
                pending = Path(row['source'] + '.owned-build-link.pending')
                with LockedFile(row['source'], delete=True) as source:
                    core.verify_source(row, source, guard)
                    os.link(row['canonical'], pending)
                    if stat_identity(pending)['inode'] != row['canonical_stat']['inode']:
                        raise RuntimeError('Prepared link has wrong FileId')
                    state.update(state='pending_single_source', pending={**row, 'kind': 'hardlink', 'temp_link': str(pending)})
                    save(journal, state)
                    checkpoint('before_delete', row)
                    core.mark_exact_single_source(row, source)
                checkpoint('after_delete_before_link_install', row)
            pending.rename(row['source'])
            checkpoint('after_link_install', row)
            with LockedFile(row['source']) as installed:
                if stream_sha(installed.stream, guard) != (row['source_sha256'], row['source_bytes']):
                    raise RuntimeError('Installed link SHA mismatch')
            state['completed'].append({'kind': 'hardlink', 'source': row['source'], 'canonical': row['canonical']})
            state.pop('pending', None)
            save(journal, state)
        state['state'] = 'complete_exact22_hardlinks'
    except BaseException as error:
        state.update(state='stopped_partial_restore_available', failure=repr(error))
        raise
    finally:
        state['finished_at_utc'] = utc()
        try:
            verify_immutable(plan)
            state['protected_unchanged'] = True
        except Exception as error:
            state.update(state='stopped_protected_change', protected_unchanged=False, protected_error=repr(error))
        save(journal, state)
    if state['state'] != 'complete_exact22_hardlinks':
        raise RuntimeError('Dedup did not complete')
    return state


def restore(base, relative_name, guard=None):
    base = Path(base).resolve(strict=True)
    work = work_path(base)
    plan = read(work / 'plan.json')
    exact_plan(base, plan)
    mapping = read(work / 'restore-map.json')
    if mapping.get('hardlinks') != plan['hardlinks'] or mapping.get('archives') != []:
        raise RuntimeError('Restore map mismatch')
    source = base / relative_name
    rows = [row for row in plan['hardlinks'] if Path(row['source']) == source]
    if len(rows) != 1:
        raise RuntimeError('Restore path outside exact22')
    verify_immutable(plan, include_live_ledger=False)
    row = rows[0]
    guard = guard or core.Guard(base, reserve=RESERVE)
    reject_reparse(source.parent)
    if source.exists():
        if sha(source) != row['source_sha256']:
            raise FileExistsError('Existing original differs; never overwrite')
        core.remove_pending_link(row, guard)
        return {'state': 'already_present_verified', 'source': str(source)}
    with LockedFile(row['canonical']) as canonical:
        if stream_sha(canonical.stream, guard) != (row['source_sha256'], row['source_bytes']):
            raise RuntimeError('Canonical restore bytes differ')
        os.link(row['canonical'], source)
    if sha(source) != row['source_sha256']:
        raise RuntimeError('Restored source hash differs')
    core.remove_pending_link(row, guard)
    return {'state': 'restored_exact_bytes', 'source': str(source)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'apply', 'restore'))
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--source')
    args = parser.parse_args()
    if args.action == 'apply' and not args.execute:
        raise SystemExit('Apply requires new independent review and root authorization --execute')
    with core.bench.dispatch_guard(WORK_NAME + '-' + args.action):
        result = prepare() if args.action == 'prepare' else apply() if args.action == 'apply' else restore(BASE, args.source or '')
    print(json.dumps({'state': result['state'], 'scope': SCOPE, 'work': str(work_path(BASE))}))
