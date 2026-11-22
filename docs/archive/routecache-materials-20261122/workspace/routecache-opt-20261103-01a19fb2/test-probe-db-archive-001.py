"""Real Windows file/handle fixtures; no Qdrant or native business workload."""
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from ruamel.yaml import YAML

import probe_db_archive_001 as target


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


@unittest.skipUnless(os.name == 'nt', 'Actual Windows exclusive/deletion handles required')
class ProbeDatabaseArchive(unittest.TestCase):
    def setUp(self):
        fixture_parent = Path(target.__file__).parent/'owned-probe-db-fixture-tmp'
        fixture_parent.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix='fixture-', dir=fixture_parent)
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.guard = lambda: None
        self.process = patch.object(target, 'original_process_state', return_value={'state': 'pid_absent_original_exited'})
        self.process.start()
        self.addCleanup(self.process.stop)
        for name in target.IMPLEMENTATIONS:
            shutil.copyfile(Path(target.__file__).with_name(name), self.base/name)
        self.originals = {}
        for root_index, (case, relative, count) in enumerate(zip(target.CASES, target.ROOTS, target.COUNTS)):
            root = self.base/relative
            (root/'empty-original-directory').mkdir(parents=True)
            for i in range(count):
                source = root/'nested'/f'member-{i:02d}.bin'
                body = b'' if i == 0 else (f'{root_index}-{i}-original-db-bytes'.encode()*4096)
                source.parent.mkdir(exist_ok=True)
                source.write_bytes(body)
                self.originals[str(source)] = body
            config = self.base/target.PROBE/case/'dependencies/qdrant.yaml'
            with config.open('w', encoding='utf-8') as out:
                YAML().dump({'storage': {'storage_path': str(root)}}, out)
            process = {'name': 'qdrant', 'pid': 999999, 'create_time': 1, 'stopped': True}
            dump(config.parent.parent/'case-result.json', {'case': case, 'storage_path': str(root),
                 'closed': True, 'pid': process['pid'], 'create_time': process['create_time'],
                 'processes': [process], 'config': {'path': str(config), 'sha256': target.sha(config)},
                 'file_manifest': [{'path': p, 'sha256': target.sha(p), 'bytes': len(b)}
                                   for p, b in self.originals.items() if root in Path(p).parents]})
            (config.parent.parent/'create.response.body').write_bytes(b'original HTTP response remains')
        (self.base/'load-ledger.jsonl').write_bytes(b'original ledger\n')
        (self.base/'constraints-audit.json').write_bytes(b'original limits and old stop\n')

    def prepare(self):
        return target.prepare(self.base, self.guard)

    def review(self):
        work = target.work_path(self.base)
        dump(work/'independent-review.json', {'accepted': True, 'scope': target.SCOPE,
             'script_sha256': target.sha(self.base/'probe_db_archive_001.py'),
             'plan_sha256': target.sha(work/'plan.json')})

    def assert_originals(self):
        for source, body in self.originals.items():
            self.assertEqual(Path(source).read_bytes(), body, source)

    def test_prepare_exact38_full_decoded_sha_lengths_retains_originals_and_empty_directories(self):
        plan = self.prepare()
        self.assertEqual(len(plan['archives']), 38)
        self.assertEqual(plan['source_logical_bytes'], sum(map(len, self.originals.values())))
        self.assert_originals()
        for row in plan['archives']:
            target.verify_archive(row, self.guard)
        self.assertTrue(all(Path(p).exists() for p in plan['directories']))
        self.assertIn('empty-original-directory', '\n'.join(plan['directories']))
        self.assertEqual(target.read(target.work_path(self.base)/'preparation-state.json')['state'], 'prepared_no_originals_removed')

    def test_missing_review_and_wrong_scope_fail_before_any_deletion(self):
        self.prepare()
        with self.assertRaises(FileNotFoundError):
            target.apply(self.base, guard=self.guard)
        self.review()
        review = target.work_path(self.base)/'independent-review.json'
        data = target.read(review)
        data['scope'] = 'different-scope'
        dump(review, data)
        with self.assertRaises(RuntimeError):
            target.apply(self.base, guard=self.guard)
        self.assert_originals()

    def test_real_apply_restore_all38_retains_external_evidence_and_original_directories(self):
        plan = self.prepare()
        external = {p: Path(p).read_bytes() for p in plan['protected_sha256']}
        self.review()
        result = target.apply(self.base, guard=self.guard)
        self.assertEqual(result['state'], 'complete_exact_two_storage_trees_archived')
        self.assertEqual(len(result['completed']), 38)
        self.assertTrue(all(not Path(p).exists() for p in self.originals))
        self.assertTrue(all(Path(p).is_dir() for p in plan['directories']))
        for source in self.originals:
            target.restore(self.base, str(Path(source).relative_to(self.base)), self.guard)
        self.assert_originals()
        self.assertEqual({p: Path(p).read_bytes() for p in external}, external)

    def test_late_hardlink_created_inside_mark_cancels_delete_and_preserves_all_data(self):
        self.prepare()
        self.review()
        original_mark = target.LockedFile.mark_delete
        fired = []
        def late_alias(handle):
            if not fired:
                alias = self.base/'late-alias.bin'
                os.link(handle.path, alias)
                fired.append(alias)
            original_mark(handle)
        with patch.object(target.LockedFile, 'mark_delete', late_alias):
            with self.assertRaisesRegex(RuntimeError, 'alias|identity'):
                target.apply(self.base, guard=self.guard)
        self.assert_originals()
        self.assertTrue(fired[0].exists())
        self.assertEqual(target.read(target.work_path(self.base)/'apply-state.json')['state'], 'stopped_partial_restore_available')

    def test_corrupt_archive_blocks_without_deletion(self):
        plan = self.prepare()
        self.review()
        archive = Path(plan['archives'][0]['archive'])
        body = archive.read_bytes()
        archive.write_bytes(body+b'tamper')
        with self.assertRaisesRegex(RuntimeError, 'Archive SHA'):
            target.apply(self.base, guard=self.guard)
        self.assert_originals()

    def test_existing_writer_handle_refuses_prepare_and_retains_failed_receipt(self):
        first = Path(next(iter(self.originals)))
        with target.LockedFile(first):
            with self.assertRaises(OSError):
                self.prepare()
        self.assert_originals()
        # A separate preparation root is required after the retained failed attempt.
        partial = target.work_path(self.base)
        self.assertEqual(target.read(partial/'preparation-state.json')['state'], 'stopped_preparation_originals_retained')

    def test_unknown_hardlink_refuses_prepare_before_any_archive_or_deletion(self):
        first = Path(next(iter(self.originals)))
        os.link(first, self.base/'unknown-alias.bin')
        with self.assertRaisesRegex(RuntimeError, 'Unknown hardlink'):
            self.prepare()
        self.assertFalse(target.work_path(self.base).exists())
        self.assert_originals()

    def test_frozen_member_and_directory_traversal_refused(self):
        plan = self.prepare()
        bad = copy.deepcopy(plan)
        bad['archives'][0]['member'] = '../create.response.body'
        with self.assertRaisesRegex(RuntimeError, 'traversal'):
            target.exact_plan(self.base, bad)
        bad = copy.deepcopy(plan)
        bad['directories'].append(str(self.base/'outside'))
        bad['directories'].sort()
        with self.assertRaisesRegex(RuntimeError, 'Directory'):
            target.exact_plan(self.base, bad)
        source = Path(plan['archives'][0]['source'])
        source.with_name('unlisted.bin').write_bytes(b'keep unknown')
        self.review()
        with self.assertRaisesRegex(RuntimeError, 'member/directory'):
            target.apply(self.base, guard=self.guard)
        self.assert_originals()

    def test_crash_after_deletion_restore_exact_bytes_and_advanced_ledger_without_overwrite(self):
        plan = self.prepare()
        self.review()
        def crash(stage, row):
            if stage == 'after_delete':
                raise RuntimeError('fixture crash after committed single file')
        with self.assertRaisesRegex(RuntimeError, 'fixture crash'):
            target.apply(self.base, guard=self.guard, checkpoint=crash)
        first = Path(plan['archives'][0]['source'])
        self.assertFalse(first.exists())
        ledger = self.base/'load-ledger.jsonl'
        ledger.write_bytes(b'legitimate advanced ledger; preserve\n')
        relative = str(first.relative_to(self.base))
        target.restore(self.base, relative, self.guard)
        self.assert_originals()
        self.assertEqual(ledger.read_bytes(), b'legitimate advanced ledger; preserve\n')
        with self.assertRaisesRegex(RuntimeError, 'whitelist'):
            target.restore(self.base, '../outside', self.guard)
        first.write_bytes(b'different existing bytes')
        with self.assertRaises(FileExistsError):
            target.restore(self.base, relative, self.guard)
        self.assertEqual(first.read_bytes(), b'different existing bytes')


if __name__ == '__main__':
    unittest.main(verbosity=2)
