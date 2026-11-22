"""Offline8192 fixtures and mocked lifecycle only; no service/native activation."""
from contextlib import contextmanager
import copy
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import miss_diagnostic as driver
import miss_diagnostic_runner as runner


def fixture_inputs(base, count=8194):
    requests, labels = [], []
    for index in range(count):
        cohort = 'NEW' if index % 2 == 0 else 'REPEAT'
        identity = f'{cohort}-{index // 2:05d}'
        requests.append(json.dumps({'session_id': identity, 'payload': {'messages': [
            {'role': 'user', 'content': 'synthetic-' + identity}], 'stream': True}}).encode() + b'\r\n')
        labels.append(json.dumps({'session_id': identity, 'cohort': cohort}).encode() + b'\r\n')
    source, label_source = base / 'source.jsonl', base / 'source-labels.jsonl'
    source.write_bytes(b''.join(requests))
    label_source.write_bytes(b''.join(labels))
    return source, label_source, requests, labels


def write_fixture_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'wt', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row) + '\n')


def fixture_closed_scalar_pair(root):
    from miss_diag_verify import DEPENDENCIES, SCALAR_SCHEMA, SCOPE

    def put(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value) + '\n', encoding='utf-8')

    plans = [{'session_id': identity, 'payload': {'stream': True, 'messages': [
        {'role': 'user', 'content': identity}]}} for identity in ('NEW-0', 'REPEAT-0')]
    write_fixture_jsonl(root / 'requests.jsonl', plans)
    write_fixture_jsonl(root / 'labels.jsonl', [
        {'session_id': plan['session_id'], 'cohort': cohort}
        for plan, cohort in zip(plans, ('NEW', 'REPEAT'))])
    put(root / 'protocol.json', {'scope': SCOPE, 'requests_per_arm': 2, 'scalar_marker_schema': SCALAR_SCHEMA,
        'workload_sha256': hashlib.sha256((root / 'requests.jsonl').read_bytes()).hexdigest(),
        'labels_sha256': hashlib.sha256((root / 'labels.jsonl').read_bytes()).hexdigest()})
    dep = {'mode': '', 'status': '', 'gate': '', 'caller_ns': None, 'gate_wait_ns': None,
           'shared_wait_ns': None, 'work_ns': None, 'remaining_ns': None, 'rpc_started': None, 'rpc_done': None}
    semantic = {'v': 1, 'admission': {'site': '', 'subgate': '', 'wait_ns': None, 'remaining_ns': -1},
                **{name: copy.deepcopy(dep) for name in DEPENDENCIES}}
    semantic['embedding'].update(mode='memo', status='completed', caller_ns=0, rpc_started=False, rpc_done=False)
    gateway = {'v': 1, 'attempts': None, 'upstream_first_visible': None,
               'downstream_first_visible_flush_return': None, 'response_terminal': None,
               'response_terminal_kind': '', 'handler_finalize': {'unix_ns': 1200, 'elapsed_ns': 200}}
    for arm in ('baseline', 'l3'):
        batch = root / 'batches' / ('miss-' + arm)
        put(batch / 'window.json', {'arm': arm, 'state': 'complete', 'finished_at_utc': 'fixture',
            'planned_requests': 2, 'exit_code': 0, 'owned_children_still_alive': []})
        put(batch / 'native/closed.json', {'process_exits': [{'exit_code': 0}]})
        put(batch / 'artifacts/profile_export_aiperf.json', {'is_complete': True,
            'was_cancelled': False, 'error_summary': [], 'request_count': {'avg': 2},
            'completed_request_count': {'avg': 2}, 'request_error_rate': {'avg': 0}})
        traces, raw, logs = [], [], []
        for index, plan in enumerate(plans):
            meta = {'conversation_id': plan['session_id'], 'x_request_id': arm + '-client-' + str(index)}
            headers = {} if arm == 'baseline' else {'X-Request-Id': 'opaque-' + str(index),
                'X-Cache-Status': 'HIT' if index else 'MISS', 'X-Cache-Layer': 'L3' if index else '',
                'X-Cache-Outcome': 'STORED_HIT' if index else 'MISS'}
            traces.append({'metadata': meta, 'trace_data': {'response_headers': headers, 'response_status_code': 200}})
            raw.append({'metadata': meta, 'status': 200, 'payload': plan['payload'], 'start_perf_ns': 100,
                'responses': [{'perf_ns': 110, 'packets': [{'name': 'data', 'value': json.dumps({
                    'choices': [{'delta': {'content': 'A'}, 'finish_reason': None}]})}]},
                    {'perf_ns': 120, 'packets': [{'name': 'data', 'value': json.dumps({
                        'choices': [{'delta': {'content': 'B'}, 'finish_reason': 'stop'}],
                        'usage': {'prompt_tokens': 1, 'completion_tokens': 2, 'total_tokens': 3}})},
                        {'name': 'data', 'value': '[DONE]'}]}]})
            if arm == 'l3':
                logs.append({'msg': 'request', 'request_id': 'opaque-' + str(index), 'status': 200,
                    'cache_status': headers['X-Cache-Status'], 'cache_layer': headers['X-Cache-Layer'],
                    'cache_outcome': headers['X-Cache-Outcome'], 'handler_enter_unix_ns': 1000,
                    'gateway_observation': copy.deepcopy(gateway), 'semantic_observation': copy.deepcopy(semantic)})
        write_fixture_jsonl(batch / 'artifacts/profile_export.jsonl.gz', traces)
        write_fixture_jsonl(batch / 'artifacts/profile_export_raw.jsonl.gz', raw)
        if arm == 'l3':
            log_path = batch / 'native/gateway.stdout.log.gz'
            write_fixture_jsonl(log_path, logs)
    return log_path, logs


class MissDiagnostic(unittest.TestCase):
    def test_closed_full_scalar_pair(self):
        from miss_diag_verify import verify_pair
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture_closed_scalar_pair(root)
            result = verify_pair(root, expected=2)
            self.assertTrue(result['passed'], result['issues'])
            row = result['arms']['l3']['rows'][0]
            self.assertEqual(row['semantic_observation']['admission']['remaining_ns'], -1)
            self.assertIs(row['semantic_observation']['embedding']['rpc_started'], False)
            self.assertIsNone(row['gateway_observation']['attempts'])
            self.assertEqual(result['arms']['l3']['coverage']['fields']['attempt.write_errors']['total'], 0)
            field = result['arms']['l3']['coverage']['fields']['segment.upstream_to_downstream_visible_ns']
            self.assertEqual((field['eligible'], field['observed'], field['eligible_unknown']), (0, 0, 2))

    def test_closed_pair_rejects_bad_gateway_marker(self):
        from miss_diag_verify import verify_pair
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path, logs = fixture_closed_scalar_pair(root)
            logs[0]['gateway_observation']['v'] = 2
            write_fixture_jsonl(path, logs)
            result = verify_pair(root, expected=2)
            self.assertFalse(result['passed'])
            self.assertFalse(result['schema_valid'])
            self.assertIn('scalar_schema:gateway_observation:v1_required', result['issues'])

    def test_closed_pair_rejects_wholly_absent_m8_observer(self):
        from miss_diag_verify import verify_pair
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path, logs = fixture_closed_scalar_pair(root)
            for log in logs:
                log['semantic_observation'] = None
            write_fixture_jsonl(path, logs)
            result = verify_pair(root, expected=2)
            self.assertFalse(result['passed'])
            self.assertIn('semantic_observer_enabled_but_whole_arm_absent', result['issues'])
            self.assertIsNone(result['arms']['l3']['rows'][0]['semantic_observation'])

    def test_closed_pair_rejects_empty_v1_snapshots_as_inactive_observation(self):
        from miss_diag_verify import DEPENDENCIES, verify_pair
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path, logs = fixture_closed_scalar_pair(root)
            for log in logs:
                snapshot = log['semantic_observation']
                snapshot['admission']['remaining_ns'] = None
                for name in DEPENDENCIES:
                    for field, value in snapshot[name].items():
                        snapshot[name][field] = '' if isinstance(value, str) else None
            write_fixture_jsonl(path, logs)
            result = verify_pair(root, expected=2)
            self.assertFalse(result['passed'])
            self.assertIn('semantic_observer_snapshots_have_no_observed_facts', result['issues'])

    def test_only_frozen_revision13_can_dispatch(self):
        for revision in (11, 12, 14, 0, 13.0, True):
            with self.subTest(revision=revision), patch.object(driver, '_execute') as run:
                with self.assertRaisesRegex(ValueError, 'revision13'):
                    driver.execute(revision=revision)
                run.assert_not_called()

    def test_known_m8_reason_without_snapshot_is_incomplete_even_with_other_observation(self):
        from miss_diag_verify import SEMANTIC_REASONS, verify_pair
        for reason in SEMANTIC_REASONS:
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path, logs = fixture_closed_scalar_pair(root)
                logs[0].update(semantic_reason=reason, semantic_observation=None)
                write_fixture_jsonl(path, logs)
                result = verify_pair(root, expected=2)
                self.assertFalse(result['passed'])
                self.assertIn('scalar_schema:semantic_observation:missing_on_known_semantic_path', result['issues'])
                coverage = result['arms']['l3']['coverage']['fields']['semantic_observation.v']
                self.assertEqual((coverage['eligible'], coverage['observed'], coverage['eligible_unknown']), (2, 1, 0))

    def test_unknown_m8_path_missing_snapshot_stays_null_and_unknown(self):
        from miss_diag_verify import verify_pair
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path, logs = fixture_closed_scalar_pair(root)
            logs[0].update(semantic_reason='unproven_private_entry', semantic_observation=None)
            write_fixture_jsonl(path, logs)
            result = verify_pair(root, expected=2)
            self.assertTrue(result['passed'], result['issues'])
            self.assertIsNone(result['arms']['l3']['rows'][0]['semantic_observation'])
            coverage = result['arms']['l3']['coverage']['fields']['semantic_observation.v']
            self.assertEqual((coverage['eligible'], coverage['observed'], coverage['eligible_unknown']), (1, 1, 1))

    def test_admission_rejection_requires_witness_but_never_invents_duration(self):
        from miss_diag_verify import verify_pair
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path, logs = fixture_closed_scalar_pair(root)
            logs[0]['semantic_reason'] = 'stage2_admission_rejected'
            write_fixture_jsonl(path, logs)
            rejected = verify_pair(root, expected=2)
            self.assertFalse(rejected['passed'])
            self.assertIn('scalar_schema:admission_observation:missing_rejection_site_or_subgate', rejected['issues'])
            logs[0]['semantic_observation']['admission'].update(site='embedding', subgate='busy_unobserved', wait_ns=None)
            write_fixture_jsonl(path, logs)
            observed = verify_pair(root, expected=2)
            self.assertTrue(observed['passed'], observed['issues'])
            self.assertIsNone(observed['arms']['l3']['rows'][0]['semantic_observation']['admission']['wait_ns'])
            field = observed['arms']['l3']['coverage']['fields']['semantic.admission.wait_ns']
            self.assertEqual((field['eligible'], field['observed'], field['eligible_unknown']), (1, 0, 1))

    def test_unobserved_shared_worker_rpc_facts_must_stay_null(self):
        from miss_diag_verify import validate_semantic
        with tempfile.TemporaryDirectory() as temp:
            _, logs = fixture_closed_scalar_pair(Path(temp))
            snapshot = logs[0]['semantic_observation']
            for mode in ('speculative', 'refresh_retry'):
                for value in (False, True):
                    with self.subTest(mode=mode, value=value):
                        snapshot['embedding'].update(mode=mode, rpc_started=value, rpc_done=value)
                        self.assertIn('embedding:unobserved_shared_worker_rpc_flags_must_be_null', validate_semantic(snapshot)[1])
                snapshot['embedding'].update(rpc_started=None, rpc_done=None)
                self.assertEqual(validate_semantic(snapshot)[1], [])
                unknown = ('gate_wait_ns', 'shared_wait_ns', 'work_ns')
                if mode == 'speculative':
                    unknown += ('remaining_ns',)
                for field in unknown:
                    with self.subTest(mode=mode, field=field):
                        snapshot['embedding'][field] = 0
                        self.assertIn('embedding:unobserved_shared_worker_duration_must_be_null:' + field,
                                      validate_semantic(snapshot)[1])
                        snapshot['embedding'][field] = None
                if mode == 'speculative':
                    snapshot['embedding']['gate'] = 'acquired'
                    self.assertIn('embedding:speculative_gate_must_be_empty', validate_semantic(snapshot)[1])
                    snapshot['embedding']['gate'] = ''
                else:
                    snapshot['embedding'].update(gate='acquired', remaining_ns=-1)
                    self.assertEqual(validate_semantic(snapshot)[1], [])
                    snapshot['embedding'].update(gate='', remaining_ns=None)
            snapshot['embedding'].update(mode='direct', status='canceled', rpc_started=True, rpc_done=True)
            self.assertEqual(validate_semantic(snapshot)[1], [])

    def test_frozen_gateway_schema_keeps_null_and_true_zero(self):
        from miss_diag_verify import validate_gateway
        access = {'handler_enter_unix_ns': 1000, 'gateway_observation': {
            'v': 1, 'attempts': None, 'upstream_first_visible': None,
            'downstream_first_visible_flush_return': None, 'response_terminal': None,
            'response_terminal_kind': '', 'handler_finalize': {'unix_ns': 1000, 'elapsed_ns': 0}}}
        value, issues = validate_gateway(access)
        self.assertEqual(issues, [])
        self.assertIsNone(value['attempts'])
        self.assertEqual(value['handler_finalize']['elapsed_ns'], 0)
        broken = copy.deepcopy(access)
        del broken['handler_enter_unix_ns']
        self.assertTrue(validate_gateway(broken)[1])
        broken = copy.deepcopy(access)
        broken['gateway_observation']['response_terminal_kind'] = 'invented_delivery_guarantee'
        self.assertTrue(validate_gateway(broken)[1])
        broken = copy.deepcopy(access)
        broken['semantic_trace'] = {'stages': []}
        self.assertIn('full_semantic_trace_present', validate_gateway(broken)[1])

    def test_frozen_m8_schema_negative_remaining_shared_rpc_and_null(self):
        from miss_diag_verify import validate_semantic
        dep = {'mode': '', 'status': '', 'gate': '', 'caller_ns': None, 'gate_wait_ns': None,
               'shared_wait_ns': None, 'work_ns': None, 'remaining_ns': None,
               'rpc_started': None, 'rpc_done': None}
        snapshot = {'v': 1, 'admission': {'site': '', 'subgate': '', 'wait_ns': None, 'remaining_ns': -1},
                    **{name: copy.deepcopy(dep) for name in ('embedding', 'vector', 'rerank')}}
        snapshot['embedding'].update(mode='memo', status='completed', caller_ns=0,
                                     rpc_started=False, rpc_done=False)
        value, issues = validate_semantic(snapshot)
        self.assertEqual(issues, [])
        self.assertEqual(value['admission']['remaining_ns'], -1)
        self.assertEqual(value['embedding']['caller_ns'], 0)
        self.assertIs(value['embedding']['rpc_started'], False)
        self.assertIsNone(value['vector']['work_ns'])
        for key, invalid in (('work_ns', -1), ('rpc_started', 0)):
            broken = copy.deepcopy(snapshot)
            broken['embedding'][key] = invalid
            self.assertTrue(validate_semantic(broken)[1])
        self.assertEqual(validate_semantic(None), (None, []))

    def test_scalar_analyzer_refuses_live_raw_before_any_gzip_read(self):
        from miss_diag_verify import verify_pair
        with tempfile.TemporaryDirectory() as temp:
            with patch('gzip.open', side_effect=AssertionError('live raw must not be read')):
                with self.assertRaises((RuntimeError, ValueError, FileNotFoundError)):
                    verify_pair(Path(temp), expected=8192)

    def test_exact_binary8192_prefix_equal_cohorts_and_hashes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, labels, requests, label_rows = fixture_inputs(root)
            before = source.read_bytes(), labels.read_bytes()
            result = driver.prefix_inputs(source, labels, root / 'requests.jsonl', root / 'labels.jsonl')
            self.assertEqual(result['requests'], 8192)
            self.assertEqual(result['cohorts'], {'NEW': 4096, 'REPEAT': 4096})
            self.assertEqual((root / 'requests.jsonl').read_bytes(), b''.join(requests[:8192]))
            self.assertEqual((root / 'labels.jsonl').read_bytes(), b''.join(label_rows[:8192]))
            self.assertEqual(result['input_sha256'], hashlib.sha256(b''.join(requests[:8192])).hexdigest())
            self.assertEqual((source.read_bytes(), labels.read_bytes()), before)

    def test_short_or_relabelled_prefix_refused_without_recycle(self):
        for count in (8191, 8192):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                source, labels, _, _ = fixture_inputs(root, count)
                if count == 8192:
                    source.write_bytes(source.read_bytes().replace(b'NEW-00000', b'NEW-99999', 1))
                with self.assertRaises(ValueError):
                    driver.prefix_inputs(source, labels, root / 'requests.jsonl', root / 'labels.jsonl')

    def test_installed_native_cli_resolves8192_sequential_c1024_workers16(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'requests.jsonl').write_text('{}\n', encoding='utf-8')
            argv = runner.command({'endpoint': 'http://127.0.0.1:1/v1/chat/completions', 'api_key': '<offline>'},
                                  root, root / 'requests.jsonl', driver.COUNT, driver.CONCURRENCY, driver.WORKERS)
            parsed = driver.validate_native_cli(argv)
            self.assertEqual(parsed['workers'], 16)
            self.assertEqual(parsed['phase']['requests'], 8192)
            self.assertEqual(parsed['phase']['concurrency'], 1024)
            self.assertEqual(parsed['sampling'], 'sequential')
            self.assertIn('--export-http-trace', argv)
            self.assertNotIn('--benchmark-duration', argv)

    def test_new_runner_cannot_fall_back_to_full65536_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            stack = Mock()
            with self.assertRaisesRegex(ValueError, 'bounded8192'):
                runner.run_arm(stack, root, 'l3', root / 'requests.jsonl', {})
            stack.start_arm.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])

    def test_mock_poll_one_http_only_and_timestamped_counters(self):
        stack = Mock()
        stack._ports = {'mock': 42}
        stack._request.return_value = (200, {}, b'\n'.join((
            b'vllm:num_requests_running{model_name="mock",node="a"} 3',
            b'mock:requests_completed_total{node="a"} 14',
            b'mock:requests_failed_total{node="a"} 0',
            b'mock:requests_rejected_total{node="a"} 2')))
        clock = iter((1000000000, 1000000200))
        sample = runner.poll_mock_metrics(stack, lambda: next(clock))
        stack._request.assert_called_once_with('http://127.0.0.1:42/metrics', timeout=2)
        self.assertEqual(sample['mock_poll_begin_unix_ns'], 1000000000)
        self.assertEqual(sample['mock_poll_end_unix_ns'], 1000000200)
        self.assertEqual((sample['mock_running'], sample['mock_completed_total'], sample['mock_failed_total'],
                          sample['mock_rejected_total']), (3, 14, 0, 2))
        self.assertIsNone(sample['mock_flow_balance_arrivals_estimate'])

    def test_missing_or_invalid_counter_and_poll_failure_remain_null(self):
        values = runner.parse_mock_metrics(b'vllm:num_requests_running 0\nmock:requests_failed_total NaN\n')
        self.assertEqual(values['mock_running'], 0)
        self.assertIsNone(values['mock_failed_total'])
        self.assertIsNone(values['mock_completed_total'])
        stack = Mock()
        stack._ports = {'mock': 1}
        stack._request.side_effect = RuntimeError('fixture missing metrics')
        sample = runner.poll_mock_metrics(stack)
        self.assertIn('fixture missing metrics', sample['mock_probe_error'])
        self.assertTrue(all(sample[name] is None for name in runner.MOCK_METRICS))

    def test_auxiliary_response_encoded_and_decoded8mib_caps(self):
        class Response:
            status = 200

            def __init__(self, raw, encoding):
                self.raw, self.headers = raw, {'Content-Encoding': encoding}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size):
                return self.raw[:size]

        stack = driver.MissStack.__new__(driver.MissStack)
        stack.http = Mock()
        stack._redact = lambda value: value
        for raw, encoding in ((b'x' * (driver.BODY_CAP + 1), 'identity'),
                              (gzip.compress(b'x' * (driver.BODY_CAP + 1)), 'gzip')):
            with self.subTest(encoding=encoding):
                stack.http.open.return_value = Response(raw, encoding)
                with self.assertRaisesRegex(RuntimeError, 'exceeds8MiB'):
                    stack._request('http://127.0.0.1:1/metrics')
        raw = gzip.compress(b'original-http-bytes')
        stack.http.open.return_value = Response(raw, 'gzip')
        self.assertEqual(stack._request('http://127.0.0.1:1/metrics')[2], raw)

    def test_actual_observer_flags_must_be_enabled_and_private_config_hash_bound(self):
        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp)
            private = batch / 'native/private/gateway.yaml'
            private.parent.mkdir(parents=True)
            private.write_bytes(b'private-fixture-only\n')
            (batch / 'native/gateway-config-binding.json').write_text(json.dumps(
                {'path': str(private), 'sha256': driver.sha(private)}), encoding='utf-8')
            config = batch / 'native/gateway-config-redacted.json'
            config.write_text(json.dumps({'metrics': driver.OVERLAY}), encoding='utf-8')
            self.assertEqual(driver.verify_actual_config(batch, 'l3')['metrics_overlay'], driver.OVERLAY)
            config.write_text(json.dumps({'metrics': {}}), encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'not enabled'):
                driver.verify_actual_config(batch, 'l3')

    def test_failed_activation_keeps_same_ledger500_and_owned_cleanup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            ledger = root / 'load-ledger.jsonl'
            ledger.write_text(json.dumps({'event': 'LOAD_CHARGED_BEFORE_ACTIVATION', 'charged_seconds': 7210}) + '\n', encoding='utf-8')
            stack = Mock()
            stack.start_dependencies.side_effect = RuntimeError('fixture dependency failure')
            with patch.object(driver.bench, 'BASE', root), \
                    patch.object(driver, 'preflight', return_value={'identity': {}}), \
                    patch.object(driver, 'prefix_inputs', return_value={}), \
                    patch.object(driver, 'freeze_protocol', return_value={}), \
                    patch.object(driver, 'MissStack', return_value=stack), \
                    patch.object(runner, 'ROOT', root), patch.object(runner, 'run_arm') as run:
                self.assertEqual(driver.bench.charged(), 29612)
                with self.assertRaises(RuntimeError):
                    driver._execute(root)
                self.assertEqual(driver.bench.charged(), 30112)
            stack.close.assert_called_once_with()
            run.assert_not_called()
            rows = [json.loads(line) for line in ledger.read_text(encoding='utf-8').splitlines()]
            self.assertEqual(rows[1]['charged_seconds'], 500)
            self.assertEqual(rows[-1]['state'], 'incomplete')

    def test_snapshot_failure_blocks_seal_and_next_arm_even_if_native_success(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            ledger = root / 'load-ledger.jsonl'
            ledger.write_text(json.dumps({'event': 'LOAD_CHARGED_BEFORE_ACTIVATION', 'charged_seconds': 7210}) + '\n', encoding='utf-8')
            batch = root / 'batches/miss-baseline'
            (batch / 'artifacts').mkdir(parents=True)
            (batch / 'window.json').write_text(json.dumps({'state': 'complete', 'exit_code': 0,
                'failure': None, 'snapshot_failure': 'fixture after401'}), encoding='utf-8')
            (batch / 'artifacts/profile_export_aiperf.json').write_text(json.dumps({
                'request_count': {'avg': 8192}, 'completed_request_count': {'avg': 8192},
                'request_error_rate': {'avg': 0}, 'is_complete': True, 'was_cancelled': False,
                'error_summary': []}), encoding='utf-8')
            stack = Mock()
            with patch.object(driver.bench, 'BASE', root), \
                    patch.object(driver, 'preflight', return_value={'identity': {}}), \
                    patch.object(driver, 'prefix_inputs', return_value={}), \
                    patch.object(driver, 'freeze_protocol', return_value={}), \
                    patch.object(driver, 'verify_frozen'), patch.object(driver.bench, 'live_arm_admission'), \
                    patch.object(driver, 'MissStack', return_value=stack), patch.object(runner, 'ROOT', root), \
                    patch.object(runner, 'run_arm') as run, patch.object(driver, 'seal') as seal:
                with self.assertRaisesRegex(RuntimeError, 'incomplete'):
                    driver._execute(root)
            run.assert_called_once()
            seal.assert_not_called()
            stack.close.assert_called_once_with()

    def test_shared_global_guard_and_scoped_consumed_root(self):
        order = []

        @contextmanager
        def guard(scope):
            self.assertEqual(scope, driver.SCOPE)
            order.append('enter')
            yield
            order.append('exit')

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            root = base / 'diagnostic-miss-001'
            root.mkdir()
            with patch.object(driver, 'BASE', base), patch.object(driver.bench, 'dispatch_guard', side_effect=guard), \
                    patch.object(driver, '_execute', side_effect=lambda *args: order.append('dispatch')):
                driver.execute(root)
                self.assertEqual(order, ['enter', 'dispatch', 'exit'])
                (root / 'dispatch-lock.json').write_text('{}', encoding='utf-8')
                with self.assertRaisesRegex(RuntimeError, 'already consumed'):
                    driver.execute(root)
                with self.assertRaises(ValueError):
                    driver.validate_root(base)


if __name__ == '__main__':
    unittest.main()
