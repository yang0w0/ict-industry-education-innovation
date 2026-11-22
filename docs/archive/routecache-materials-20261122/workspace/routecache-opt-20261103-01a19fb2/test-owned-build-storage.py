"""Actual Windows handles and hardlinks, only in temporary owned fixtures."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import owned_build_storage as target
from storage_inventory import allocated_file_bytes, inventory


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


@unittest.skipUnless(os.name == 'nt', 'Windows exclusive handles are mandatory')
class OwnedBuildStorage(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='owned-build-storage-fixture-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.guard = lambda: None
        for name in ('owned_build_storage.py', 'archive_replace.py', 'storage_inventory.py'):
            shutil.copyfile(Path(target.__file__).with_name(name), self.base / name)
        self.bytes = {}

        def binary(name, body):
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            self.bytes[name] = body
            return {'path': str(path), 'sha256': hashlib.sha256(body).hexdigest(), 'bytes': len(body)}

        for version, folder in ((7, 'round-002'), (10, 'round-003')):
            name = f'{folder}/gateway-cgo0-v{version}.exe'
            item = binary(name, (f'canonical-{version}-' * 2048).encode())
            dump(self.base / folder / f'candidate-v{version}.json', {'binary': item})
        for source, canonical, receipt, field, _ in target.LINKS:
            item = binary(source, self.bytes[canonical])
            dump(self.base / receipt, {field: item})
        for folder, version in target.ARCHIVES:
            item = binary(f'{folder}/gateway-cgo0-v{version}.exe', (f'rejected-{version}-' * 2048).encode())
            dump(self.base / folder / f'candidate-v{version}.json', {'binary': item})
            dump(self.base / folder / f'independent-review-v{version}.json', {'accepted': False})
        for name in target.PROTECTED:
            (self.base / name).write_bytes(b'protected-original-ledger-or-manifest\n')
        self.protected = {name: (self.base / name).read_bytes() for name in target.PROTECTED}

    def prepare(self):
        return target.prepare(self.base, self.guard)

    def admit(self):
        work = target.work_path(self.base)
        dump(work / 'independent-review.json', {'accepted': True, 'scope': 'exact3_hardlinks4_archives_only',
             'plan_sha256': target.sha(work / 'plan.json'), 'script_sha256': target.sha(self.base / 'owned_build_storage.py')})

    def assert_originals(self):
        for name, body in self.bytes.items():
            self.assertEqual((self.base / name).read_bytes(), body, name)
        for name, body in self.protected.items():
            self.assertEqual((self.base / name).read_bytes(), body, name)

    def test_prepare_retains_exact7_and_verifies_complete_lossless_archives(self):
        plan = self.prepare()
        self.assertEqual(len(plan['hardlinks']), 3)
        self.assertEqual(len(plan['archives']), 4)
        self.assertEqual(target.FULL_RESERVE, 368 * 1024**2)
        self.assert_originals()
        for row in plan['archives']:
            with gzip.open(row['archive'], 'rb') as decoded:
                body = decoded.read()
            self.assertEqual(hashlib.sha256(body).hexdigest(), row['source_sha256'])
            self.assertEqual(len(body), row['source_bytes'])
        self.assertTrue((target.work_path(self.base) / 'restore-map.json').is_file())

    def test_missing_review_refuses_without_removal(self):
        self.prepare()
        with self.assertRaises(FileNotFoundError):
            target.apply(self.base, guard=self.guard)
        self.assert_originals()

    def test_corrupt_final_archive_rejects_entire_preflight(self):
        plan = self.prepare()
        self.admit()
        with Path(plan['archives'][-1]['archive']).open('ab') as handle:
            handle.write(b'corrupt')
        with self.assertRaises(RuntimeError):
            target.apply(self.base, guard=self.guard)
        self.assert_originals()

    def test_unknown_source_hardlink_refuses_preparation(self):
        first = self.base / target.LINKS[0][0]
        os.link(first, first.with_name('unapproved-alias.exe'))
        with self.assertRaisesRegex(RuntimeError, 'unknown hardlink'):
            self.prepare()
        self.assert_originals()

    def test_alias_added_during_source_hash_is_rejected_after_hash(self):
        plan = self.prepare()
        row = plan['hardlinks'][0]
        alias = self.base / 'outside-inventory-alias.bin'
        created = False

        def race():
            nonlocal created
            if not created:
                os.link(row['source'], alias)
                created = True

        with target.LockedFile(row['source'], delete=True) as held:
            with self.assertRaisesRegex(RuntimeError, 'identity/links changed'):
                target.verify_source(row, held, race)
        self.assert_originals()
        self.assertTrue(alias.exists())

    def test_late_alias_after_callback_refuses_hardlink_and_archive_deletion(self):
        for archive_branch in (False, True):
            with self.subTest(archive_branch=archive_branch):
                # A distinct fixture is required because attempted applies are
                # durable and deliberately never silently retried.
                case = OwnedBuildStorage(methodName='runTest')
                case.setUp()
                try:
                    case.prepare()
                    case.admit()
                    alias = case.base / 'outside-inventory-alias.bin'

                    def race(stage, row):
                        if stage == 'before_delete' and ('archive' in row) == archive_branch and not alias.exists():
                            os.link(row['source'], alias)

                    with self.assertRaisesRegex(RuntimeError, 'identity/links changed'):
                        target.apply(case.base, guard=case.guard, checkpoint=race)
                    case.assert_originals()
                    self.assertTrue(alias.exists())
                    state = target.read(target.work_path(case.base) / 'apply-state.json')
                    self.assertEqual(state['state'], 'stopped_partial_restore_available')
                finally:
                    case.doCleanups()

    def test_alias_between_final_check_and_mark_is_detected_and_delete_cancelled(self):
        plan = self.prepare()
        self.admit()
        victim = Path(plan['hardlinks'][0]['source'])
        alias = self.base / 'last-instant-alias.bin'
        original = target.LockedFile.mark_delete

        def race(held):
            if held.path == victim and not alias.exists():
                os.link(victim, alias)
            return original(held)

        with patch.object(target.LockedFile, 'mark_delete', race):
            with self.assertRaisesRegex(RuntimeError, 'retains an alias'):
                target.apply(self.base, guard=self.guard)
        self.assert_originals()
        self.assertTrue(alias.exists())

    def test_marked_single_source_reports_zero_links_and_blocks_new_path_alias(self):
        plan = self.prepare()
        row = plan['hardlinks'][0]
        with target.LockedFile(row['source'], delete=True) as held:
            target.mark_exact_single_source(row, held)
            self.assertEqual(target.pending_info(held), {
                'links': 0, 'delete_pending': True, 'bytes': row['source_bytes']})
            with self.assertRaises(PermissionError):
                os.link(row['source'], self.base / 'postmark-alias.bin')
        self.assertFalse(Path(row['source']).exists())

    def test_open_reader_blocks_exclusive_delete_before_any_mutation(self):
        plan = self.prepare()
        self.admit()
        with Path(plan['archives'][-1]['source']).open('rb'):
            with self.assertRaises(OSError):
                target.apply(self.base, guard=self.guard)
        self.assert_originals()

    def test_exact_apply_fileids_and_inventory_show_physical_savings_then_restore(self):
        plan = self.prepare()
        self.admit()
        roots = [self.base / name for name in ('round-002', 'round-003', 'diagnostic-connection-001', 'diagnostic-connection-002')]
        before = inventory(roots)
        allocated = sum(allocated_file_bytes(row['source'])[0] for row in (*plan['hardlinks'], *plan['archives']))
        result = target.apply(self.base, guard=self.guard)
        self.assertEqual(result['state'], 'complete_exact3_hardlinks4_archives')
        after = inventory(roots)
        self.assertEqual(before['errors'] + after['errors'], [])
        self.assertEqual(before['allocated_bytes'] - after['allocated_bytes'], allocated)
        for row in plan['hardlinks']:
            self.assertEqual(Path(row['source']).stat().st_ino, Path(row['canonical']).stat().st_ino)
        for row in plan['archives']:
            self.assertFalse(Path(row['source']).exists())
            result = target.restore(self.base, str(Path(row['source']).relative_to(self.base)).replace(os.sep, '/'), self.guard)
            self.assertEqual(result['state'], 'restored_exact_bytes')
        self.assert_originals()

    def test_crash_after_delete_hardlink_gap_recovers_from_canonical(self):
        self.prepare()
        self.admit()

        def crash(stage, row):
            if stage == 'after_delete_before_link_install':
                raise RuntimeError('fixture crash between exact deletion and link install')

        with self.assertRaisesRegex(RuntimeError, 'fixture crash'):
            target.apply(self.base, guard=self.guard, checkpoint=crash)
        name = target.LINKS[0][0]
        self.assertFalse((self.base / name).exists())
        state = target.read(target.work_path(self.base) / 'apply-state.json')
        self.assertEqual(state['pending']['source'], str(self.base / name))
        target.restore(self.base, name, self.guard)
        self.assert_originals()
        self.assertFalse(Path(str(self.base / name) + '.owned-build-link.pending').exists())

    def test_before_delete_crash_retains_original_and_can_remove_own_pending_link(self):
        self.prepare()
        self.admit()
        with self.assertRaises(RuntimeError):
            target.apply(self.base, guard=self.guard, checkpoint=lambda stage, row: (_ for _ in ()).throw(RuntimeError('fixture crash')))
        self.assert_originals()
        target.restore(self.base, target.LINKS[0][0], self.guard)
        self.assert_originals()

    def test_crash_after_archive_delete_restores_exact_original_bytes(self):
        plan = self.prepare()
        self.admit()

        def crash(stage, row):
            if stage == 'after_archive_delete':
                raise RuntimeError('fixture crash after exact archive-source deletion')

        with self.assertRaisesRegex(RuntimeError, 'fixture crash'):
            target.apply(self.base, guard=self.guard, checkpoint=crash)
        row = plan['archives'][0]
        self.assertFalse(Path(row['source']).exists())
        name = str(Path(row['source']).relative_to(self.base)).replace(os.sep, '/')
        target.restore(self.base, name, self.guard)
        self.assert_originals()

    def test_changed_restore_map_refuses_without_overwrite(self):
        self.prepare()
        path = target.work_path(self.base) / 'restore-map.json'
        value = target.read(path)
        value['archives'][0]['source_sha256'] = '0' * 64
        dump(path, value)
        with self.assertRaisesRegex(RuntimeError, 'Restore map differs'):
            target.restore(self.base, target.LINKS[0][0], self.guard)
        self.assert_originals()

    def test_restore_never_overwrites_foreign_bytes_or_accepts_eighth_path(self):
        self.prepare()
        name = target.LINKS[0][0]
        (self.base / name).write_bytes(b'external-different-content')
        with self.assertRaises(FileExistsError):
            target.restore(self.base, name, self.guard)
        self.assertEqual((self.base / name).read_bytes(), b'external-different-content')
        with self.assertRaisesRegex(RuntimeError, 'outside exact7'):
            target.restore(self.base, 'unapproved.exe', self.guard)


if __name__ == '__main__':
    unittest.main()
