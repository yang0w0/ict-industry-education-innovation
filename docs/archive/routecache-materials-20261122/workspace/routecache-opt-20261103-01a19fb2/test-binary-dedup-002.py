"""Windows-only tiny owned fixtures; never mutates the live four binaries."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import binary_dedup_002 as target


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


@unittest.skipUnless(os.name == 'nt', 'Windows handle semantics required')
class ExactFour(unittest.TestCase):
    def setUp(self):
        fixture_root = Path(target.__file__).parent / 'owned-binary-dedup-fixture-tmp'
        fixture_root.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='case-', dir=fixture_root)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.guard = lambda: None
        self.bytes = {}
        for name in target.IMPLEMENTATIONS:
            shutil.copy2(Path(target.__file__).parent / name, self.base / name)
        for name in target.core.PROTECTED:
            (self.base / name).write_bytes(b'protected-ledger-or-provenance\n')
        dump(self.base / 'constraints-audit.json', {'evidence_inventory': {'roots': [{'root': str(self.base)}]}})
        for name, label in ((target.LINKS[0][1], b'canonical13-'), (target.LINKS[3][1], b'canonical15-')):
            self.binary(name, label * 400)
        for source, canonical, receipt, canonical_receipt in target.LINKS:
            self.binary(source, self.bytes[canonical])
            dump(self.base / receipt, {'binary': self.item(source)})
            dump(self.base / canonical_receipt, {'binary': self.item(canonical)})
        for version in (15, 16):
            dump(self.base / f'round-004/build-receipt-v{version}.json', {'binary': self.item(f'round-004/gateway-cgo0-v{version}.exe')})

    def binary(self, name, body):
        path = self.base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        self.bytes[name] = body

    def item(self, name):
        body = self.bytes[name]
        return {'path': str(self.base / name), 'sha256': hashlib.sha256(body).hexdigest(), 'bytes': len(body)}

    def prepare(self):
        return target.prepare(self.base, self.guard)

    def admit(self):
        work = target.work_path(self.base)
        dump(work / 'independent-review.json', {'accepted': True, 'scope': target.SCOPE,
            'plan_sha256': target.sha(work / 'plan.json'), 'script_sha256': target.sha(self.base / 'binary_dedup_002.py')})

    def originals(self):
        for name, body in self.bytes.items():
            self.assertEqual((self.base / name).read_bytes(), body)

    def test_prepare_is_exact_four_readonly_and_maps_every_original(self):
        plan = self.prepare()
        self.originals()
        self.assertEqual(len(plan['hardlinks']), 4)
        self.assertEqual(plan['archives'], [])
        self.assertEqual(plan['projected_logical_saving_bytes'], sum(len(self.bytes[row[0]]) for row in target.LINKS))
        mapping = target.read(target.work_path(self.base) / 'restore-map.json')
        self.assertEqual(mapping['hardlinks'], plan['hardlinks'])
        self.assertFalse((target.work_path(self.base) / 'apply-state.json').exists())

    def test_missing_or_wrong_scope_review_cannot_remove_originals(self):
        self.prepare()
        with self.assertRaises(FileNotFoundError):
            target.apply(self.base, guard=self.guard)
        self.admit()
        path = target.work_path(self.base) / 'independent-review.json'
        review = target.read(path)
        review['scope'] = 'legacy-exact3-plus4'
        dump(path, review)
        with self.assertRaisesRegex(RuntimeError, 'independent acceptance'):
            target.apply(self.base, guard=self.guard)
        self.originals()

    def test_unknown_source_alias_blocks_preparation(self):
        source = self.base / target.LINKS[0][0]
        os.link(source, self.base / 'unowned-alias.exe')
        with self.assertRaisesRegex(RuntimeError, 'unknown hardlink'):
            self.prepare()
        self.originals()

    def test_actual_windows_apply_preserves_bytes_and_saves_four_allocations(self):
        plan = self.prepare()
        self.admit()
        roots = [self.base / 'round-004', self.base / 'diagnostic-miss-001']
        before = target.inventory(roots)
        result = target.apply(self.base, guard=self.guard)
        self.assertEqual(result['state'], 'complete_exact4_hardlinks')
        after = target.inventory(roots)
        self.assertEqual(before['allocated_bytes'] - after['allocated_bytes'], plan['projected_allocated_saving_bytes'])
        self.assertEqual(before['logical_bytes'] - after['logical_bytes'], plan['projected_logical_saving_bytes'])
        for row in plan['hardlinks']:
            self.assertEqual(target.stat_identity(row['source'])['inode'], target.stat_identity(row['canonical'])['inode'])
        self.originals()

    def test_alias_created_after_callback_cancels_deletion(self):
        plan = self.prepare()
        self.admit()
        source = Path(plan['hardlinks'][0]['source'])
        alias = self.base / 'late-alias.exe'
        original = target.LockedFile.mark_delete
        def race(held):
            if held.path == source and not alias.exists():
                os.link(source, alias)
            return original(held)
        with patch.object(target.LockedFile, 'mark_delete', race):
            with self.assertRaisesRegex(RuntimeError, 'retains an alias'):
                target.apply(self.base, guard=self.guard)
        self.originals()
        self.assertTrue(alias.exists())

    def test_crash_gap_restores_exact_path_without_changing_advanced_ledger(self):
        self.prepare()
        self.admit()
        def crash(stage, row):
            if stage == 'after_delete_before_link_install':
                raise RuntimeError('fixture gap')
        with self.assertRaisesRegex(RuntimeError, 'fixture gap'):
            target.apply(self.base, guard=self.guard, checkpoint=crash)
        name = target.LINKS[0][0]
        self.assertFalse((self.base / name).exists())
        ledger = self.base / 'load-ledger.jsonl'
        ledger.write_bytes(b'legitimate-future-charge\n')
        result = target.restore(self.base, name, self.guard)
        self.assertEqual(result['state'], 'restored_exact_bytes')
        self.assertEqual(ledger.read_bytes(), b'legitimate-future-charge\n')
        self.originals()

    def test_restore_rejects_fifth_path_foreign_bytes_and_tampered_map(self):
        self.prepare()
        with self.assertRaisesRegex(RuntimeError, 'outside exact four'):
            target.restore(self.base, 'unapproved.exe', self.guard)
        source = self.base / target.LINKS[0][0]
        source.write_bytes(b'foreign')
        with self.assertRaises(FileExistsError):
            target.restore(self.base, target.LINKS[0][0], self.guard)
        self.assertEqual(source.read_bytes(), b'foreign')
        mapping_path = target.work_path(self.base) / 'restore-map.json'
        mapping = target.read(mapping_path)
        mapping['hardlinks'] = mapping['hardlinks'][:-1]
        dump(mapping_path, mapping)
        with self.assertRaisesRegex(RuntimeError, 'Restore map mismatch'):
            target.restore(self.base, target.LINKS[1][0], self.guard)


if __name__ == '__main__':
    unittest.main()
