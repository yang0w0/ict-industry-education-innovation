import unittest
import io,json
from unittest.mock import patch
from perf_day_audit import calibration_csv
from perf_day_audit import describe,nearest_rank


class QuantileTests(unittest.TestCase):
    def test_nearest_rank24_p99_is_max(self):self.assertEqual(nearest_rank(list(range(24)),.99),23)
    def test_missing_not_zero(self):self.assertIsNone(describe([])["p99"])
    def test_nonfinite_fails(self):
        with self.assertRaises(ValueError):describe([float("nan")])

    def test_actual_direct_empty_cache_header_shape(self):
        fields=['trace_index','warmup','terminal_class','intent_id','target_url','status_code',
                'response_complete','usage_observed','output_units_valid','cache_status',
                'first_content_elapsed_ns','last_content_elapsed_ns','completion_tokens',
                'first_content_observed','client_tpot_state','dispatch_lag_ns']
        row=['1','true','success','N1','http://127.0.0.1:49914','200','true','true','true','',
             '1000000','3000000','3','true','valid','0']
        csv_data=','.join(fields)+'\n'+','.join(row)+'\n'
        raw=json.dumps(dict(trace_index=1,target_url=row[4]+'/v1/chat/completions',response_headers_redacted={'X-Mock-Node':['mock-a']})).encode()+b'\n'
        trace=[dict(i=1,intent_id='N1',kind='novel')]
        with patch('pathlib.Path.open',return_value=io.StringIO(csv_data)),patch('pathlib.Path.exists',return_value=True),patch('gzip.open',return_value=io.BytesIO(raw)):
            self.assertTrue(calibration_csv('x.csv',1,row[4],trace)['all_success'])
        # A present cache layer is not normalized away as a missing header.
        bad=raw.replace(b'"X-Mock-Node": ["mock-a"]',b'"X-Cache-Layer": ["L3"]')
        with patch('pathlib.Path.open',return_value=io.StringIO(csv_data)),patch('pathlib.Path.exists',return_value=True),patch('gzip.open',return_value=io.BytesIO(bad)):
            with self.assertRaises(ValueError):calibration_csv('x.csv',1,row[4],trace)


if __name__=="__main__":unittest.main()
