"""Exact probe-001 archive revision: immutable ledger prefix, legal appends only."""
from __future__ import annotations
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path

import bench
import probe_db_archive_001 as old
from archive_replace import LockedFile, save, sha, stream_sha
from admission import LIMITS
from storage_inventory import utc

BASE = Path(__file__).resolve().parent
SCOPE = 'exact_probe001_two_closed_storage_trees_ledger_prefix_revision2'
REVISION_NAME = 'revision-002'
FORMAL_HOLD = 14640
SEED_CHARGED = 22402
LEDGER_CAP = 8*1024**2
IMPLEMENTATIONS = ('probe_db_archive_001_revision2.py', 'test_probe_db_archive_001_revision2.py', *old.IMPLEMENTATIONS)


def revision_path(base):
    return old.work_path(base)/REVISION_NAME


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RuntimeError('Duplicate ledger JSON key')
        result[key] = value
    return result


def integer(value, label, *, positive=False):
    if type(value) is not int or value < (1 if positive else 0):
        raise RuntimeError('Invalid/negative ledger accounting: '+label)
    return value


def ledger_rows(raw):
    if not raw or len(raw) > LEDGER_CAP or not raw.endswith(b'\n'):
        raise RuntimeError('Ledger is empty, oversized, or has an incomplete final line')
    lines = raw.splitlines(keepends=True)
    rows = []
    for line in lines:
        if not line.endswith(b'\n') or not line.strip():
            raise RuntimeError('Incomplete/empty ledger line')
        row = json.loads(line.decode('utf-8'), object_pairs_hook=unique_object)
        if not isinstance(row, dict) or not isinstance(row.get('event'), str):
            raise RuntimeError('Ledger line lacks one unambiguous event')
        rows.append(row)
    return rows


def validate_ledger(raw, prefix, expected_prefix_sha, *, bench_total=None):
    if hashlib.sha256(prefix).hexdigest() != expected_prefix_sha or not raw.startswith(prefix):
        raise RuntimeError('Immutable original ledger prefix was modified, removed or truncated')
    prefix_rows, rows = ledger_rows(prefix), ledger_rows(raw)
    total = SEED_CHARGED
    for index, row in enumerate(rows):
        event = row['event']
        if index == 0:
            if event != 'inheritance_seed' or row.get('inherited_charged_seconds') != SEED_CHARGED:
                raise RuntimeError('Ledger inheritance/reset differs from frozen accounting')
            continue
        if event == 'LOAD_CHARGED_BEFORE_ACTIVATION':
            total += integer(row.get('charged_seconds'), 'charged_seconds', positive=True)
            if integer(row.get('charged_total_seconds'), 'charged_total_seconds') != total:
                raise RuntimeError('Ledger cumulative total decreased or disagrees with positive charges')
        elif event == 'inheritance_seed':
            raise RuntimeError('Ledger reset/second inheritance is forbidden')
        elif index >= len(prefix_rows):
            if event not in ('PHASE_CLOSED', 'DIAGNOSTIC_ANALYSIS_CLOSED'):
                raise RuntimeError('Unknown appended ledger event')
            # Metadata events cannot silently reset accounting ignored by bench.charged().
            for key, value in row.items():
                if any(word in key for word in ('charged', 'budget', 'reserved', 'reservation')):
                    if key != 'charged_total_seconds' or integer(value, key) != total:
                        raise RuntimeError('Appended metadata attempts to alter ledger accounting')
        if total + FORMAL_HOLD > LIMITS['load_limit_seconds']:
            raise RuntimeError('Current load plus preserved formal hold exceeds frozen budget')
    if bench_total is not None and integer(bench_total, 'bench.charged') != total:
        raise RuntimeError('Parsed ledger total disagrees with bench.charged()')
    if total + FORMAL_HOLD > LIMITS['load_limit_seconds']:
        raise RuntimeError('Current load plus formal hold exceeds frozen budget')
    return {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw), 'rows': len(rows),
            'prefix_sha256': expected_prefix_sha, 'prefix_bytes': len(prefix),
            'appended_rows': len(rows)-len(prefix_rows), 'charged_seconds': total,
            'preserved_formal_hold_seconds': FORMAL_HOLD, 'budget_limit_seconds': LIMITS['load_limit_seconds']}


def read_ledger(locked):
    locked.stream.seek(0)
    raw = locked.stream.read(LEDGER_CAP+1)
    if len(raw) > LEDGER_CAP:
        raise RuntimeError('Ledger bound exceeded')
    return raw


def find_original_prefix(raw, digest):
    length, candidate = 0, hashlib.sha256()
    for line in raw.splitlines(keepends=True):
        if not line.endswith(b'\n'):
            raise RuntimeError('Current ledger tail is incomplete')
        candidate.update(line)
        length += len(line)
        if candidate.hexdigest() == digest:
            return raw[:length]
    raise RuntimeError('No complete newline prefix matches original frozen ledger SHA')


def prepare_revision(base=BASE, guard=None):
    base = Path(base).resolve(strict=True)
    guard = guard or old.core.Guard(base, reserve=old.METADATA_CAP+LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes'])
    work, revision = old.work_path(base), revision_path(base)
    if revision.exists():
        raise FileExistsError('Revision exists; retain all previous evidence')
    plan = old.read(work/'plan.json')
    old.exact_plan(base, plan)
    old.verify_protected(plan, live_ledger=False)
    if old.read(work/'restore-map.json') != {'scope': old.SCOPE, 'directories': plan['directories'], 'archives': plan['archives']}:
        raise RuntimeError('Original durable map changed')
    old.verify_tree(plan)
    for row in plan['archives']:
        old.verify_archive(row, guard)
    ledger = base/'load-ledger.jsonl'
    digest = plan['protected_sha256'][str(ledger)]
    with LockedFile(ledger, delete=False) as locked:
        raw = read_ledger(locked)
        prefix = find_original_prefix(raw, digest)
        observation = validate_ledger(raw, prefix, digest, bench_total=bench.charged())
        revision.mkdir()
        with (revision/'ledger-prefix.jsonl').open('xb') as stream:
            stream.write(prefix)
            stream.flush()
            old.os.fsync(stream.fileno())
        binding = {str(base/name): sha(base/name) for name in IMPLEMENTATIONS}
        for name in ('plan.json', 'restore-map.json', 'preparation-state.json', 'phase-resource-forecast.json', 'RESTORE.md'):
            path = work/name
            if path.is_file():
                binding[str(path)] = sha(path)
        rejected = work/'independent-review.json'
        if rejected.is_file():
            binding[str(rejected)] = sha(rejected)
        value = {'schema': 'owned_probe001_ledger_prefix_revision2', 'scope': SCOPE, 'at_utc': utc(),
            'base_plan': str(work/'plan.json'), 'base_plan_sha256': sha(work/'plan.json'),
            'base_script_sha256': sha(base/'probe_db_archive_001.py'),
            'restore_map_sha256': sha(work/'restore-map.json'),
            'ledger': str(ledger), 'prefix': str(revision/'ledger-prefix.jsonl'),
            'prefix_bytes': len(prefix), 'prefix_sha256': digest,
            'immutable_sha256': binding, 'observed_ledger': observation,
            'preserved_formal_hold_seconds': FORMAL_HOLD,
            'archive_count': 38, 'archive_bytes': plan['archive_bytes'],
            'original_probe_stop_preserved': True, 'originals_removed': 0,
            'policy': 'Exact original two DBs/38 files and gzip map unchanged; legal complete append-only ledger entries accepted. Ledger read-lock across application and unchanged full SHA at start/end. No ledger writes or source mutation during revision preparation.'}
        save(revision/'plan-revision.json', value)
        save(revision/'old-plan-invalidation.json', {'at_utc': utc(),
            'base_plan_sha256': value['base_plan_sha256'], 'old_whole_ledger_sha256': digest,
            'current_ledger_observation': observation,
            'old_strict_whole_ledger_gate_valid_now': observation['sha256'] == digest,
            'reason': 'Legal positive append preserves the old byte prefix; whole-file equality can no longer admit the original plan.',
            'old_files_changed': False, 'old_apply_attempted': False})
    save(revision/'preparation-state.json', {'state': 'prepared_no_originals_removed',
        'at_utc': utc(), 'revision_sha256': sha(revision/'plan-revision.json'),
        'script_sha256': sha(base/'probe_db_archive_001_revision2.py'),
        'resource_observations': getattr(guard, 'observations', [])})
    return value


def load_revision(base=BASE, *, review=False):
    base = Path(base).resolve(strict=True)
    work, revision = old.work_path(base), revision_path(base)
    value = old.read(revision/'plan-revision.json')
    if (value.get('scope') != SCOPE or value.get('base_plan') != str(work/'plan.json')
            or value.get('ledger') != str(base/'load-ledger.jsonl')
            or value.get('prefix') != str(revision/'ledger-prefix.jsonl')
            or value.get('preserved_formal_hold_seconds') != FORMAL_HOLD):
        raise RuntimeError('Revision escapes the exact original plan/ledger')
    for path, digest in value['immutable_sha256'].items():
        if sha(path) != digest:
            raise RuntimeError('Immutable revision/base helper/provenance changed: '+path)
    required = {str(base/name) for name in IMPLEMENTATIONS}
    if not required.issubset(value['immutable_sha256']):
        raise RuntimeError('Incomplete revision implementation binding')
    plan = old.read(work/'plan.json')
    old.exact_plan(base, plan)
    if (sha(work/'plan.json') != value['base_plan_sha256']
            or sha(work/'restore-map.json') != value['restore_map_sha256']
            or old.read(work/'restore-map.json') != {'scope': old.SCOPE, 'directories': plan['directories'], 'archives': plan['archives']}):
        raise RuntimeError('Frozen original plan/map changed')
    old.verify_protected(plan, live_ledger=False)
    prefix = (revision/'ledger-prefix.jsonl').read_bytes()
    if (len(prefix) != value['prefix_bytes'] or sha(revision/'ledger-prefix.jsonl') != value['prefix_sha256']
            or value['prefix_sha256'] != plan['protected_sha256'][value['ledger']]):
        raise RuntimeError('Original immutable ledger prefix changed')
    if review:
        accepted = old.read(revision/'independent-review.json')
        if (accepted.get('accepted') is not True or accepted.get('scope') != SCOPE
                or accepted.get('revision_sha256') != sha(revision/'plan-revision.json')
                or accepted.get('script_sha256') != sha(base/'probe_db_archive_001_revision2.py')):
            raise RuntimeError('Fresh independent acceptance of revision/script required')
    return value, plan, prefix


def apply(base=BASE, guard=None, checkpoint=lambda stage, row: None):
    base = Path(base).resolve(strict=True)
    guard = guard or old.core.Guard(base, reserve=old.METADATA_CAP+LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes'])
    revision = revision_path(base)
    value, plan, prefix = load_revision(base, review=True)
    if (revision/'apply-state.json').exists() or (old.work_path(base)/'apply-state.json').exists():
        raise RuntimeError('Application already attempted; retain journal and restore exact members')
    old.closure(base)
    old.verify_tree(plan)
    with LockedFile(value['ledger'], delete=False) as ledger:
        before = validate_ledger(read_ledger(ledger), prefix, value['prefix_sha256'], bench_total=bench.charged())
        state = {'state': 'revision_map_and_append_only_ledger_verified_before_removal', 'at_utc': utc(), 'completed': [],
            'revision_sha256': sha(revision/'plan-revision.json'), 'base_plan_sha256': value['base_plan_sha256'],
            'restore_map_sha256': value['restore_map_sha256'],
            'review_sha256': sha(revision/'independent-review.json'), 'ledger_before': before}
        save(revision/'apply-state.json', state)
        try:
            with ExitStack() as stack:
                handles = [stack.enter_context(LockedFile(r['source'], delete=True)) for r in plan['archives']]
                for row, handle in zip(plan['archives'], handles):
                    old.core.verify_source(row, handle, guard)
                    old.verify_archive(row, guard)
                for row, handle in zip(plan['archives'], handles):
                    guard()
                    old.verify_tree(plan, state['completed'])
                    with LockedFile(row['archive']) as archive:
                        old.core.verify_source(row, handle, guard)
                        old.verify_locked_archive(row, archive, guard)
                        state.update(state='pending_single_source', pending=row['source'])
                        save(revision/'apply-state.json', state)
                        checkpoint('before_delete', row)
                        old.core.mark_exact_single_source(row, handle)
                        handle.stream.close()
                    checkpoint('after_delete', row)
                    if Path(row['source']).exists():
                        raise RuntimeError('Original remains after exclusive delete handle close')
                    state['completed'].append(row['source'])
                    state.pop('pending', None)
                    save(revision/'apply-state.json', state)
            old.verify_tree(plan, state['completed'])
            state['state'] = 'complete_exact_two_storage_trees_archived_revision2'
        except BaseException as error:
            state.update(state='stopped_partial_restore_available', failure=repr(error))
            raise
        finally:
            state['finished_at_utc'] = utc()
            try:
                old.verify_protected(plan, live_ledger=False)
                after = validate_ledger(read_ledger(ledger), prefix, value['prefix_sha256'], bench_total=bench.charged())
                state.update(ledger_after=after, protected_nonledger_unchanged=True,
                             ledger_unchanged_by_archive=before['sha256']==after['sha256'])
                if before != after:
                    raise RuntimeError('Ledger changed during archive operation')
            except BaseException as error:
                state.update(state='stopped_protected_or_ledger_change', protection_error=repr(error))
            save(revision/'apply-state.json', state)
    if state['state'] != 'complete_exact_two_storage_trees_archived_revision2':
        raise RuntimeError('Revision archive did not complete')
    return state


def restore(base, source_name, guard=None):
    value, plan, prefix = load_revision(base)
    revision = revision_path(base)
    journal = revision/'apply-state.json'
    if journal.exists():
        state = old.read(journal)
        if (state['revision_sha256'] != sha(revision/'plan-revision.json')
                or state['base_plan_sha256'] != value['base_plan_sha256']
                or state['restore_map_sha256'] != value['restore_map_sha256']):
            raise RuntimeError('Restoration differs from the durable revision application binding')
    return old.restore(base, source_name, guard)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'review', 'apply', 'restore'))
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--source', help='One exact original source from the unchanged 38-file map')
    args = parser.parse_args()
    if args.action == 'apply' and not args.execute:
        raise SystemExit('Fresh independent review and explicit root --execute required')
    if args.action == 'restore' and not args.source:
        raise SystemExit('Restore requires one exact --source')
    if args.action == 'review':
        value, plan, prefix = load_revision()
        print(json.dumps({'scope': SCOPE, 'revision_sha256': sha(revision_path(BASE)/'plan-revision.json'), 'no_mutation': True}))
    else:
        with bench.dispatch_guard('owned-probe-db-archive-001-revision2-'+args.action):
            result = prepare_revision() if args.action == 'prepare' else apply() if args.action == 'apply' else restore(BASE, args.source)
            print(json.dumps({'state': result.get('state', 'prepared_no_originals_removed'),
                              'scope': SCOPE, 'revision_sha256': sha(revision_path(BASE)/'plan-revision.json')}))
