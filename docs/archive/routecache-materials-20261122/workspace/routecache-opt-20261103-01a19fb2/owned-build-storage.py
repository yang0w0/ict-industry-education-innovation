"""Exact owned-build storage recovery. Default is review; prepare never deletes.

apply needs an independently accepted, hash-bound review plus --execute.
Only the seven literal paths below can be replaced; legacy20 manifests are inputs.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import gzip
import hashlib
import json
import os
from pathlib import Path
import time

import bench
from admission import LIMITS
from archive_replace import (LockedFile, reject_reparse, save, sha, stat_identity,
                             stream_sha, verify_archive, verify_locked_archive)
from storage_inventory import Standard, frozen_roots, inventory, resource_observation, utc

BASE = Path(__file__).resolve().parent
WORK_NAME = 'owned-build-storage-001'
MIB = 1024**2
ARCHIVE_CAP = 192 * MIB
FULL_RESERVE = ARCHIVE_CAP + LIMITS['audit_reserve_bytes'] + LIMITS['finish_reserve_bytes']
CHUNK = MIB
# source, canonical, source receipt, source receipt field, canonical receipt
LINKS = (
    ('diagnostic-connection-001/gateway-cgo0-v7-diagnostic.exe', 'round-002/gateway-cgo0-v7.exe',
     'diagnostic-connection-001/diag-build-receipt.json', 'binary', 'round-002/candidate-v7.json'),
    ('diagnostic-connection-002/gateway-cgo0-v7-diagnostic.exe', 'round-002/gateway-cgo0-v7.exe',
     'diagnostic-connection-002/diag-build-receipt.json', 'binary', 'round-002/candidate-v7.json'),
    ('round-003/gateway-cgo0-v10-collector-rebuild.exe', 'round-003/gateway-cgo0-v10.exe',
     'round-003/collector-rebuild-v10.json', 'new_binary', 'round-003/candidate-v10.json'),
)
ARCHIVES = (('round-002', 5), ('round-002', 6), ('round-003', 8), ('round-003', 9))
PROTECTED = ('load-ledger.jsonl', 'archive-authorization.json', 'archive-preparation.json',
             'archive-replacement-map.json', 'archive-replacement.json',
             'archive-ownership-review.json', 'budget-inheritance.json')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def work_path(base):
    base = Path(base).resolve(strict=True)
    reject_reparse(base)
    return base / WORK_NAME


class Guard:
    def __init__(self, base, reserve=FULL_RESERVE):
        self.base, self.reserve = Path(base), reserve
        self.roots = frozen_roots(self.base / 'constraints-audit.json')
        self.last = -float('inf')
        self.observations = []
        self.check(initial=True)

    def check(self, initial=False):
        host = resource_observation(self.base)
        if (host['available_memory_bytes'] < LIMITS['prestart_memory_floor_bytes']
                or host['disk_free_bytes'] < LIMITS['disk_floor_bytes'] + self.reserve):
            raise RuntimeError('Owned-build memory/disk preparation reserve denied')
        if initial or time.monotonic() - self.last >= 5:
            whole = inventory(self.roots)
            self.last = time.monotonic()
            row = {**host, 'gate_bytes': whole['gate_bytes'], 'errors': whole['errors'],
                   'full_preparation_reserve_bytes': self.reserve}
            self.observations.append(row)
            if whole['errors'] or whole['gate_bytes'] + self.reserve >= LIMITS['aggregate_early_bytes']:
                raise RuntimeError('Owned-build aggregate preparation forecast denied')
        if self.reserve >= LIMITS['arm_early_bytes']:
            raise RuntimeError('Owned-build full preparation reserve exceeds per-window early line')

    def __call__(self):
        self.check()


def binding(path):
    return {'path': str(Path(path)), 'sha256': sha(path)}


def receipt_binary(base, receipt_name, field, source):
    path = base / receipt_name
    data = read(path)
    item = data[field]
    if Path(item['path']).resolve() != source.resolve():
        raise RuntimeError('Receipt path is not the exact whitelisted binary')
    return item, binding(path)


def file_info(source, expected, guard, *, single_link=True):
    reject_reparse(source)
    before = stat_identity(source)
    if single_link and before['links'] != 1:
        raise RuntimeError('Replacement source has an unknown hardlink alias')
    with LockedFile(source) as locked:
        digest, size = stream_sha(locked.stream, guard)
        if stat_identity(source) != before:
            raise RuntimeError('Source identity changed during preparation')
    if digest != expected['sha256'] or size != expected.get('bytes', size):
        raise RuntimeError('Source does not match immutable build receipt SHA/bytes')
    return {'source': str(source), 'source_sha256': digest, 'source_bytes': size,
            'source_stat_before': before}


def protected_bindings(base):
    return {str(base / name): sha(base / name) for name in PROTECTED if (base / name).is_file()}


def verify_protected(plan):
    for path, digest in plan['protected_sha256'].items():
        if sha(path) != digest:
            raise RuntimeError('Protected receipt/ledger/canonical/legacy manifest changed: ' + path)


def exact_plan(base, plan):
    expected_links = [(str(base / v[0]), str(base / v[1])) for v in LINKS]
    expected_archives = [str(base / folder / f'gateway-cgo0-v{v}.exe') for folder, v in ARCHIVES]
    if ([(v['source'], v['canonical']) for v in plan['hardlinks']] != expected_links
            or [v['source'] for v in plan['archives']] != expected_archives):
        raise RuntimeError('Plan is not the exact3+4 owned whitelist')
    work = work_path(base)
    for row in plan['archives']:
        expected = work / 'archives' / (str(Path(row['source']).relative_to(base)).replace(os.sep, '__') + '.gz')
        if Path(row['archive']) != expected:
            raise RuntimeError('Archive path outside exact owned preparation')
    for name, digest in plan['implementation_sha256'].items():
        if sha(base / name) != digest:
            raise RuntimeError('Frozen storage implementation changed: ' + name)


def verify_source_identity(row):
    if stat_identity(row['source']) != row['source_stat_before']:
        raise RuntimeError('Whitelisted source stat/identity/links changed')


def verify_source(row, locked, guard):
    verify_source_identity(row)
    locked.stream.seek(0)
    if stream_sha(locked.stream, guard) != (row['source_sha256'], row['source_bytes']):
        raise RuntimeError('Whitelisted source SHA/bytes changed')
    verify_source_identity(row)  # A share0 data handle does not prevent new hardlinks.


def pending_info(locked):
    k = locked.k
    k.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.GetFileInformationByHandleEx.restype = wintypes.BOOL
    info = Standard()
    if not k.GetFileInformationByHandleEx(locked.handle, 1, ctypes.byref(info), ctypes.sizeof(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    return {'links': int(info.links), 'delete_pending': bool(info.delete_pending), 'bytes': int(info.end)}


def mark_exact_single_source(row, locked):
    # This check is deliberately after before_delete callbacks and directly
    # before marking. The postmark check also catches an alias added in between.
    verify_source_identity(row)
    try:
        locked.mark_delete()
        info = pending_info(locked)
        if info != {'links': 0, 'delete_pending': True, 'bytes': row['source_bytes']}:
            raise RuntimeError('Delete-pending source retains an alias or has unconfirmed identity/state')
    except BaseException:
        cancel = ctypes.c_ubyte(0)
        if not locked.k.SetFileInformationByHandle(locked.handle, 4, ctypes.byref(cancel), 1):
            raise RuntimeError('Delete cancellation unconfirmed; stop and retain durable restore mapping')
        raise


def prepare(base=BASE, guard=None):
    base = Path(base).resolve(strict=True)
    guard = guard or Guard(base)
    work = work_path(base)
    if work.exists():
        raise FileExistsError('Preparation root already consumed; retain partial evidence')
    links, archives = [], []
    protected = protected_bindings(base)
    for source_name, canonical_name, receipt_name, field, canonical_receipt in LINKS:
        source, canonical = base / source_name, base / canonical_name
        item, source_binding = receipt_binary(base, receipt_name, field, source)
        canonical_item, canonical_binding = receipt_binary(base, canonical_receipt, 'binary', canonical)
        row = file_info(source, item, guard)
        target = file_info(canonical, canonical_item, guard)
        if row['source_sha256'] != target['source_sha256'] or row['source_bytes'] != target['source_bytes']:
            raise RuntimeError('Hardlink candidate is not byte-identical to canonical')
        if (row['source_stat_before']['device'], row['source_stat_before']['inode']) == (
                target['source_stat_before']['device'], target['source_stat_before']['inode']):
            raise RuntimeError('Source already aliases canonical; no claimed physical saving')
        if row['source_stat_before']['device'] != target['source_stat_before']['device']:
            raise RuntimeError('Hardlink source/canonical are on different volumes')
        row.update(canonical=str(canonical), canonical_stat=target['source_stat_before'])
        links.append(row)
        protected.update({source_binding['path']: source_binding['sha256'],
                          canonical_binding['path']: canonical_binding['sha256'], str(canonical): sha(canonical)})
    for folder, version in ARCHIVES:
        source = base / folder / f'gateway-cgo0-v{version}.exe'
        item, source_binding = receipt_binary(base, f'{folder}/candidate-v{version}.json', 'binary', source)
        rejected_path = base / folder / f'independent-review-v{version}.json'
        if read(rejected_path).get('accepted') is not False:
            raise RuntimeError('Archival binary is not an offline-rejected candidate')
        archives.append(file_info(source, item, guard))
        protected.update({source_binding['path']: source_binding['sha256'], str(rejected_path): sha(rejected_path)})
    guard()
    work.mkdir()
    (work / 'archives').mkdir()
    state = {'schema': 'owned_build_storage_preparation_v1', 'state': 'preparing_no_sources_removed',
             'at_utc': utc(), 'archive_bytes_cap': ARCHIVE_CAP, 'full_reserve_bytes': FULL_RESERVE,
             'audit_reserve_bytes': LIMITS['audit_reserve_bytes'],
             'finish_reserve_bytes': LIMITS['finish_reserve_bytes'], 'completed_archives': []}
    save(work / 'preparation-state.json', state)
    try:
        for row in archives:
            name = str(Path(row['source']).relative_to(base)).replace(os.sep, '__') + '.gz'
            destination = work / 'archives' / name
            temp = destination.with_suffix(destination.suffix + '.building')
            with LockedFile(row['source']) as locked, temp.open('xb') as raw:
                verify_source(row, locked, guard)
                locked.stream.seek(0)
                with gzip.GzipFile(filename='', mode='wb', fileobj=raw, compresslevel=6, mtime=0) as encoded:
                    while chunk := locked.stream.read(CHUNK):
                        guard()
                        encoded.write(chunk)
                raw.flush()
                os.fsync(raw.fileno())
            row.update(archive=str(temp), archive_sha256=sha(temp), archive_bytes=temp.stat().st_size)
            verify_archive(row, guard)  # Complete CRC/decompressed SHA/length, not a sample.
            temp.rename(destination)  # Windows no-clobber rename within the owned directory.
            row['archive'] = str(destination)
            state['completed_archives'].append(dict(row))
            save(work / 'preparation-state.json', state)
            if sum(v['archive_bytes'] for v in state['completed_archives']) > ARCHIVE_CAP:
                raise RuntimeError('Prepared archive byte cap exceeded')
        plan = {'schema': 'owned_build_exact3_hardlink4_archive_v1', 'at_utc': utc(),
            'scope': 'Current Goal-owned builds only; no legacy originals, source, limits or ledgers modified',
            'state': 'prepared_no_originals_removed', 'hardlinks': links, 'archives': archives,
            'protected_sha256': protected, 'implementation_sha256': {
                name: sha(base / name) for name in ('owned_build_storage.py', 'archive_replace.py', 'storage_inventory.py')},
            'full_preparation_reserve_bytes': FULL_RESERVE, 'archive_new_bytes_cap': ARCHIVE_CAP,
            'hardlink_physical_saving_bytes': sum(v['source_bytes'] for v in links),
            'archive_net_logical_saving_bytes': sum(v['source_bytes'] - v['archive_bytes'] for v in archives),
            'restore_policy': 'Exact whitelist source path; never overwrite an existing file. Canonical bytes remain immutable. Full archive CRC/SHA/bytes on restore.',
            'journal_policy': 'Mapping fsynced before deletion; each pending source fsynced by atomic journal replace. Hardlink replacement as a whole is not atomic; an interruption gap is restored from canonical.',
            'next_screen_admission': 'Requires fresh global max(logical,allocated) after actual application, all preparation/archive/journal bytes, audit+finish and next binary; no forecast/limit edits'}
        exact_plan(base, plan)
        verify_protected(plan)
        save(work / 'restore-map.json', {'schema': 'owned_build_restore_map_v1', 'hardlinks': links, 'archives': archives})
        save(work / 'plan.json', plan)
        state.update(state='prepared_no_originals_removed', plan_sha256=sha(work / 'plan.json'))
        return plan
    except BaseException as error:
        state.update(state='stopped_preparation_sources_retained', failure=repr(error))
        raise
    finally:
        state['finished_at_utc'] = utc()
        if hasattr(guard, 'observations'):
            state['resource_observations'] = guard.observations
        save(work / 'preparation-state.json', state)


def reviewed_plan(base, review_path):
    work = work_path(base)
    plan = read(work / 'plan.json')
    exact_plan(base, plan)
    review = read(review_path)
    if (review.get('accepted') is not True or review.get('plan_sha256') != sha(work / 'plan.json')
            or review.get('script_sha256') != sha(base / 'owned_build_storage.py')
            or review.get('scope') != 'exact3_hardlinks4_archives_only'):
        raise RuntimeError('Independent review does not admit the exact frozen plan/script')
    verify_protected(plan)
    mapping = read(work / 'restore-map.json')
    if mapping.get('hardlinks') != plan['hardlinks'] or mapping.get('archives') != plan['archives']:
        raise RuntimeError('Durable restore mapping differs from reviewed plan')
    return plan


def canonical_locked(row, state, guard):
    target = Path(row['canonical'])
    expected = dict(row['canonical_stat'])
    expected['links'] += sum(v['kind'] == 'hardlink' and v['canonical'] == row['canonical'] for v in state['completed'])
    if stat_identity(target) != expected:
        raise RuntimeError('Canonical identity/link count changed or unknown alias exists')
    for done in state['completed']:
        if done['kind'] == 'hardlink' and done['canonical'] == row['canonical']:
            value = stat_identity(done['source'])
            if (value['device'], value['inode']) != (expected['device'], expected['inode']):
                raise RuntimeError('A committed canonical alias changed identity')
    return LockedFile(target)


def apply(base=BASE, review_path=None, guard=None, checkpoint=lambda stage, row: None):
    base = Path(base).resolve(strict=True)
    work = work_path(base)
    guard = guard or Guard(base)
    plan = reviewed_plan(base, review_path or work / 'independent-review.json')
    journal = work / 'apply-state.json'
    if journal.exists():
        raise RuntimeError('Apply already attempted; retain state and use exact restore after failure')
    # All7 preflight before any source can be removed.
    for row in (*plan['hardlinks'], *plan['archives']):
        with LockedFile(row['source'], delete=True) as locked:
            verify_source(row, locked, guard)
        if 'archive' in row:
            verify_archive(row, guard)
    state = {'schema': 'owned_build_storage_application_v1', 'state': 'mapping_verified_before_any_removal',
             'started_at_utc': utc(), 'plan_sha256': sha(work / 'plan.json'),
             'restore_map_sha256': sha(work / 'restore-map.json'),
             'review_sha256': sha(review_path or work / 'independent-review.json'), 'completed': []}
    save(journal, state)
    try:
        for row in plan['hardlinks']:
            guard()
            with canonical_locked(row, state, guard) as canonical:
                if stream_sha(canonical.stream, guard) != (row['source_sha256'], row['source_bytes']):
                    raise RuntimeError('Canonical bytes changed')
                pending = Path(row['source'] + '.owned-build-link.pending')
                with LockedFile(row['source'], delete=True) as source:
                    verify_source(row, source, guard)
                    os.link(row['canonical'], pending)  # No new data copy; fails if pending name exists.
                    if stat_identity(pending)['inode'] != row['canonical_stat']['inode']:
                        raise RuntimeError('Prepared hardlink has wrong FileId')
                    state.update(state='pending_single_source', pending={**row, 'kind': 'hardlink', 'temp_link': str(pending)})
                    save(journal, state)
                    checkpoint('before_delete', row)
                    mark_exact_single_source(row, source)
                checkpoint('after_delete_before_link_install', row)
            # Windows denies renaming any alias while its file has a read
            # handle without FILE_SHARE_DELETE. Release that canonical read
            # handle only after the original delete is closed; pending still
            # names the verified data. The durable map covers this gap.
            pending.rename(row['source'])  # No-clobber on Windows; original absent.
            checkpoint('after_link_install', row)
            with LockedFile(row['source']) as installed:
                if stream_sha(installed.stream, guard) != (row['source_sha256'], row['source_bytes']):
                    raise RuntimeError('Installed hardlink SHA mismatch')
            state['completed'].append({'kind': 'hardlink', 'source': row['source'], 'canonical': row['canonical']})
            state.pop('pending', None)
            save(journal, state)
        for row in plan['archives']:
            guard()
            with LockedFile(row['archive']) as archive, LockedFile(row['source'], delete=True) as source:
                verify_source(row, source, guard)
                verify_locked_archive(row, archive, guard)
                state.update(state='pending_single_source', pending={**row, 'kind': 'archive'})
                save(journal, state)
                checkpoint('before_delete', row)
                mark_exact_single_source(row, source)
            checkpoint('after_archive_delete', row)
            if Path(row['source']).exists():
                raise RuntimeError('Original still exists after exclusive delete-handle close')
            state['completed'].append({'kind': 'archive', 'source': row['source'], 'archive': row['archive']})
            state.pop('pending', None)
            save(journal, state)
        state['state'] = 'complete_exact3_hardlinks4_archives'
    except BaseException as error:
        state.update(state='stopped_partial_restore_available', failure=repr(error))
        raise
    finally:
        state['finished_at_utc'] = utc()
        try:
            verify_protected(plan)
            state['protected_unchanged'] = True
        except Exception as error:
            state.update(state='stopped_protected_change', protected_unchanged=False, protected_error=repr(error))
        save(journal, state)
    if state['state'] != 'complete_exact3_hardlinks4_archives':
        raise RuntimeError('Owned-build replacement did not complete')
    return state


def restore(base, source_name, guard=None):
    """Exclusive original-name creation only; can recover a journaled hardlink gap."""
    base = Path(base).resolve(strict=True)
    work = work_path(base)
    plan = read(work / 'plan.json')
    exact_plan(base, plan)
    mapping_path = work / 'restore-map.json'
    mapping = read(mapping_path)
    if mapping.get('hardlinks') != plan['hardlinks'] or mapping.get('archives') != plan['archives']:
        raise RuntimeError('Restore map differs from prepared plan')
    if (work / 'apply-state.json').is_file():
        applied = read(work / 'apply-state.json')
        if (applied.get('plan_sha256') != sha(work / 'plan.json')
                or applied.get('restore_map_sha256') != sha(mapping_path)):
            raise RuntimeError('Restore plan/map differs from durable application binding')
    verify_protected(plan)
    source = base / source_name
    rows = [row for row in (*plan['hardlinks'], *plan['archives']) if Path(row['source']) == source]
    if len(rows) != 1:
        raise RuntimeError('Restore source outside exact7 whitelist')
    row = rows[0]
    guard = guard or Guard(base, reserve=row['source_bytes'] + LIMITS['audit_reserve_bytes'] + LIMITS['finish_reserve_bytes'])
    if source.exists():
        if sha(source) != row['source_sha256']:
            raise FileExistsError('Existing original path has different bytes; never overwrite')
        remove_pending_link(row, guard)
        return {'state': 'already_present_verified', 'source': str(source)}
    reject_reparse(source.parent)
    record = {'state': 'pending_exact_restore', 'source': str(source), 'at_utc': utc()}
    journal = work / ('restore-' + source_name.replace('/', '__') + '.json')
    save(journal, record)
    try:
        if 'canonical' in row:
            with LockedFile(row['canonical']) as canonical:
                if stream_sha(canonical.stream, guard) != (row['source_sha256'], row['source_bytes']):
                    raise RuntimeError('Canonical restore SHA mismatch')
                os.link(row['canonical'], source)  # Atomic, fails rather than overwriting a raced-in file.
        else:
            temp = source.with_name(source.name + '.owned-build-restore.pending')
            with LockedFile(row['archive']) as archive:
                verify_locked_archive(row, archive, guard)
                archive.stream.seek(0)
                size, digest = 0, hashlib.sha256()
                with temp.open('xb') as target, gzip.GzipFile(fileobj=archive.stream, mode='rb') as decoded:
                    while chunk := decoded.read(CHUNK):
                        guard()
                        size += len(chunk)
                        if size > row['source_bytes']:
                            raise RuntimeError('Restored bytes exceed frozen source bound')
                        target.write(chunk)
                        digest.update(chunk)
                    target.flush()
                    os.fsync(target.fileno())
                if (digest.hexdigest(), size) != (row['source_sha256'], row['source_bytes']):
                    raise RuntimeError('Full restored SHA/bytes mismatch')
                os.link(temp, source)  # Atomic original-name create, never os.replace existing source.
                with LockedFile(temp, delete=True) as owned_temp:
                    owned_temp.mark_delete()
        if sha(source) != row['source_sha256']:
            raise RuntimeError('Installed restored source SHA mismatch')
        remove_pending_link(row, guard)
        record['state'] = 'restored_exact_bytes'
        return record
    except BaseException as error:
        record.update(state='stopped_restore_partial_retained', failure=repr(error))
        raise
    finally:
        save(journal, record)


def remove_pending_link(row, guard):
    if 'canonical' not in row:
        return
    pending = Path(row['source'] + '.owned-build-link.pending')
    if not pending.exists():
        return
    target = stat_identity(row['canonical'])
    info = stat_identity(pending)
    if (target['device'], target['inode']) != (info['device'], info['inode']):
        raise RuntimeError('Pending helper is not the declared canonical alias; retain it')
    with LockedFile(pending, delete=True) as owned:
        if stream_sha(owned.stream, guard) != (row['source_sha256'], row['source_bytes']):
            raise RuntimeError('Pending helper bytes changed; retain it')
        owned.mark_delete()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('review', 'prepare', 'apply', 'restore'), default='review', nargs='?')
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--source', help='One literal whitelisted relative original path for restore')
    args = parser.parse_args()
    if args.action == 'review':
        print(json.dumps({'scope': 'exact3_hardlinks4_archives_only', 'preparation_reserve_bytes': FULL_RESERVE,
                          'hardlinks': LINKS, 'archives': ARCHIVES, 'no_mutation': True}))
    elif args.action == 'apply' and not args.execute:
        raise SystemExit('Apply requires independent review and explicit --execute')
    else:
        with bench.dispatch_guard('owned-build-storage-' + args.action):
            result = prepare() if args.action == 'prepare' else apply() if args.action == 'apply' else restore(BASE, args.source or '')
        print(json.dumps({'state': result['state'], 'work': str(work_path(BASE))}))
