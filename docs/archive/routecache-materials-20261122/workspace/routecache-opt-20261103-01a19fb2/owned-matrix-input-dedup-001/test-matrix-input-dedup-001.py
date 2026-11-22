"""Tiny real Windows hardlink fixtures, all beneath this task's BASE directory."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import matrix_input_dedup_001 as target


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


@unittest.skipUnless(os.name == 'nt', 'Actual Windows handle semantics required')
class ExactInputs(unittest.TestCase):
    def setUp(self):
        self.parent = target.BASE / target.WORK_NAME / 'fixtures'
        self.parent.mkdir(exist_ok=True)
        target.reject_reparse(self.parent)
        self.base = Path(tempfile.mkdtemp(prefix='case-', dir=self.parent)).resolve()
        self.addCleanup(self.cleanup_owned)
        self.guard = lambda: None
        for name in target.IMPLEMENTATIONS:
            dest = self.base / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(target.BASE / name, dest)
        for name in target.CLOSED_STACKS:
            dest = self.base / name / 'lifecycle.jsonl'
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(target.BASE / name / 'lifecycle.jsonl', dest)
        dump(self.base / 'constraints-audit.json', {'evidence_inventory': {'roots': [{'root': str(self.base)}]}})
        (self.base / 'load-ledger.jsonl').write_bytes(b'original-ledger-preserved\n')
        self.bodies = {}
        links = []
        for index, (canonical, _, _, roots) in enumerate(target.GROUPS):
            body = (f'tiny-canonical-{index}\n'.encode()) * 1024
            paths = [canonical, *(str(Path(root) / Path(canonical).name) for root in roots)]
            for name in paths:
                path = self.base / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
                self.bodies[name] = body
            links.extend((name, canonical, len(body), hashlib.sha256(body).hexdigest()) for name in paths[1:])
        self.patcher = patch.object(target, 'LINKS', tuple(links))
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        process = patch('archive_replace.original_process_state', return_value={'state': 'pid_absent_original_exited'})
        process.start()
        self.addCleanup(process.stop)

    def cleanup_owned(self):
        absolute = self.base.resolve()
        if absolute == self.parent.resolve() or self.parent.resolve() not in absolute.parents:
            raise RuntimeError('Refusing fixture deletion outside exact owned parent')
        target.reject_reparse(absolute)
        shutil.rmtree(absolute)

    def prepare(self):
        return target.prepare(self.base, self.guard)

    def review(self):
        work = target.work_path(self.base)
        dump(work / 'independent-review.json', {'accepted': True, 'scope': target.SCOPE,
             'plan_sha256': target.sha(work / 'plan.json'), 'script_sha256': target.sha(self.base / target.SCRIPT)})

    def originals(self):
        for name, body in self.bodies.items():
            self.assertEqual((self.base / name).read_bytes(), body)

    def test_prepare_exact22_readonly_and_reject_wrong_review(self):
        plan = self.prepare()
        self.assertEqual(len(plan['hardlinks']), 22)
        self.assertEqual(len(plan['closed_proofs']), 15)
        self.assertEqual(plan['archives'], [])
        self.originals()
        with self.assertRaises(FileNotFoundError):
            target.apply(self.base, guard=self.guard)
        self.review()
        p = target.work_path(self.base) / 'independent-review.json'
        value = target.read(p)
        value['scope'] = 'wrong'
        dump(p, value)
        with self.assertRaisesRegex(RuntimeError, 'independent acceptance'):
            target.apply(self.base, guard=self.guard)
        self.originals()

    def test_actual_apply_exact22_allocations_and_all_paths(self):
        plan = self.prepare()
        self.review()
        paths = list(self.bodies)
        def allocated_unique():
            found = {}
            for name in paths:
                path = self.base / name
                identity = target.stat_identity(path)
                found[(identity['device'], identity['inode'])] = target.allocated_file_bytes(path)[0]
            return sum(found.values())
        before = allocated_unique()
        result = target.apply(self.base, guard=self.guard)
        self.assertEqual(result['state'], 'complete_exact22_hardlinks')
        after = allocated_unique()
        self.assertEqual(before - after, plan['projected_allocated_saving_bytes'])
        for row in plan['hardlinks']:
            self.assertEqual(target.stat_identity(row['source'])['inode'], target.stat_identity(row['canonical'])['inode'])
        self.originals()

    def test_unknown_alias_and_changed_input_fail_closed(self):
        p = self.base / target.LINKS[0][0]
        os.link(p, self.base / 'unowned-alias')
        with self.assertRaisesRegex(RuntimeError, 'unknown hardlink'):
            self.prepare()
        self.originals()

    def test_changed_source_after_prepare_cannot_delete(self):
        self.prepare()
        self.review()
        p = self.base / target.LINKS[0][0]
        p.write_bytes(b'foreign changed input')
        with self.assertRaisesRegex(RuntimeError, 'stat/identity/links changed'):
            target.apply(self.base, guard=self.guard)
        self.assertEqual(p.read_bytes(), b'foreign changed input')

    def test_crash_gap_restore_and_advanced_ledger_preserved(self):
        self.prepare()
        self.review()
        def crash(stage, row):
            if stage == 'after_delete_before_link_install':
                raise RuntimeError('fixture crash gap')
        with self.assertRaisesRegex(RuntimeError, 'fixture crash gap'):
            target.apply(self.base, guard=self.guard, checkpoint=crash)
        name = target.LINKS[0][0]
        self.assertFalse((self.base / name).exists())
        ledger = self.base / 'load-ledger.jsonl'
        ledger.write_bytes(b'legitimate later ledger bytes\n')
        target.restore(self.base, name, self.guard)
        self.assertEqual(ledger.read_bytes(), b'legitimate later ledger bytes\n')
        self.originals()

    def test_late_alias_cancels_exact_source_delete(self):
        plan = self.prepare()
        self.review()
        source = Path(plan['hardlinks'][0]['source'])
        alias = self.base / 'late-alias'
        original = target.LockedFile.mark_delete
        def race(handle):
            if handle.path == source and not alias.exists():
                os.link(source, alias)
            return original(handle)
        with patch.object(target.LockedFile, 'mark_delete', race):
            with self.assertRaisesRegex(RuntimeError, 'retains an alias'):
                target.apply(self.base, guard=self.guard)
        self.originals()

    def test_closure_and_exact_path_scope_fail_closed(self):
        path = self.base / target.CLOSED_STACKS[0] / 'lifecycle.jsonl'
        rows = [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines()]
        rows[-1]['process_states'][0]['state'] = 'running'
        path.write_text(''.join(json.dumps(x) + '\n' for x in rows), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'closure population'):
            self.prepare()
        with self.assertRaisesRegex(RuntimeError, 'outside this Goal'):
            target.work_path(self.parent.parent)


if __name__ == '__main__':
    unittest.main()
