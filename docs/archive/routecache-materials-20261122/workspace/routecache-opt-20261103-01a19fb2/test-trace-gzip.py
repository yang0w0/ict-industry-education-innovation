import gzip
import json
from pathlib import Path
import tempfile
import unittest

from trace_report import access_index, mock_index


class GzipTraceTest(unittest.TestCase):
    def test_compressed_access_and_generation_join_equal_plain_logs(self):
        access = json.dumps({'msg': 'request', 'request_id': 'gateway-id', 'status': 200,
                             'cache_status': 'HIT', 'cache_layer': 'L3'}) + '\n'
        generation = json.dumps({'event': 'mock_request_stages', 'request_id': 'gateway-id',
                                 'status': 'completed', 'output_work_units': 64,
                                 'decode_wall_ms': 512}) + '\n'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for batch, compressed in ((root / 'plain', False), (root / 'compressed', True)):
                (batch / 'native').mkdir(parents=True)
                for name, value in (('gateway.stdout.log', access), ('mock.stderr.log', generation)):
                    if compressed:
                        with gzip.open(batch / 'native' / (name + '.gz'), 'wt', encoding='utf-8') as stream:
                            stream.write(value)
                    else:
                        (batch / 'native' / name).write_text(value, encoding='utf-8')
            self.assertEqual(access_index(root / 'plain', {'gateway-id'}),
                             access_index(root / 'compressed', {'gateway-id'}))
            self.assertEqual(mock_index(root / 'plain', priming_requests=0),
                             mock_index(root / 'compressed', priming_requests=0))


if __name__ == '__main__':
    unittest.main()
