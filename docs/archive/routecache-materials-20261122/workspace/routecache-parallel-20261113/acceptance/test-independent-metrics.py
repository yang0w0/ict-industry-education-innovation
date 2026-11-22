"""Known-answer, failure, missing-data and inconsistent-evidence regression fixtures."""
import copy
import gzip
import json
from pathlib import Path
import tempfile
import unittest

import independent_metrics as m


class OfflineFixtures(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.root = Path(self.temp.name)
        self.rows = []
        for i in range(10):
            self.rows.append(dict(metadata=dict(x_request_id=f'id-{i}', was_cancelled=False),
                metrics={k: dict(value=v, unit=u) for k, v, u in [
                    ('time_to_first_token', 100, 'ms'), ('inter_token_latency', 10, 'ms'),
                    ('request_latency', 120, 'ms'), ('decode_duration', 20, 'ms'),
                    ('output_sequence_length', 3, 'tokens')]},
                trace_data=dict(response_status_code=200, response_headers={})))
        self.write_arm('D', self.rows)

    def tearDown(self):
        self.temp.cleanup()

    def write_arm(self, name, rows, gzip_samples=False):
        sample = self.root / (name + '-samples.jsonl')
        raw = self.root / (name + '-raw.jsonl')
        aggregate = self.root / (name + '-aggregate.json')
        data = ''.join(json.dumps(x) + '\n' for x in rows).encode()
        sample.write_bytes(gzip.compress(data, mtime=0) if gzip_samples else data)
        raw.write_text(''.join(json.dumps(dict(metadata=x['metadata'], status=200)) + '\n'
                               for x in rows), encoding='utf8')
        a = dict(aiperf_version='0.13.0', is_complete=True, was_cancelled=False, error_summary=[],
                 request_count=dict(unit='requests', avg=len(rows)),
                 completed_request_count=dict(unit='requests', avg=len(rows)),
                 input_config=dict(phases=[dict(concurrency=32, duration=600, grace_period=120)],
                                   endpoint=dict(urls=['http://127.0.0.1:1', 'http://127.0.0.1:2']
                                                 if name == 'D' else ['http://127.0.0.1:3'])))
        for key in ('time_to_first_token', 'inter_token_latency'):
            s = m.stats([x['metrics'][key]['value'] for x in rows])
            a[key] = dict(unit='ms', count=len(rows), avg=s['mean'], p50=s['p50'], p95=s['p95'], p99=s['p99'])
        aggregate.write_text(json.dumps(a), encoding='utf8')
        return sample, aggregate, raw

    def audit(self):
        return m.audit_native(self.root/'D-samples.jsonl', self.root/'D-aggregate.json', self.root/'D-raw.jsonl')[0]

    def rewrite(self, filename, change):
        path = self.root / filename
        data = json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data))

    def mutate_row(self, change):
        change(self.rows[0])
        (self.root/'D-samples.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in self.rows))

    def test_known_quantiles_linear(self):
        self.assertEqual(m.stats([0, 10])['p99'], 9.9)
        self.assertEqual(m.stats([0, 10])['mean'], 5)

    def test_known_native_stats(self):
        self.assertEqual(self.audit()['ttft_ms']['p99'], 100)

    def test_gzip_magic_without_suffix(self):
        self.write_arm('D', self.rows, True)
        self.assertEqual(self.audit()['issued'], 10)

    def test_zero_replay_kept_in_denominator(self):
        self.rows[0]['metrics']['inter_token_latency']['value'] = 0
        self.rows[0]['metrics']['decode_duration']['value'] = 0
        self.rows[0]['metrics']['request_latency']['value'] = 100
        self.rows[0]['trace_data']['response_headers'] = {'X-Cache-Status': 'HIT'}
        self.write_arm('D', self.rows)
        a = self.audit()
        self.assertEqual(a['all_request_mean_tpot_ms_per_output_unit']['mean'], 9)
        self.assertEqual(a['zero_hit'], 1)
        self.assertEqual(a['issued'], 10)

    def test_invalid_numbers(self):
        for value in [None, True, -1, float('nan'), float('inf')]:
            with self.subTest(value=value), self.assertRaises(m.InvalidEvidence):
                m.number(value, 'fixture')

    def test_missing_metric(self):
        self.mutate_row(lambda r: r['metrics'].pop('inter_token_latency'))
        with self.assertRaisesRegex(m.InvalidEvidence, 'unit'):
            self.audit()

    def test_wrong_unit(self):
        self.mutate_row(lambda r: r['metrics']['time_to_first_token'].update(unit='ns'))
        with self.assertRaisesRegex(m.InvalidEvidence, 'unit'):
            self.audit()

    def test_duplicate_id(self):
        self.mutate_row(lambda r: r['metadata'].update(x_request_id='id-1'))
        with self.assertRaisesRegex(m.InvalidEvidence, 'duplicate'):
            self.audit()

    def test_missing_id(self):
        self.mutate_row(lambda r: r['metadata'].pop('x_request_id'))
        with self.assertRaisesRegex(m.InvalidEvidence, 'ID'):
            self.audit()

    def test_native_failure(self):
        self.rewrite('D-aggregate.json', lambda d: d.update(error_summary=['timeout']))
        with self.assertRaisesRegex(m.InvalidEvidence, 'error summary'):
            self.audit()

    def test_cancelled(self):
        self.mutate_row(lambda r: r['metadata'].update(was_cancelled=True))
        with self.assertRaisesRegex(m.InvalidEvidence, 'cancelled'):
            self.audit()

    def test_http_error(self):
        self.mutate_row(lambda r: r['trace_data'].update(response_status_code=500))
        with self.assertRaisesRegex(m.InvalidEvidence, '200'):
            self.audit()

    def test_population_mismatch(self):
        self.rewrite('D-aggregate.json', lambda d: d['completed_request_count'].update(avg=9))
        with self.assertRaisesRegex(m.InvalidEvidence, 'population'):
            self.audit()

    def test_missing_raw_record(self):
        p = self.root/'D-raw.jsonl'
        p.write_text('\n'.join(p.read_text().splitlines()[1:])+'\n')
        with self.assertRaisesRegex(m.InvalidEvidence, 'ID set'):
            self.audit()

    def test_bad_json_is_not_skipped(self):
        with (self.root/'D-samples.jsonl').open('a') as f:
            f.write('{bad\n')
        with self.assertRaisesRegex(m.InvalidEvidence, 'malformed'):
            self.audit()

    def test_blank_record_is_not_skipped(self):
        with (self.root/'D-samples.jsonl').open('a') as f:
            f.write('\n')
        with self.assertRaisesRegex(m.InvalidEvidence, 'blank'):
            self.audit()

    def test_aggregate_arithmetic_inconsistency(self):
        self.rewrite('D-aggregate.json', lambda d: d['time_to_first_token'].update(p99=101))
        with self.assertRaisesRegex(m.InvalidEvidence, 'arithmetic'):
            self.audit()

    def test_tpot_formula_inconsistency(self):
        self.mutate_row(lambda r: r['metrics']['inter_token_latency'].update(value=11))
        with self.assertRaisesRegex(m.InvalidEvidence, 'TPOT formula'):
            self.audit()

    def test_zero_baseline_denominator(self):
        a = self.audit()
        a['ttft_ms']['p99'] = 0
        with self.assertRaisesRegex(m.InvalidEvidence, 'denominator'):
            m.pair_result(a, a)

    def manifest(self, ttft=60, tpot=7):
        grows = copy.deepcopy(self.rows)
        for row in grows:
            for key, value in [('time_to_first_token', ttft), ('inter_token_latency', tpot),
                               ('decode_duration', 2*tpot), ('request_latency', ttft+2*tpot)]:
                row['metrics'][key]['value'] = value
        self.write_arm('G', grows)
        arms = []
        for i, role in enumerate('DGGDDG'):
            ref = lambda kind: dict(path=f'{role}-{kind}.json' + ('l' if kind in ('samples','raw') else ''),
                                    sha256=m.sha(self.root/(f'{role}-{kind}.json' + ('l' if kind in ('samples','raw') else ''))))
            arms.append(dict(role=role, invocation_id=f'inv-{i}', concurrency=32, dispatch_seconds=600,
                topology='dual_direct' if role=='D' else 'full_gateway', full_cache_enabled=role=='G',
                workload_sha256='a'*64, controller_sha256='b'*64, source_sha256='c'*64,
                backend_sha256='d'*64, binary_sha256='e'*64, config_sha256='f'*64,
                native_samples=ref('samples'), native_aggregate=ref('aggregate'), native_raw=ref('raw')))
        manifest = dict(schema='independent-native-acceptance-v1', synthetic=True, arms=arms)
        path = self.root/'manifest.json'
        path.write_text(json.dumps(manifest))
        return path, manifest

    def test_exact_minimum_boundary_not_stretch(self):
        p, _ = self.manifest()
        result = m.evaluate(p)
        self.assertTrue(result['all_pairs_minimum'])
        self.assertFalse(result['all_pairs_stretch'])
        self.assertEqual(result['formal_acceptance'], 'NOT_EVALUATED')

    def test_exact_stretch_boundary(self):
        p, _ = self.manifest(50, 6)
        self.assertTrue(m.evaluate(p)['all_pairs_stretch'])

    def test_reused_samples_cannot_claim_real_six_arms(self):
        p, manifest = self.manifest()
        manifest['synthetic'] = False
        p.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(m.InvalidEvidence, 'reused native samples'):
            m.evaluate(p)

    def test_resolved_native_duration_disagrees(self):
        p, manifest = self.manifest()
        self.rewrite('D-aggregate.json', lambda d: d['input_config']['phases'][0].update(duration=60))
        for arm in manifest['arms']:
            if arm['role'] == 'D':
                arm['native_aggregate']['sha256'] = m.sha(self.root/'D-aggregate.json')
        p.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(m.InvalidEvidence, 'resolved native shape'):
            m.evaluate(p)

    def test_fail_one_metric(self):
        for ttft, tpot in [(60.001,7), (60,7.001)]:
            p, _ = self.manifest(ttft,tpot)
            self.assertFalse(m.evaluate(p)['all_pairs_minimum'])

    def test_each_pair_required_even_if_other_pairs_excellent(self):
        p, manifest = self.manifest(10,1)
        bad = copy.deepcopy(self.rows)
        sample, aggregate, raw = self.write_arm('bad',bad)
        for key, f in [('native_samples',sample),('native_aggregate',aggregate),('native_raw',raw)]:
            manifest['arms'][2][key] = dict(path=f.name, sha256=m.sha(f))
        p.write_text(json.dumps(manifest))
        result = m.evaluate(p)
        self.assertEqual([x['minimum'] for x in result['pairs']], [True,False,True])
        self.assertFalse(result['all_pairs_minimum'])

    def test_manifest_invalid_cases(self):
        cases = {
            'missing_arm': lambda d: d['arms'].pop(),
            'wrong_order': lambda d: d['arms'][0].update(role='G'),
            'short_arm': lambda d: d['arms'][0].update(dispatch_seconds=60),
            'gateway_B_as_D': lambda d: d['arms'][0].update(topology='gateway_cache_off'),
            'G_cache_off': lambda d: d['arms'][1].update(full_cache_enabled=False),
            'G_binary_drift': lambda d: d['arms'][2].update(binary_sha256='1'*64),
            'G_config_drift': lambda d: d['arms'][2].update(config_sha256='1'*64),
            'workload_drift': lambda d: d['arms'][2].update(workload_sha256='1'*64),
            'missing_binding': lambda d: d['arms'][2].pop('native_raw'),
            'hash_drift': lambda d: d['arms'][2]['native_raw'].update(sha256='0'*64),
            'no_independent_restart': lambda d: d['arms'][2].update(invocation_id='inv-0'),
        }
        for label, change in cases.items():
            with self.subTest(case=label):
                p, manifest = self.manifest()
                change(manifest)
                p.write_text(json.dumps(manifest))
                with self.assertRaises(m.InvalidEvidence):
                    m.evaluate(p)


if __name__ == '__main__':
    unittest.main(verbosity=2)
