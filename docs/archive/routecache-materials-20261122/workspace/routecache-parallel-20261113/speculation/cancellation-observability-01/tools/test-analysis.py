import unittest
import contextlib
import io
import json
import tempfile
from pathlib import Path
from analyze import ROOT, analyze, duration_ms, nonnegative_gap, unique


class AlignmentTests(unittest.TestCase):
    def test_only_shared_domain_and_frequency(self):
        a=dict(domain='windows-qpc/host',frequency=1000,ticks=100)
        self.assertEqual(duration_ms(dict(a,ticks=110),a),10)
        self.assertIsNone(duration_ms(dict(a,domain='another-host'),a))
        self.assertIsNone(duration_ms(dict(a,frequency=2000),a))
        self.assertIsNone(duration_ms(None,a))

    def test_late_observation_is_unknown_not_negative_stop(self):
        a=dict(domain='same',frequency=1000,ticks=100)
        self.assertEqual(nonnegative_gap(dict(a,ticks=90),a),(None,'cancel_observed_after_event'))
        self.assertEqual(nonnegative_gap(dict(a,ticks=100),a),(0,None))

    def test_duplicate_requests_rejected(self):
        with self.assertRaises(ValueError):unique([dict(id='same'),dict(id='same')],'id')

    def test_missing_cancel_is_separate_from_clock_mismatch(self):
        a=dict(domain='same',frequency=1000,ticks=100)
        self.assertEqual(nonnegative_gap(a,None),(None,'no_cancel_observation'))
        self.assertEqual(nonnegative_gap(None,a),(None,'end_event_missing'))
        self.assertEqual(nonnegative_gap(dict(a,domain='other'),a),(None,'clock_domain_or_frequency_mismatch'))

    def test_no_probe_data_exports_incomplete_receipt(self):
        parent=(ROOT/'evidence').resolve();parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='synthetic_missing_',dir=parent) as tmp:
            folder=Path(tmp).resolve()
            assert folder.is_relative_to(ROOT.resolve()) # Verify before context-manager recursive cleanup.
            receipt=dict(success=False,forced=False,mock_exit_code=0,final_status=dict(lifecycle_dropped=0,lifecycle_recorded=0))
            (folder/'RECEIPT.json').write_text(json.dumps(receipt),encoding='utf-8')
            (folder/'mock.log').write_text('',encoding='utf-8')
            with contextlib.redirect_stdout(io.StringIO()):self.assertFalse(analyze(folder))
            summary=json.loads((folder/'SUMMARY.json').read_text('utf-8'))
            self.assertEqual(summary['missing_probe_requests'],12)
            self.assertFalse(summary['evidence_complete'])
            self.assertFalse(summary['peak_complete'])
            self.assertIsNone(summary['actual_atomic_acquire_inflight_peak'])


if __name__=='__main__':unittest.main()
