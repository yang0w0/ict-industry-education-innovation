import copy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from tune_p99 import meets_preservation, replay_tail_case


class TailGateTests(unittest.TestCase):
    def test_p99_gain_cannot_hide_other_regressions(self):
        reference=dict(ttft_mean=40,ttft_p99=45,tpot_mean=2,tpot_p99=3,throughput=200)
        metrics=dict(reference,errors=0,new_cache_hits=0,output_invalid=0,ttft_p99=30)
        self.assertTrue(meets_preservation(metrics,reference))
        for field in ['ttft_mean','ttft_p99','tpot_mean','tpot_p99','throughput','errors','new_cache_hits','output_invalid']:
            with self.subTest(field=field):
                changed=copy.deepcopy(metrics)
                changed[field]=reference[field]+1 if field=='ttft_p99' else changed[field]+(-1 if field=='throughput' else 1)
                self.assertFalse(meets_preservation(changed,reference))

    def test_reset_precedes_warmup_and_never_clears_measured_kv(self):
        order=[]
        demo=SimpleNamespace(ports={'l3':[12345]})
        demo.replay=Mock(side_effect=lambda *args: order.append('warm' if len(args)==4 else 'measure') or [])
        demo.wait_profiles=Mock(side_effect=lambda _: order.append('index'))
        with patch('tune_p99.request',side_effect=lambda *a,**k:order.append('reset')):
            replay_tail_case(demo,Path('trace'),Path('case'))
        self.assertEqual(order,['reset','warm','index','measure'])


if __name__=='__main__':unittest.main()
