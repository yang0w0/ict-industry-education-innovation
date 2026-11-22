"""Lossless, exact two closed probe-001 storage trees; prepare retains originals."""
from __future__ import annotations
import argparse
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
from ruamel.yaml import YAML

import bench
import owned_build_storage as core
from archive_replace import (LockedFile, original_process_state, reject_reparse,
                             save, sha, stat_identity, stream_sha, verify_archive,
                             verify_locked_archive)
from admission import LIMITS
from storage_inventory import allocated_file_bytes, frozen_roots, inventory, utc

BASE = Path(__file__).resolve().parent
PROBE = 'qdrant-func-probe-0001'
CASES = ('native-stack-control2', 'nc')
ROOTS = tuple(f'{PROBE}/{name}/dependencies/qdrant-storage' for name in CASES)
COUNTS = (9, 29)
WORK_NAME = 'owned-probe-db-archive-001'
SCOPE = 'exact_probe001_two_closed_storage_trees_only'
MIB = 1024**2
ARCHIVE_CAP, METADATA_CAP = 80*MIB, 8*MIB
RESERVE = ARCHIVE_CAP + METADATA_CAP + LIMITS['audit_reserve_bytes'] + LIMITS['finish_reserve_bytes']
IMPLEMENTATIONS = ('probe_db_archive_001.py', 'owned_build_storage.py', 'archive_replace.py',
                   'storage_inventory.py', 'admission.py', 'bench.py')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def work_path(base):
    base = Path(base).resolve(strict=True)
    reject_reparse(base)
    return base / WORK_NAME


def tree(root):
    """Do not follow a junction, symlink, special file, or unknown hardlink."""
    reject_reparse(root)
    dirs, files = [], []
    pending = [Path(root)]
    while pending:
        folder = pending.pop()
        dirs.append(str(folder))
        for item in sorted(folder.iterdir()):
            reject_reparse(item)
            mode = item.stat(follow_symlinks=False).st_mode
            if stat.S_ISDIR(mode):
                pending.append(item)
            elif stat.S_ISREG(mode):
                files.append(str(item))
            else:
                raise RuntimeError('Nonregular storage member is not authorized')
    return {'directories': sorted(dirs), 'files': sorted(files)}


def closure(base):
    observations = []
    for case, relative in zip(CASES, ROOTS):
        folder = base / PROBE / case
        config_path, receipt_path = folder/'dependencies/qdrant.yaml', folder/'case-result.json'
        config = YAML(typ='safe').load(config_path.read_text(encoding='utf-8'))
        receipt = read(receipt_path)
        source = base / relative
        if (config['storage']['storage_path'] != str(source) or receipt.get('storage_path') != str(source)
                or receipt.get('case') != case or receipt.get('closed') is not True
                or receipt.get('config', {}).get('path') != str(config_path)
                or receipt.get('config', {}).get('sha256') != sha(config_path)):
            raise RuntimeError('Frozen config/closure does not identify the exact closed storage tree')
        producers = receipt.get('processes', [])
        if (len(producers) != 1 or producers[0].get('name') != 'qdrant'
                or producers[0].get('stopped') is not True
                or (receipt.get('pid'), receipt.get('create_time')) !=
                   (producers[0].get('pid'), producers[0].get('create_time'))):
            raise RuntimeError('Exact original Qdrant instance closure is incomplete')
        process = original_process_state(receipt['pid'], receipt['create_time'])
        if process['state'] not in ('original_exited', 'pid_absent_original_exited', 'pid_reused_original_exited'):
            raise RuntimeError('Original Qdrant process may still be active or is unknown')
        observations.append({'case': case, 'source_root': str(source),
            'receipt_sha256': sha(receipt_path), 'config_sha256': sha(config_path),
            'original_process': producers[0], 'current_original_process_observation': process})
    return observations


def protected_bindings(base):
    selected = [base / name for name in ROOTS]
    result = {}
    # Keep every original non-DB probe byte, including the resource-stop evidence.
    for value in tree(base / PROBE)['files']:
        path = Path(value)
        if not any(root in path.parents for root in selected):
            result[value] = sha(path)
    for relative in ('load-ledger.jsonl', 'budget-inheritance.json', 'constraints-audit.json',
                     'archive-replacement.json', 'archive-replacement-map.json',
                     'owned-build-storage-001/plan.json', 'owned-binary-dedup-002/plan.json'):
        path = base / relative
        if path.is_file():
            result[str(path)] = sha(path)
    return result


def verify_protected(plan, *, live_ledger=True):
    for path, digest in plan['protected_sha256'].items():
        if not live_ledger and Path(path).name == 'load-ledger.jsonl':
            continue
        if sha(path) != digest:
            raise RuntimeError('Protected original probe evidence/provenance changed: ' + path)


def exact_plan(base, plan):
    if (plan.get('scope') != SCOPE or plan.get('source_roots') != [str(base/r) for r in ROOTS]
            or len(plan.get('archives', [])) != sum(COUNTS)
            or set(plan.get('implementation_sha256', {})) != set(IMPLEMENTATIONS)):
        raise RuntimeError('Plan is outside the exact two storage trees / 38 files')
    for name, digest in plan['implementation_sha256'].items():
        if sha(base / name) != digest:
            raise RuntimeError('Frozen archive implementation changed')
    work, seen, counts = work_path(base), set(), [0, 0]
    for index, row in enumerate(plan['archives']):
        root_index, member = row['root_index'], row['member']
        pure = PurePosixPath(member)
        if (root_index not in (0, 1) or not member or pure.is_absolute()
                or '\\' in member or ':' in member or any(p in ('', '.', '..') for p in member.split('/'))):
            raise RuntimeError('Unsafe archive member/traversal')
        source = base / ROOTS[root_index] / Path(*pure.parts)
        if (row['source'] != str(source) or row['source'] in seen
                or row['archive'] != str(work/'archives'/f'{index:03d}.gz')):
            raise RuntimeError('Archive path/map is outside the exact prepared whitelist')
        seen.add(row['source'])
        counts[root_index] += 1
    if tuple(counts) != COUNTS or sum(r['source_bytes'] for r in plan['archives']) > ARCHIVE_CAP:
        raise RuntimeError('Unexpected source population/resource bound')
    expected_dirs = {str(base / relative) for relative in ROOTS}
    for row in plan['archives']:
        root = Path(plan['source_roots'][row['root_index']])
        expected_dirs.update(str(p) for p in Path(row['source']).parents if p == root or root in p.parents)
    directories = plan['directories']
    if (directories != sorted(set(directories)) or not expected_dirs.issubset(directories)
            or any(not Path(p).is_absolute() or '..' in Path(p).parts
                   or not any(Path(p) == base/r or base/r in Path(p).parents for r in ROOTS) for p in directories)):
        raise RuntimeError('Directory restore map escapes exact trees or omits original parents')


def verify_tree(plan, removed=()):
    removed = set(removed)
    actual = [tree(Path(root)) for root in plan['source_roots']]
    if (sorted(p for t in actual for p in t['files']) != sorted(r['source'] for r in plan['archives'] if r['source'] not in removed)
            or sorted(p for t in actual for p in t['directories']) != plan['directories']):
        raise RuntimeError('Storage member/directory set changed; preserve unexpected data')
    for row in plan['archives']:
        if row['source'] not in removed:
            core.verify_source_identity(row)


def prepare(base=BASE, guard=None):
    base = Path(base).resolve(strict=True)
    guard = guard or core.Guard(base, reserve=RESERVE)
    work = work_path(base)
    if work.exists():
        raise FileExistsError('Preparation exists; retain all partial evidence')
    observations, protected = closure(base), protected_bindings(base)
    trees = [tree(base/name) for name in ROOTS]
    if tuple(len(t['files']) for t in trees) != COUNTS:
        raise RuntimeError('Expected exact original 9+29 storage members')
    rows = []
    for root_index, snapshot in enumerate(trees):
        closed_receipt = read(base/PROBE/CASES[root_index]/'case-result.json')
        closed_files = {r['path']: r for r in closed_receipt.get('file_manifest', [])
                        if base/ROOTS[root_index] in Path(r['path']).parents}
        if set(closed_files) != set(snapshot['files']):
            raise RuntimeError('Closed original file manifest does not cover the exact storage tree')
        for source in snapshot['files']:
            identity = stat_identity(source)
            allocated, links = allocated_file_bytes(source)
            if identity['links'] != 1 or links != 1:
                raise RuntimeError('Unknown hardlink alias in source storage')
            if identity['bytes'] != closed_files[source]['bytes']:
                raise RuntimeError('Storage length differs from original closure manifest')
            rows.append({'source': source, 'root_index': root_index,
                'member': Path(source).relative_to(base/ROOTS[root_index]).as_posix(),
                'source_stat_before': identity, 'source_bytes': identity['bytes'],
                'source_allocated_bytes': allocated, 'source_close_sha256': closed_files[source]['sha256']})
    if sum(row['source_bytes'] for row in rows) > ARCHIVE_CAP:
        raise RuntimeError('Source decoded bytes exceed frozen preparation resource bound')
    work.mkdir()
    (work/'archives').mkdir()
    state = {'state': 'preparing_originals_retained', 'at_utc': utc(), 'completed_archives': []}
    save(work/'preparation-state.json', state)
    try:
        # All original data handles remain exclusive across the full snapshot.
        with ExitStack() as stack:
            handles = [stack.enter_context(LockedFile(row['source'], delete=True)) for row in rows]
            for index, (row, locked) in enumerate(zip(rows, handles)):
                core.verify_source_identity(row)
                row['source_sha256'], size = stream_sha(locked.stream, guard)
                if size != row['source_bytes'] or row['source_sha256'] != row['source_close_sha256']:
                    raise RuntimeError('Source SHA/length differs from original closure manifest')
                archive = work/'archives'/f'{index:03d}.gz'
                building = archive.with_suffix('.gz.building')
                locked.stream.seek(0)
                with building.open('xb') as raw:
                    with gzip.GzipFile(filename='', mode='wb', fileobj=raw, compresslevel=6, mtime=0) as encoded:
                        while chunk := locked.stream.read(MIB):
                            guard()
                            encoded.write(chunk)
                            if raw.tell() + sum(r['archive_bytes'] for r in state['completed_archives']) > ARCHIVE_CAP:
                                raise RuntimeError('Archive cap reached; retain sources/partial archives')
                    raw.flush()
                    os.fsync(raw.fileno())
                row.update(archive=str(building), archive_sha256=sha(building), archive_bytes=building.stat().st_size)
                verify_archive(row, guard)  # Full gzip CRC, decoded length and decoded SHA.
                core.verify_source(row, locked, guard)
                building.rename(archive)
                row['archive'] = str(archive)
                state['completed_archives'].append(dict(row))
                save(work/'preparation-state.json', state)
            plan = {'schema': 'owned_probe_db_lossless_files_v1', 'scope': SCOPE,
                'at_utc': utc(), 'source_roots': [str(base/r) for r in ROOTS],
                'directories': sorted(p for t in trees for p in t['directories']), 'archives': rows,
                'closure_observations': observations, 'protected_sha256': protected,
                'implementation_sha256': {n: sha(base/n) for n in IMPLEMENTATIONS},
                'source_logical_bytes': sum(r['source_bytes'] for r in rows),
                'source_allocated_bytes': sum(r['source_allocated_bytes'] for r in rows),
                'archive_bytes': sum(r['archive_bytes'] for r in rows),
                'archive_cap_bytes': ARCHIVE_CAP, 'metadata_cap_bytes': METADATA_CAP,
                'full_preparation_reserve_bytes': RESERVE,
                'policy': 'Only individually listed storage data files; retain all directories and non-DB evidence. Durable map before any deletion, exact exclusive late-alias guard; restore bytes without overwriting existing data.',
                'original_probe_stop_preserved': True, 'load_budget_added_seconds': 0}
            exact_plan(base, plan)
            verify_tree(plan)
            verify_protected(plan)
            save(work/'restore-map.json', {'scope': SCOPE, 'directories': plan['directories'], 'archives': rows})
            save(work/'plan.json', plan)
        state.update(state='prepared_no_originals_removed', plan_sha256=sha(work/'plan.json'),
                     restore_map_sha256=sha(work/'restore-map.json'))
        return plan
    except BaseException as error:
        state.update(state='stopped_preparation_originals_retained', failure=repr(error))
        raise
    finally:
        state['finished_at_utc'] = utc()
        state['resource_observations'] = getattr(guard, 'observations', [])
        save(work/'preparation-state.json', state)


def load_plan(base, *, live_ledger=True):
    work = work_path(base)
    plan = read(work/'plan.json')
    exact_plan(base, plan)
    if read(work/'restore-map.json') != {'scope': SCOPE, 'directories': plan['directories'], 'archives': plan['archives']}:
        raise RuntimeError('Durable restore map differs from exact plan')
    if (work/'apply-state.json').exists():
        state = read(work/'apply-state.json')
        if (state['plan_sha256'] != sha(work/'plan.json') or state['restore_map_sha256'] != sha(work/'restore-map.json')):
            raise RuntimeError('Application-bound plan/map changed')
    verify_protected(plan, live_ledger=live_ledger)
    return plan


def reviewed_plan(base, review_path):
    plan, work = load_plan(base), work_path(base)
    review = read(review_path)
    if (review.get('accepted') is not True or review.get('scope') != SCOPE
            or review.get('plan_sha256') != sha(work/'plan.json')
            or review.get('script_sha256') != sha(base/'probe_db_archive_001.py')):
        raise RuntimeError('Fresh independent acceptance of exact plan/script required')
    return plan


def apply(base=BASE, review_path=None, guard=None, checkpoint=lambda stage, row: None):
    base = Path(base).resolve(strict=True)
    work = work_path(base)
    guard = guard or core.Guard(base, reserve=METADATA_CAP+LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes'])
    review_path = review_path or work/'independent-review.json'
    plan = reviewed_plan(base, review_path)
    closure(base)
    if (work/'apply-state.json').exists():
        raise RuntimeError('Apply attempted already; retain journal and restore exact members')
    verify_tree(plan)
    state = {'state': 'map_verified_before_any_removal', 'at_utc': utc(), 'completed': [],
        'plan_sha256': sha(work/'plan.json'), 'restore_map_sha256': sha(work/'restore-map.json'),
        'review_sha256': sha(review_path)}
    save(work/'apply-state.json', state)
    try:
        with ExitStack() as stack:
            handles = [stack.enter_context(LockedFile(r['source'], delete=True)) for r in plan['archives']]
            # Complete preflight before the first deletion.
            for row, handle in zip(plan['archives'], handles):
                core.verify_source(row, handle, guard)
                verify_archive(row, guard)
            for row, handle in zip(plan['archives'], handles):
                guard()
                verify_tree(plan, state['completed'])
                with LockedFile(row['archive']) as archive:
                    core.verify_source(row, handle, guard)
                    verify_locked_archive(row, archive, guard)
                    state.update(state='pending_single_source', pending=row['source'])
                    save(work/'apply-state.json', state)
                    checkpoint('before_delete', row)
                    core.mark_exact_single_source(row, handle)
                    handle.stream.close()  # Commit only this already-journaled exact member.
                checkpoint('after_delete', row)
                if Path(row['source']).exists():
                    raise RuntimeError('Source remains after exclusive delete handle closed')
                state['completed'].append(row['source'])
                state.pop('pending', None)
                save(work/'apply-state.json', state)
        verify_tree(plan, state['completed'])
        state['state'] = 'complete_exact_two_storage_trees_archived'
    except BaseException as error:
        state.update(state='stopped_partial_restore_available', failure=repr(error))
        raise
    finally:
        try:
            verify_protected(plan)
            state['protected_unchanged'] = True
        except Exception as error:
            state.update(state='stopped_protected_change', protected_unchanged=False, protected_error=repr(error))
        state['finished_at_utc'] = utc()
        save(work/'apply-state.json', state)
    if state['state'] != 'complete_exact_two_storage_trees_archived':
        raise RuntimeError('Archive replacement did not complete')
    return state


def restore(base, source_name, guard=None):
    base = Path(base).resolve(strict=True)
    plan = load_plan(base, live_ledger=False)
    source = base / source_name
    matches = [r for r in plan['archives'] if Path(r['source']) == source]
    if len(matches) != 1:
        raise RuntimeError('Restore source outside exact frozen 38-file whitelist')
    row = matches[0]
    guard = guard or core.Guard(base, reserve=row['source_bytes']+METADATA_CAP+LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes'])
    reject_reparse(source.parent)  # All original directories are intentionally retained.
    if source.exists():
        reject_reparse(source)
        if (sha(source), source.stat().st_size) != (row['source_sha256'], row['source_bytes']):
            raise FileExistsError('Existing source differs; never overwrite')
        return {'state': 'already_present_verified', 'source': str(source)}
    pending = source.with_name(source.name+'.probe-db-restore.pending')
    record = {'state': 'pending_exact_restore', 'source': str(source), 'at_utc': utc()}
    journal = work_path(base)/f"restore-{plan['archives'].index(row):03d}.json"
    save(journal, record)
    try:
        with LockedFile(row['archive']) as archive:
            verify_locked_archive(row, archive, guard)
            archive.stream.seek(0)
            digest, size = hashlib.sha256(), 0
            with pending.open('xb') as target, gzip.GzipFile(fileobj=archive.stream, mode='rb') as decoded:
                while chunk := decoded.read(MIB):
                    guard()
                    size += len(chunk)
                    if size > row['source_bytes']:
                        raise RuntimeError('Restore exceeds frozen decoded bound')
                    target.write(chunk)
                    digest.update(chunk)
                target.flush()
                os.fsync(target.fileno())
            if (digest.hexdigest(), size) != (row['source_sha256'], row['source_bytes']):
                raise RuntimeError('Restored full SHA/length mismatch; retain pending bytes')
            os.link(pending, source)  # Atomic original-name create, never overwrite.
            with LockedFile(pending, delete=True) as owned:
                owned.mark_delete()  # Removes only this tool-owned verified helper alias.
        if (sha(source), source.stat().st_size) != (row['source_sha256'], row['source_bytes']):
            raise RuntimeError('Installed restored source mismatch')
        record['state'] = 'restored_exact_bytes'
        return record
    except BaseException as error:
        record.update(state='stopped_restore_partial_retained', failure=repr(error))
        raise
    finally:
        save(journal, record)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('review', 'prepare', 'apply', 'restore'), nargs='?', default='review')
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--source', help='One exact base-relative source from the frozen restore map')
    args = parser.parse_args()
    if args.action == 'review':
        print(json.dumps({'scope': SCOPE, 'source_roots': ROOTS, 'files': sum(COUNTS), 'reserve_bytes': RESERVE, 'no_mutation': True}))
    elif args.action == 'apply' and not args.execute:
        raise SystemExit('Independent acceptance and explicit root execute authorization required')
    elif args.action == 'restore' and not args.source:
        raise SystemExit('One exact --source is required')
    else:
        with bench.dispatch_guard('owned-probe-db-archive-001-'+args.action):
            result = prepare() if args.action == 'prepare' else apply() if args.action == 'apply' else restore(BASE, args.source)
            print(json.dumps({'state': result.get('state', 'prepared_no_originals_removed'),
                              'source_logical_bytes': result.get('source_logical_bytes'),
                              'archive_bytes': result.get('archive_bytes')}, ensure_ascii=True))
