"""Exact four owned binary duplicates; preparation never replaces live files."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import psutil

import owned_build_storage as core
from archive_replace import LockedFile, reject_reparse, save, sha, stat_identity, stream_sha
from admission import LIMITS
from storage_inventory import allocated_file_bytes, frozen_roots, inventory, utc

BASE = Path(__file__).resolve().parent
WORK_NAME = 'owned-binary-dedup-002'
SCOPE = 'exact4_owned_binary_hardlinks_only'
METADATA_CAP = 8 * 1024**2
RESERVE = METADATA_CAP + LIMITS['audit_reserve_bytes'] + LIMITS['finish_reserve_bytes']
# source, canonical, source receipt, canonical receipt
LINKS = (
    ('round-004/gateway-cgo0-v11.exe', 'round-004/gateway-cgo0-v13.exe',
     'round-004/candidate-v11.json', 'round-004/candidate-v13.json'),
    ('round-004/gateway-cgo0-v12.exe', 'round-004/gateway-cgo0-v13.exe',
     'round-004/candidate-v12.json', 'round-004/candidate-v13.json'),
    ('diagnostic-miss-001/gateway-cgo0-v13-diagnostic.exe', 'round-004/gateway-cgo0-v13.exe',
     'diagnostic-miss-001/diag-build-receipt.json', 'round-004/candidate-v13.json'),
    ('round-004/gateway-cgo0-v16.exe', 'round-004/gateway-cgo0-v15.exe',
     'round-004/candidate-v16.json', 'round-004/candidate-v15.json'),
)
IMPLEMENTATIONS = ('binary_dedup_002.py', 'owned_build_storage.py', 'archive_replace.py',
                   'storage_inventory.py', 'admission.py', 'bench.py')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def work_path(base):
    base = Path(base).resolve(strict=True)
    reject_reparse(base)
    return base / WORK_NAME


def process_witness(paths):
    targets = {os.path.normcase(str(Path(p).resolve())) for p in paths}
    matches, unavailable = [], 0
    for process in psutil.process_iter(['pid', 'name', 'exe']):
        info = process.info
        if not info.get('exe'):
            unavailable += 1
        elif os.path.normcase(str(Path(info['exe']).resolve())) in targets:
            matches.append({key: info[key] for key in ('pid', 'name', 'exe')})
    if matches:
        raise RuntimeError('Selected binary is running; do not stop it: ' + str(matches))
    return {'at_utc': utc(), 'selected_running': matches, 'system_executable_unavailable_count': unavailable,
            'limitation': 'Process enumeration plus exclusive file-handle verification; no process stopped'}


def immutable_bindings(base):
    result = {}
    for relative in (*core.PROTECTED, 'owned-build-storage-001/plan.json',
                     'owned-build-storage-001/restore-map.json', 'owned-build-storage-001/independent-review.json',
                     'round-004/build-receipt-v15.json', 'round-004/build-receipt-v16.json'):
        path = base / relative
        if path.is_file():
            result[str(path)] = sha(path)
    return result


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
        raise RuntimeError('Plan must contain the exact four literal duplicates')
    for name, digest in plan['implementation_sha256'].items():
        if name not in IMPLEMENTATIONS or sha(base / name) != digest:
            raise RuntimeError('Frozen dedup implementation changed')
    if set(plan['implementation_sha256']) != set(IMPLEMENTATIONS):
        raise RuntimeError('Incomplete implementation binding')


def prepare(base=BASE, guard=None):
    base = Path(base).resolve(strict=True)
    guard = guard or core.Guard(base, reserve=RESERVE)
    work = work_path(base)
    if work.exists():
        raise FileExistsError('Preparation already exists; preserve it')
    protected, rows = immutable_bindings(base), []
    witness = process_witness([base / name for row in LINKS for name in row[:2]])
    identities = set()
    for source_name, canonical_name, receipt_name, canonical_receipt in LINKS:
        source, canonical = base / source_name, base / canonical_name
        item, source_binding = core.receipt_binary(base, receipt_name, 'binary', source)
        expected, canonical_binding = core.receipt_binary(base, canonical_receipt, 'binary', canonical)
        row, target = core.file_info(source, item, guard), core.file_info(canonical, expected, guard)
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
                   allocated_bytes=allocated, source_receipt=source_binding, canonical_receipt=canonical_binding)
        rows.append(row)
        protected.update({source_binding['path']: source_binding['sha256'],
                          canonical_binding['path']: canonical_binding['sha256'], str(canonical): sha(canonical)})
    guard()
    whole = inventory(frozen_roots(base / 'constraints-audit.json'))
    if whole['errors']:
        raise RuntimeError('Global inventory incomplete')
    plan = {'schema': 'owned_binary_exact4_dedup_plan_v2', 'at_utc': utc(), 'scope': SCOPE,
            'state': 'prepared_no_originals_replaced', 'hardlinks': rows, 'archives': [],
            'protected_sha256': protected, 'implementation_sha256': {name: sha(base / name) for name in IMPLEMENTATIONS},
            'process_witness': witness, 'full_preparation_reserve_bytes': RESERVE,
            'audit_reserve_bytes': LIMITS['audit_reserve_bytes'], 'finish_reserve_bytes': LIMITS['finish_reserve_bytes'],
            'inventory_before': whole, 'projected_logical_saving_bytes': sum(row['source_bytes'] for row in rows),
            'projected_allocated_saving_bytes': sum(row['allocated_bytes'] for row in rows),
            'projection_not_actual_reclaimed': True, 'ledger_or_limits_changed': False}
    verify_immutable(plan)
    work.mkdir()
    save(work / 'restore-map.json', {'schema': 'owned_binary_exact4_restore_map_v2', 'hardlinks': rows, 'archives': []})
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
            or review.get('script_sha256') != sha(base / 'binary_dedup_002.py')):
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
    journal = work / 'apply-state.json'
    if journal.exists():
        raise RuntimeError('Apply already attempted; do not erase partial evidence')
    process_witness([row[key] for row in plan['hardlinks'] for key in ('source', 'canonical')])
    for row in plan['hardlinks']:
        with LockedFile(row['source'], delete=True) as source:
            core.verify_source(row, source, guard)
    state = {'schema': 'owned_binary_exact4_application_v2', 'state': 'mapping_verified_before_removal',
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
        state['state'] = 'complete_exact4_hardlinks'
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
    if state['state'] != 'complete_exact4_hardlinks':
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
        raise RuntimeError('Restore path outside exact four')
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
    with core.bench.dispatch_guard('owned-binary-dedup-002-' + args.action):
        result = prepare() if args.action == 'prepare' else apply() if args.action == 'apply' else restore(BASE, args.source or '')
    print(json.dumps({'state': result['state'], 'scope': SCOPE, 'work': str(work_path(BASE))}))
