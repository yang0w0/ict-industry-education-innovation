import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('screen',Path(__file__).with_name('analyze.py'))
s = importlib.util.module_from_spec(spec);spec.loader.exec_module(s)


class RegisteredBoundaries(unittest.TestCase):
    def test_nanosecond_clock(self):
        self.assertEqual(s.ns('2026-11-05T15:06:17.134136001+08:00')-s.ns('2026-11-05T07:06:17.134136Z'),1)

    def test_sentinel_unknown(self):
        self.assertIsNone(s.ns('0001-01-01T00:00:00Z'))

    def test_window_requires_completion_before_cut(self):
        self.assertFalse(s.window(9,10,0,10))
        self.assertFalse(s.window(9,11,10,20))
        self.assertTrue(s.window(10,19,10,20))
        self.assertFalse(s.window(10,9,10,20))

    def test_occupancy_from_projected_includes_request(self):
        self.assertEqual([s.occupancy(x) for x in [1,4,5,8,9,12,13,16]],[0,0,1,1,2,2,3,3])

    def test_length_boundary(self):
        self.assertEqual([s.bucket(x,[128,256,1024]) for x in [127,128,255,256,1024]],[0,1,1,2,3])

    def test_nearest_rank_no_interpolation(self):
        self.assertEqual(s.p95(list(range(1,21))),19)
        self.assertIsNone(s.p95([]))

    def test_strict_saving_and_inclusive_zero_loss(self):
        self.assertTrue(s.gate(10,10,1,1,8,7,1,1)[2])
        self.assertFalse(s.gate(10,10,1,1,8,8,1,1)[2])
        self.assertFalse(s.gate(10,10,1,1,8.0000000001,7,1,1)[2])

    def test_model_same_cell_and_generation_only(self):
        k=('node',1,0,2,3)
        def row(key,sel,obs,t,d):
            return dict(key=key,selected_elapsed_ns=sel,observation_elapsed_ns=obs,TMS=t,DMS=d,valid_completed_observation=True,observed_ns=obs,line=0)
        r=[row(k,1,2,10,5),row(k,2,3,20,7),row(('node',2,0,2,3),1,2,1000,500),row(k,9*s.NS,10*s.NS,1000,500),row(k,11*s.NS,12*s.NS,12,5)]
        m=s.model(r,k)
        self.assertEqual((len(m['fit']),len(m['cal']),m['TMS'],m['DMS'],m['ErrorTMS'],m['ErrorDMS']),(2,1,15,6,3,1))

    def test_overlay_changes_only_labels(self):
        rows=[dict(selected_ns=i,anchor_ns=0,sequence=i,chosen=n,alternate='a' if n=='b' else 'b',request_id=str(i)) for i,n in enumerate(['a','b','a'])]
        original=s.sequence_stats(rows); overlay=s.sequence_stats(rows,{'1'})
        self.assertEqual(original['node_counts'],{'a':2,'b':1})
        self.assertEqual(overlay['node_counts'],{'a':3})
        self.assertEqual(rows[1]['chosen'],'b')


if __name__ == '__main__':
    unittest.main()
