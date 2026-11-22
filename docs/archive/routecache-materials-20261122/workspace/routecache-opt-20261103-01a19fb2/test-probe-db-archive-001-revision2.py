"""Small real Windows ledger/handle fixtures; old nine storage tests are reused."""
import json
import os
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

import probe_db_archive_001_revision2 as target
import test_probe_db_archive_001 as fixtures


def line(value):
    return (json.dumps(value)+'\n').encode()


@unittest.skipUnless(os.name == 'nt', 'Real Windows lock/file semantics required')
class AppendOnlyLedgerRevision(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.ProbeDatabaseArchive(methodName='runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.base, self.guard, self.fixture = fixture.base, fixture.guard, fixture
        bench_base = patch.object(target.bench, 'BASE', self.base)
        bench_base.start()
        self.addCleanup(bench_base.stop)
        for name in target.IMPLEMENTATIONS:
            if not (self.base/name).exists():
                shutil.copyfile(Path(target.__file__).with_name(name), self.base/name)
        self.ledger = self.base/'load-ledger.jsonl'
        self.prefix = line({'event': 'inheritance_seed', 'inherited_charged_seconds': 22402})
        self.ledger.write_bytes(self.prefix)
        fixture.prepare()
        self.base_hashes = {str(self.base/n): target.sha(self.base/n) for n in target.old.IMPLEMENTATIONS}
        work = target.old.work_path(self.base)
        self.base_hashes.update({str(work/n): target.sha(work/n) for n in ('plan.json','restore-map.json')})

    def prepare(self, total=22602):
        charge = line({'event':'LOAD_CHARGED_BEFORE_ACTIVATION','charged_seconds':200,'charged_total_seconds':22602})
        self.ledger.write_bytes(self.prefix+charge)
        self.assertEqual(target.bench.charged(),total)
        return target.prepare_revision(self.base,self.guard)

    def review(self):
        revision = target.revision_path(self.base)
        target.save(revision/'independent-review.json', {'accepted':True,'scope':target.SCOPE,
            'revision_sha256':target.sha(revision/'plan-revision.json'),
            'script_sha256':target.sha(self.base/'probe_db_archive_001_revision2.py')})

    def test_legal_future_append_apply_and_restore_preserve_full_ledger_and_original_bindings(self):
        value = self.prepare()
        self.assertEqual(value['prefix_bytes'],len(self.prefix))
        self.review()
        with self.ledger.open('ab') as stream:
            stream.write(line({'event':'LOAD_CHARGED_BEFORE_ACTIVATION','charged_seconds':200,'charged_total_seconds':22802}))
            stream.write(line({'event':'PHASE_CLOSED','state':'incomplete'}))
        before = self.ledger.read_bytes()
        writer_denials = []
        def writer_check(stage,row):
            if not writer_denials:
                with self.assertRaises(PermissionError):
                    self.ledger.open('ab')
                writer_denials.append(True)
        self.assertEqual(target.bench.charged(),22802)
        state = target.apply(self.base,self.guard,writer_check)
        self.assertEqual(len(state['completed']),38)
        self.assertTrue(state['ledger_unchanged_by_archive'])
        self.assertEqual(state['ledger_before']['appended_rows'],3)
        self.assertEqual(self.ledger.read_bytes(),before)
        for source in self.fixture.originals:
            target.restore(self.base,str(Path(source).relative_to(self.base)),self.guard)
        self.fixture.assert_originals()
        self.assertEqual(self.ledger.read_bytes(),before)
        self.assertEqual({p:target.sha(p) for p in self.base_hashes},self.base_hashes)

    def test_actual_ledger_share_read_permits_bench_read_and_denies_write_and_delete(self):
        before = self.ledger.read_bytes()
        with target.LockedFile(self.ledger, delete=False) as locked:
            self.assertEqual(target.bench.charged(),22402)
            self.assertEqual(self.ledger.read_bytes(),before)
            with self.assertRaises(PermissionError):
                with self.ledger.open('ab') as writer:
                    writer.write(b'not allowed')
            with self.assertRaises(PermissionError):
                self.ledger.unlink()
            self.assertEqual(target.read_ledger(locked),before)
        self.assertEqual(self.ledger.read_bytes(),before)

    def test_modified_deleted_truncated_old_rows_and_duplicate_keys_refused(self):
        value = self.prepare()
        prefix = (target.revision_path(self.base)/'ledger-prefix.jsonl').read_bytes()
        valid = self.ledger.read_bytes()
        cases = [valid.replace(b'22402',b'22403',1),valid[len(prefix):],valid[:len(prefix)-1],
                 valid+b'{"event":"PHASE_CLOSED"}',
                 valid+b'{"event":"PHASE_CLOSED","event":"PHASE_CLOSED"}\n']
        for raw in cases:
            with self.subTest(raw=raw[-80:]):
                with self.assertRaises((RuntimeError,ValueError)):
                    target.validate_ledger(raw,prefix,value['prefix_sha256'])
        self.fixture.assert_originals()

    def test_negative_zero_reversed_reset_budget_overflow_and_bench_disagreement_refused(self):
        value = self.prepare()
        prefix = self.prefix
        valid = self.ledger.read_bytes()
        tails = [
            {'event':'LOAD_CHARGED_BEFORE_ACTIVATION','charged_seconds':-1,'charged_total_seconds':22601},
            {'event':'LOAD_CHARGED_BEFORE_ACTIVATION','charged_seconds':0,'charged_total_seconds':22602},
            {'event':'LOAD_CHARGED_BEFORE_ACTIVATION','charged_seconds':1,'charged_total_seconds':1},
            {'event':'inheritance_seed','inherited_charged_seconds':0},
            {'event':'LOAD_CHARGED_BEFORE_ACTIVATION','charged_seconds':60000,'charged_total_seconds':82602},
            {'event':'PHASE_CLOSED','charged_seconds':-20},
        ]
        for tail in tails:
            with self.subTest(tail=tail):
                with self.assertRaises(RuntimeError):
                    target.validate_ledger(valid+line(tail),prefix,value['prefix_sha256'])
        with self.assertRaisesRegex(RuntimeError,'bench.charged'):
            target.validate_ledger(valid,prefix,value['prefix_sha256'],bench_total=0)
        self.fixture.assert_originals()

    def test_changed_live_prefix_and_missing_revision_review_refuse_apply_before_deletion(self):
        self.prepare()
        with self.assertRaises(FileNotFoundError):
            target.apply(self.base,self.guard)
        self.review()
        raw = self.ledger.read_bytes().replace(b'22402',b'22403',1)
        self.ledger.write_bytes(raw)
        with self.assertRaisesRegex(RuntimeError,'prefix'):
            target.apply(self.base,self.guard)
        self.assertFalse((target.revision_path(self.base)/'apply-state.json').exists())
        self.fixture.assert_originals()


if __name__ == '__main__':
    unittest.main(verbosity=2)
