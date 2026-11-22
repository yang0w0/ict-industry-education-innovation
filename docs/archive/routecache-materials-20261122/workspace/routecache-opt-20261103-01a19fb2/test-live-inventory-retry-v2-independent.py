"""Independent, small real-Windows evidence fixtures; no services/load/source edits."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from admission import LIMITS, check
import storage_inventory as frozen
from live_inventory_retry_v2 import LiveInventory, LiveInventoryFailure

BASE = Path(__file__).resolve().parent
FIXTURES = BASE / 'live-inventory-v2-independent-fixtures'

@unittest.skipUnless(os.name == 'nt', 'Actual Windows FILE_STANDARD_INFO required')
class IndependentV2(unittest.TestCase):
    def setUp(self):
        FIXTURES.mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix='case-', dir=str(FIXTURES))).resolve(strict=True)
        self.storage = self.root / 'current' / 'qdrant-storage'
        self.wal = self.storage / 'collections' / 'c' / '0' / 'wal'
        self.wal.mkdir(parents=True)
        self.temp = self.wal / '.atomicwrite-live'
        self.temp.write_bytes(b'regular-temp-before-scan')
        self.history = self.root / 'independent-history.jsonl'
        self.junctions = []

    def tearDown(self):
        for path in self.junctions:
            if path.is_junction():
                path.rmdir()
        boundary, target = FIXTURES.resolve(strict=True), self.root.resolve(strict=True)
        if target == boundary or not target.is_relative_to(boundary):
            raise RuntimeError('Refuse cleanup outside independent owned fixture boundary')
        shutil.rmtree(target)

    def collector(self, **kwargs):
        return LiveInventory([self.root], kwargs.pop('history_path', self.history),
            allowed_retry_roots=kwargs.pop('allowed_retry_roots', [self.storage]), **kwargs)

    def records(self, history=None):
        return [json.loads(row) for row in (history or self.history).read_text(encoding='utf-8').splitlines()]

    def intercept_real_scan(self, collector, action, *, target=None):
        target = target or self.temp
        original, calls = frozen.allocated_file_bytes, []
        def allocator(path, kernel=None):
            if Path(path) == target and not calls:
                calls.append(str(path))
                action()
            return original(path, kernel)
        with patch.object(frozen, 'allocated_file_bytes', side_effect=allocator):
            try:
                result = collector.collect()
            except BaseException:
                self.assertEqual(calls, [str(target)], 'actual inventory trigger must execute exactly once')
                raise
        self.assertEqual(calls, [str(target)])
        return result

    def assert_nonretry(self, collector, action, *, target=None):
        with self.assertRaises(LiveInventoryFailure) as caught:
            self.intercept_real_scan(collector, action, target=target)
        self.assertEqual(caught.exception.attempts, 1)
        self.assertEqual(caught.exception.reason, 'live_inventory_nonretryable_error')
        scans = [r for r in self.records(collector.history_path) if r['event'] == 'scan']
        self.assertEqual(len(scans), 1)
        self.assertTrue(scans[0]['original_inventory']['errors'])
        return caught.exception

    def test_actual_regular_file_missing_retry_is_durable_before_second_scan(self):
        original = frozen.inventory
        calls = []
        def scan(roots):
            if calls:
                rows = self.records()
                self.assertEqual(rows[-1]['event'], 'scan')
                self.assertIsNone(rows[-1]['original_inventory']['gate_bytes'])
                self.assertTrue(rows[-1]['original_inventory']['errors'])
            calls.append(1)
            return original(roots)
        c = self.collector(scan=scan)
        result = self.intercept_real_scan(c, self.temp.unlink)
        self.assertEqual((len(calls), result['retry_attempts'], result['errors']), (2, 2, []))
        first = [r for r in self.records() if r['event'] == 'scan'][0]
        self.assertIn(str(self.temp), first['prescan_regular_temp_witnesses'])
        self.assertEqual(first['original_inventory']['errors'][0]['path'], str(self.temp))

    def test_actual_default_empty_denies_even_matching_temp(self):
        self.assert_nonretry(self.collector(allowed_retry_roots=()), self.temp.unlink)

    def test_actual_whole_wal_disappearance_denied(self):
        self.assert_nonretry(self.collector(), lambda: self.wal.rename(self.wal.parent / 'wal-gone'))

    def test_actual_collection_parent_disappearance_denied(self):
        collection = self.wal.parents[1]
        self.assert_nonretry(self.collector(), lambda: collection.rename(collection.parent / 'c-gone'))

    def test_actual_storage_root_disappearance_denied(self):
        self.assert_nonretry(self.collector(), lambda: self.storage.rename(self.storage.parent / 'storage-gone'))

    def test_actual_immutable_request_deletion_denied(self):
        target = self.root / 'frozen-request-evidence.json'
        target.write_bytes(b'fixed immutable evidence')
        self.assert_nonretry(self.collector(), target.unlink, target=target)

    def test_actual_closed_historical_storage_temp_denied(self):
        target = self.root / 'closed-history' / 'qdrant-storage' / 'collections' / 'c' / '0' / 'wal' / '.atomicwrite-old'
        target.parent.mkdir(parents=True)
        target.write_bytes(b'historical file')
        self.assert_nonretry(self.collector(), target.unlink, target=target)

    def test_actual_nonpattern_active_wal_file_denied(self):
        target = self.wal / 'segment-0001'
        target.write_bytes(b'not atomic temp')
        self.assert_nonretry(self.collector(), target.unlink, target=target)

    def test_unwitnessed_temp_fact_never_inferred(self):
        target = self.wal / '.atomicwrite-unwitnessed'
        c = self.collector(scan=lambda roots: {'errors':[{'path':str(target),'error':repr(FileNotFoundError(2,'gone'))}],
            'logical_bytes':None,'allocated_bytes':None,'gate_bytes':None,
            'partial_logical_bytes':1,'partial_allocated_bytes':4096})
        with self.assertRaises(LiveInventoryFailure) as caught: c.collect()
        self.assertEqual((caught.exception.reason,caught.exception.attempts),('live_inventory_nonretryable_error',1))

    def test_actual_directory_with_pattern_does_not_qualify_as_file(self):
        self.temp.unlink()
        self.temp.mkdir()
        with self.assertRaises(LiveInventoryFailure) as caught: self.collector().collect()
        self.assertEqual((caught.exception.reason,caught.exception.attempts),('live_inventory_scan_exception',1))

    def test_actual_access_denied_from_directory_swap_is_not_retried(self):
        # CreateFileW without FILE_FLAG_BACKUP_SEMANTICS rejects a directory
        # with real WinError5. This is an object-type race, not an ACL claim.
        def swap():
            self.temp.unlink()
            self.temp.mkdir()
        caught = self.assert_nonretry(self.collector(), swap)
        errors = caught.last_snapshot['errors']
        self.assertTrue(any(e['error'] == "OSError(5, 'CreateFileW')" for e in errors), errors)

    def test_mixed_missing_and_unknown_not_retried(self):
        original = frozen.inventory
        def scan(roots):
            result = original(roots)
            result.update(logical_bytes=None, allocated_bytes=None, gate_bytes=None)
            result['errors'] = [{'path':str(self.temp),'error':repr(FileNotFoundError(2,'missing'))},
                                {'path':str(self.root / 'other'),'error':'RuntimeError(unclassified)'}]
            return result
        self.assert_nonretry(self.collector(scan=scan), self.temp.unlink)

    def junction(self, path, target):
        subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(path),str(target)],check=True,capture_output=True)
        self.junctions.append(path)
        self.assertTrue(path.is_junction())

    def test_actual_junction_root_alias_rejected(self):
        alias = self.root / 'alias'
        self.junction(alias, self.storage.parent)
        with self.assertRaises(ValueError): self.collector(allowed_retry_roots=[alias/'qdrant-storage'])
        self.assertFalse(self.history.exists())

    def test_actual_wal_directory_swap_for_junction_rejected(self):
        def swap():
            moved = self.wal.parent / 'wal-old'
            self.wal.rename(moved)
            moved.joinpath(self.temp.name).unlink()
            self.junction(self.wal, moved)
        self.assert_nonretry(self.collector(), swap)

    def test_cross_role_durable_policy_and_highwater_never_reset(self):
        second = self.root / 'next-active' / 'qdrant-storage'
        (second/'collections').mkdir(parents=True)
        marker = self.root / 'highwater.bin'
        marker.write_bytes(b'x'*2097152)
        c = self.collector()
        first = c.collect()
        marker.unlink()
        c.set_allowed_retry_roots(())
        c.set_allowed_retry_roots([second])
        second_result = c.collect()
        self.assertEqual(second_result['poll'],2)
        self.assertGreaterEqual(second_result['gate_bytes'],first['gate_bytes'])
        self.assertGreater(second_result['gate_bytes'],second_result['fresh_inventory_gate_bytes'])
        policy = [r for r in self.records() if r['event']=='retry_policy_change']
        self.assertEqual(policy[0]['allowed_retry_roots'],[])
        self.assertEqual(policy[1]['allowed_retry_roots'],[str(second)])
        self.assertGreaterEqual(policy[1]['high_water_bytes']['logical_bytes'],2097152)

    def test_policy_change_fsync_failure_cannot_enable_new_root(self):
        second = self.root / 'next-active' / 'qdrant-storage'
        (second/'collections').mkdir(parents=True)
        c = self.collector()
        before = dict(c.allowed)
        with patch('os.fsync',side_effect=OSError('durability failure')):
            with self.assertRaises(OSError): c.set_allowed_retry_roots([second])
        self.assertEqual(c.allowed,before)

    def test_actual_three_disappearances_maximum_never_returns_clean(self):
        c = self.collector()
        witness, allocate = c._witnesses, frozen.allocated_file_bytes
        def regular_witness():
            self.temp.write_bytes(b'recreated regular temp')
            return witness()
        def disappearing(path,kernel=None):
            if Path(path)==self.temp: self.temp.unlink()
            return allocate(path,kernel)
        c._witnesses=regular_witness
        with patch.object(frozen,'allocated_file_bytes',side_effect=disappearing):
            with self.assertRaises(LiveInventoryFailure) as caught: c.collect()
        self.assertEqual((caught.exception.reason,caught.exception.attempts),('live_inventory_attempt_budget',3))
        self.assertEqual(len([r for r in self.records() if r['event']=='scan']),3)

    def test_synchronous_scan_over45_recorded_then_rejected(self):
        now=[0.0]
        def scan(roots):
            result=frozen.inventory(roots)
            now[0]=45.1
            return result
        with self.assertRaises(LiveInventoryFailure) as caught: self.collector(scan=scan,clock=lambda:now[0]).collect()
        self.assertEqual(caught.exception.reason,'live_inventory_elapsed_budget')
        self.assertEqual([r for r in self.records() if r['event']=='scan'][0]['original_inventory']['errors'],[])

    def test_original_limit_values_and_none_byte_rejection(self):
        self.assertEqual((LIMITS['aggregate_early_bytes'],LIMITS['aggregate_hard_bytes']), (24*1024**3,32*1024**3))
        self.assertEqual((LIMITS['arm_early_bytes'],LIMITS['arm_hard_bytes']), (768*1024**2,1024**3))
        self.assertEqual((LIMITS['prestart_memory_floor_bytes'],LIMITS['disk_floor_bytes']), (8*1024**3,32*1024**3))
        for index,value in enumerate((None,False,-1,'4')):
            c=self.collector(history_path=self.root/('bad-bytes-%d.jsonl'%index),scan=lambda roots,v=value:{'errors':[],
              'logical_bytes':v,'allocated_bytes':4096,'gate_bytes':4096})
            with self.assertRaises(LiveInventoryFailure) as caught: c.collect()
            self.assertEqual(caught.exception.reason,'live_inventory_invalid_byte_fields')

    def test_attempt_time_and_history_caps_cannot_be_widened(self):
        for kwargs in ({'max_attempts':4},{'max_elapsed_seconds':45.01},
                       {'max_history_bytes':8*1024**2+1}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError): self.collector(**kwargs)
        self.assertFalse(self.history.exists())

if __name__=='__main__': unittest.main(verbosity=2)
