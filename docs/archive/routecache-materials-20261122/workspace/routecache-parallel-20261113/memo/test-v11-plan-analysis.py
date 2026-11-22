import unittest
from analyze_v11_native_plan import actual_opportunity,cpu_interval_bounds


class V11OfflineAnalysis(unittest.TestCase):
    def test_actual_identity_gap_and_unmapped_id(self):
        requests=[dict(session_id='a',http_start_perf_ns=0,http_end_perf_ns=5_000_000),dict(session_id='b',http_start_perf_ns=10_000_000,http_end_perf_ns=15_000_000),dict(session_id='unknown',http_start_perf_ns=20_000_000,http_end_perf_ns=25_000_000)]
        r=actual_opportunity(requests,{'a':'same','b':'same'})
        self.assertEqual(r['exact_revisit_pairs'],1);self.assertEqual(r['unmapped_requests'],1)
        self.assertEqual(r['repeated_start_gap_ms_min'],10);self.assertEqual(r['repeats_after_previous_HTTP_done_le500ms'],1)

    def test_cpu_intervals_and_missing_role(self):
        roles=['gateway','qdrant','embedding','reranker','judge'];samples=[]
        for t in [0,100,200,300]:
            samples.append(dict(cpu_sample_begin_ns=t,cpu_sample_end_ns=t+10,monotonic_ns=t,processes=[dict(pid=i,role=role,cpu_seconds=(t+5)/1e9,rss_bytes=10) for i,role in enumerate(roles)]))
        r=cpu_interval_bounds(samples,50,250,2)
        self.assertAlmostEqual(r['lower_seconds']['gateway'],1e-7);self.assertAlmostEqual(r['upper_seconds']['gateway'],3e-7)
        self.assertLess(r['service_ms_per_success_lower'],r['service_ms_per_success_upper'])
        samples[-1]['processes'].pop();r=cpu_interval_bounds(samples,50,250,2)
        self.assertIsNone(r['service_ms_per_success_upper'])
        self.assertIn('UNKNOWN',cpu_interval_bounds([],50,250,2)['status'])


if __name__=='__main__':unittest.main()
