"""Apply only the separately approved exact manifest; import never mutates."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import os
import sys
import psutil

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TASK = HERE.parent
BASE = TASK.parent
sys.path.insert(0, str(BASE))
import bench
from storage_inventory import inventory, utc

PRIMITIVE = BASE/'dg22-cache-c30-followup-20261105/storage/apply-proposal.py'
PRIMITIVE_SHA = '2fe3f6ca94550047753251eccba723a9479611b2b8f71a4e5508405bc3cdf7d7'


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    path = Path(path)
    pending = path.with_name(path.name+'.tmp')
    with pending.open('w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(pending, path)


def groups_of(plan):
    groups = plan.get('groups')
    if groups is None:
        groups = [plan]
    if not isinstance(groups, list) or not groups:
        raise ValueError('No exact groups')
    return [(group['canonical'], [row['target'] for row in group['replacements']]) for group in groups]


def validate_authorization(proposal, authorization):
    proposal, authorization = Path(proposal).resolve(), Path(authorization).resolve()
    if proposal.parent != HERE or authorization.parent != HERE:
        raise ValueError('Only current prepare manifests are allowed')
    plan, auth = read(proposal), read(authorization)
    groups = groups_of(plan)
    canonicals = [canonical['path'] for canonical, _ in groups]
    targets = [row['path'] for _, rows in groups for row in rows]
    normalized_canonicals = [Path(path).resolve() for path in canonicals]
    normalized_targets = [Path(path).resolve() for path in targets]
    rows_all = [row for canonical, rows in groups for row in [canonical, *rows]]
    if (len(targets) != 29 or len(groups) != 2 or plan.get('exact_target_count') != 29
        or plan.get('exact_targets') != targets
        or len(normalized_targets) != len(set(normalized_targets))
        or len(normalized_canonicals) != len(set(normalized_canonicals))
        or set(normalized_targets) & set(normalized_canonicals)
        or len({tuple(row['physical_id']) for row in rows_all}) != len(rows_all)):
        raise ValueError('Invalid exact paths')
    if (auth.get('explicit_user_approved') is not True or
        auth.get('proposal_sha256') != sha(proposal) or
        auth.get('script_sha256') != sha(__file__) or
        auth.get('canonical_paths') != canonicals or
        auth.get('authorized_targets') != targets):
        raise ValueError('Exact current user authorization is missing')
    if sha(PRIMITIVE) != PRIMITIVE_SHA:
        raise ValueError('Previously tested atomic primitive changed')
    permitted = {Path(r['root']).resolve() for r in read(HERE/'initial-resources.json')['inventory']['roots']}
    for canonical, rows in groups:
        if not rows:
            raise ValueError('Empty group')
        for row in [canonical, *rows]:
            path = Path(row['path'])
            root = Path(row['root']).resolve()
            if (not path.is_absolute() or root not in permitted or not path.resolve().is_relative_to(root)
                or row['links'] != 1 or row['physical_id'][0] != canonical['physical_id'][0]
                or row['sha256'] != canonical['sha256'] or row['logical_bytes'] != canonical['logical_bytes']):
                raise ValueError('Manifest identity/root/group mismatch')
    return plan, groups


def execute(proposal, authorization):
    _, groups = validate_authorization(proposal, authorization)
    spec = importlib.util.spec_from_file_location('_retained_atomic_no_write_replace', PRIMITIVE)
    primitive = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(primitive)
    # Closure checks append evidence. Keep every new receipt in this task.
    primitive.HERE = HERE
    roots = [Path(r['root']) for r in read(HERE/'initial-resources.json')['inventory']['roots']]
    journal = HERE/'storage-apply-journal.json'
    if journal.exists():
        raise RuntimeError('An attempt already exists; retain it and use exact recovery')
    preserved = {str(BASE/'load-ledger.jsonl'): sha(BASE/'load-ledger.jsonl'),
                 str(proposal): sha(proposal), str(PRIMITIVE): PRIMITIVE_SHA,
                 str(TASK/'retained-baseline.json'): sha(TASK/'retained-baseline.json')}
    for path, value in read(TASK/'retained-baseline.json')['files'].items():
        preserved[path] = value['sha256']
    if not all(sha(path)==expected for path, expected in preserved.items()):
        raise RuntimeError('Frozen baseline already differs; no target mutation')
    with bench.dispatch_guard('DG22_parser_pair_exact_approved_storage_v1'):
        owner_path = BASE/'dispatch-owner.json'
        owner = read(owner_path)
        if owner.get('pid') != os.getpid() or owner.get('state') != 'active':
            raise RuntimeError('Root dispatch ownership mismatch')
        owner['create_time'] = psutil.Process().create_time()
        save(owner_path, owner)
        before = inventory(roots)
        reserve = (2+112+64)*1024**2
        if (before['errors'] or max(before['logical_bytes'], before['allocated_bytes'])+reserve >= 24*1024**3
            or psutil.virtual_memory().available < int(7.5*1024**3)
            or psutil.disk_usage(BASE.anchor).free < 32*1024**3+reserve):
            raise RuntimeError('Storage-operation resource admission denied')
        for canonical, rows in groups:
            for row in [canonical, *rows]:
                primitive.verify_closure(row)
                with primitive.old.LockedFile(row['path'], delete=True) as locked:
                    primitive.verify_handle(locked, row, 1)
        state = {'schema':'approved_exact_groups_atomic_application_v1', 'at_utc':utc(),
                 'state':'all_exact_closures_hashes_exclusive_prechecks_passed',
                 'proposal_sha256':sha(proposal), 'authorization_sha256':sha(authorization),
                 'root_owner':owner, 'inventory_before':before,
                 'protected_sha256':preserved, 'completed':[]}
        save(journal, state)
        try:
            ordinal = 0
            for canonical, rows in groups:
                with primitive.CanonicalHandle(canonical['path'], delete=True) as kept:
                    primitive.verify_handle(kept, canonical, 1)
                    for index, row in enumerate(rows, 1):
                        ordinal += 1
                        primitive.guard()
                        if psutil.virtual_memory().available < int(7.5*1024**3):
                            raise RuntimeError('Storage runtime7.5GiB floor denied')
                        primitive.verify_closure(row)
                        pending = Path(row['path']+f'.dg22-pair-{ordinal:02d}.pending')
                        def durable(value):
                            state.update(state=value['phase'], pending=value)
                            save(journal, state)
                        done = primitive.replace_one(kept, canonical, row, pending, index, durable)
                        state['completed'].append(done)
                        state.pop('pending', None)
                        state['state'] = 'exact_target_verified'
                        save(journal, state)
            for canonical, rows in groups:
                for row in [canonical, *rows]:
                    if sha(row['path']) != row['sha256']:
                        raise RuntimeError('Post-application content mismatch')
            after = inventory(roots)
            if after['errors']:
                raise RuntimeError('Final inventory contains errors')
            state.update(state='complete_exact_approved_storage', inventory_after=after,
                         allocated_net_saving_bytes=before['allocated_bytes']-after['allocated_bytes'],
                         forecast_bytes=538*1024**2,
                         headroom_after_forecast_bytes=24*1024**3-max(after['logical_bytes'],after['allocated_bytes'])-538*1024**2)
        except BaseException as error:
            state.update(state='stopped_partial_keep_recovery_manifest', failure=repr(error))
            raise
        finally:
            state['protected_unchanged'] = all(sha(path)==expected for path, expected in preserved.items())
            state['finished_at_utc'] = utc()
            if not state['protected_unchanged']:
                state['state'] = 'stopped_protected_source_changed'
            save(journal, state)
        print(json.dumps({key:state[key] for key in ('state','allocated_net_saving_bytes','headroom_after_forecast_bytes','protected_unchanged')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--proposal', type=Path, required=True)
    parser.add_argument('--authorization', type=Path)
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps({'read_only':True,'proposal_sha256':sha(args.proposal),
                          'targets':sum(len(rows) for _, rows in groups_of(read(args.proposal)))}))
    elif args.authorization is None:
        raise ValueError('Explicit exact user authorization is required')
    else:
        execute(args.proposal.resolve(), args.authorization.resolve())
