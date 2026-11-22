"""Independent Windows integration fixtures for the exact second DB scope."""
import copy
import gzip
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import probe_db_archive_002 as target
from test_probe_db_archive_002 import ThreeClosedStorageScope, dump


class IndependentScope002(ThreeClosedStorageScope):
    def test_independent_exact_paths_extra_member_directory_and_fourth_tree(self):
        plan = self.prepare()
        for field, value in (('source', str(self.base/'outside.bin')),
                             ('archive', str(self.base/'outside.gz'))):
            bad = copy.deepcopy(plan)
            bad['archives'][0][field] = value
            with self.assertRaisesRegex(RuntimeError, 'outside exact'):
                target.exact_plan(self.base, bad)
        bad = copy.deepcopy(plan)
        bad['source_roots'][2] = str(self.base/'fourth-storage-tree')
        with self.assertRaisesRegex(RuntimeError, 'exact three'):
            target.exact_plan(self.base, bad)
        root = self.base/target.ROOTS[1]
        extra = root/'unexpected-evidence.bin'
        extra.write_bytes(b'never discard an unexpected member')
        with self.assertRaisesRegex(RuntimeError, 'set changed'):
            target.old.verify_tree(plan)
        self.assertEqual(extra.read_bytes(), b'never discard an unexpected member')
        extra.unlink()
        empty = root/'unexpected-empty-directory'
        empty.mkdir()
        with self.assertRaisesRegex(RuntimeError, 'set changed'):
            target.old.verify_tree(plan)
        empty.rmdir()
        target.old.verify_tree(plan)
        self.assert_originals()

    def test_independent_reparse_and_hardlink_refused_without_removal(self):
        plan = self.prepare()
        source = Path(plan['archives'][0]['source'])
        alias = self.base/'foreign-source-alias.bin'
        os.link(source, alias)
        with self.assertRaisesRegex(RuntimeError, 'identity|links'):
            target.old.verify_tree(plan)
        self.assertEqual(alias.read_bytes(), self.originals[str(source)])
        alias.unlink()
        root = self.base/target.ROOTS[2]
        outside = self.base/'foreign-directory'
        outside.mkdir()
        (outside/'evidence.bin').write_bytes(b'outside data retained')
        junction = root/'forbidden-junction'
        result = subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(junction), str(outside)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        with self.assertRaisesRegex(RuntimeError, 'Reparse|reparse'):
            target.old.verify_tree(plan)
        junction.rmdir()
        self.assertEqual((outside/'evidence.bin').read_bytes(), b'outside data retained')
        self.assert_originals()

    def test_independent_duplicate_native_closure_good_conflict_unknown_live_refused(self):
        observations = target.closure(self.base)
        self.assertEqual([len(r['closed_producers']) for r in observations], [1, 5, 5])
        for probe in target.PROBES[1:]:
            lifecycle = self.base/probe/'nc/lifecycle.jsonl'
            closed = self.base/probe/'batches/acquire-control-2ms/native/closed.json'
            events = [json.loads(line) for line in lifecycle.read_text(encoding='utf-8').splitlines()]
            native = target.old.read(closed)
            for stop in native['process_exits']:
                repeat = [r for r in events if r.get('event') == 'PROCESS_STOPPED'
                          and (r.get('name'), r.get('pid'), r.get('create_time')) ==
                          (stop.get('name'), stop.get('pid'), stop.get('create_time'))]
                self.assertEqual(len(repeat), 1)
            original = closed.read_bytes()
            native['process_exits'][0]['exit_code'] = 255
            dump(closed, native)
            with self.assertRaisesRegex(RuntimeError, 'stop states disagree'):
                target.closure(self.base)
            closed.write_bytes(original)
        for state in ('original_alive', 'unknown', 'creation_time_unknown'):
            with patch.object(target.old, 'original_process_state', return_value={'state': state}):
                with self.assertRaisesRegex(RuntimeError, 'live or unknown'):
                    target.closure(self.base)
        self.assert_originals()

    def test_independent_decoded_sha_ledger_lock_crash_durable_map_restore(self):
        plan = self.prepare()
        row = copy.deepcopy(plan['archives'][1])
        row['source_sha256'] = '0'*64
        with self.assertRaisesRegex(RuntimeError, 'decoded SHA/length'):
            target.old.verify_archive(row, self.guard)
        ledger = self.base/'load-ledger.jsonl'
        ledger_before = ledger.read_bytes()
        with target.LockedFile(ledger, delete=False):
            self.assertEqual(ledger.read_bytes(), ledger_before)
            with self.assertRaises(OSError):
                with ledger.open('ab') as stream:
                    stream.write(b'forbidden')
            with self.assertRaises(OSError):
                ledger.unlink()
        self.review()
        work = target.work_path(self.base)
        def crash(stage, current):
            if stage == 'after_delete':
                state = target.old.read(work/'apply-state.json')
                self.assertEqual(state['pending'], current['source'])
                self.assertEqual(state['restore_map_sha256'], target.sha(work/'restore-map.json'))
                raise RuntimeError('independent simulated crash')
        with self.assertRaisesRegex(RuntimeError, 'simulated crash'):
            target.apply(self.base, self.guard, crash)
        missing = [Path(r['source']) for r in plan['archives'] if not Path(r['source']).exists()]
        self.assertEqual(len(missing), 1)
        result = target.restore(self.base, str(missing[0].relative_to(self.base)), self.guard)
        self.assertEqual(result['state'], 'restored_exact_bytes')
        self.assert_originals()
        self.assertEqual(ledger.read_bytes(), ledger_before)
        target.verify_protected(plan)
        for item in plan['archives']:
            with gzip.open(item['archive'], 'rb') as stream:
                self.assertEqual(stream.read(), self.originals[item['source']])


if __name__ == '__main__':
    names = [name for name in dir(IndependentScope002) if name.startswith('test_independent_')]
    suite = unittest.TestSuite(IndependentScope002(name) for name in sorted(names))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())
