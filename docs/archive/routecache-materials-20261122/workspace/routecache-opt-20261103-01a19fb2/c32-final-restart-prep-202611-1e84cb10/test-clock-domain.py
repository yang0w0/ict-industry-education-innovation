"""Only injected clocks and temp files; no actual child/native/clock queries."""
from pathlib import Path
import ctypes
import inspect as signature
import json
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from boundary_journal import Journal,Trace,LateReturn,TypedResult,inspect

ORIGIN=1_800_000_000_000_000_000
QPC=386_512_206_638_700

class ClockDomain(unittest.TestCase):
    def test_candidate_default_is_same_QPC_clock_function(self):
        self.assertIs(signature.signature(Journal).parameters['monotonic'].default,time.perf_counter_ns)

    def test_late_child_does_not_receive_new_window_and_native_never_starts(self):
        with tempfile.TemporaryDirectory(prefix='routecache-qpc-offline-',
                                         ignore_cleanup_errors=True) as folder:
            elapsed=[39*10**9];wall_offset=[0];native=[]
            qpc=lambda:QPC+elapsed[0]
            wall=lambda:ORIGIN+elapsed[0]+wall_offset[0]
            inherited_work=QPC+40*10**9;inherited_observe=QPC+50*10**9
            journal=Journal(Path(folder)/'child.jsonl','OFFLINE_QPC_FAKE','child',ORIGIN+40*10**9,
                wall=wall,monotonic=qpc,monotonic_deadline_ns=inherited_work)
            try:
                trace=Trace(journal,ORIGIN+50*10**9,cleanup_monotonic_deadline_ns=inherited_observe)
                self.assertEqual(journal.monotonic_deadline-qpc(),10**9)
                self.assertEqual(trace.cleanup_monotonic_deadline,inherited_observe)
                elapsed[0]=41*10**9
                # The old helper's unrelated domain would look 11s younger.
                legacy_child_monotonic=qpc()-11*10**9
                self.assertLess(legacy_child_monotonic,inherited_work)
                # With unchanged wall clock even the old wall gate rejects;
                # no actual past wall-gate violation is inferred from skew.
                self.assertGreaterEqual(wall(),ORIGIN+40*10**9)
                wall_offset[0]=-20*10**9
                self.assertLess(wall(),ORIGIN+40*10**9)
                with patch.object(ctypes,'WinDLL',side_effect=AssertionError('No true native call')) as dll:
                    with self.assertRaises(LateReturn):
                        trace.call('CoInitializeEx',lambda:native.append(True) or TypedResult(0),kind='HRESULT')
                    dll.assert_not_called()
                self.assertEqual(native,[])
                last=inspect(journal.path)['last_committed']
                self.assertEqual(last['event'],'NOT_CALLED');self.assertTrue(last['late'])
                self.assertEqual(journal.monotonic_deadline,inherited_work)
            finally:journal.close()

if __name__=='__main__':unittest.main(verbosity=2)
