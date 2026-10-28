import unittest
from verify_minute import performance_goal


class PerformanceGoalTests(unittest.TestCase):
    def test_all_requested_limits_are_required(self):
        baseline={'ttft_p99':100,'tpot_mean':3,'tpot_p99':4}
        for updates,expected in [({},True),({'ttft_p99':71},False),({'tpot_mean':3.01},False),({'tpot_p99':4.01},False)]:
            with self.subTest(updates=updates):
                current={'ttft_p99':69,'tpot_mean':2,'tpot_p99':3,**updates}
                result=performance_goal({'baseline':{'metrics':baseline},'l3':{'metrics':current}})
                self.assertEqual(result['passed'],expected)


if __name__=='__main__':unittest.main()
