"""Non-score Gateway2ms/Gateway8ms acquire-timeout diagnostic; importing starts nothing."""
import argparse
import copy
import hashlib
import gzip
import importlib.metadata
import io
import json
from pathlib import Path
import traceback
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit, urlunsplit
from ruamel.yaml import YAML

import psutil

import bench
import connection_diagnostic as connection
import acquire_timeout_diagnostic_runner as runner
import native_stack
from admission import LIMITS, check
from artifact_storage import seal
from helpers import save, sha, utc
from storage_inventory import frozen_roots, inventory

BASE = Path(__file__).resolve().parent
DEFAULT_ROOT = BASE / 'diagnostic-acquire-001'
ROUND = BASE / 'round-004'
REVISION, COUNT, CONCURRENCY, WORKERS = 15, 8192, 1024, 16
EXPECTED_CANDIDATE_SHA256 = '063a8324d2b8290c92f9ae1e4d6e8e4339b05707928169e7853ce298935bc76e'
OBSERVATION_CONTRACT_READY = True
ROLES = {'control-2ms': 2, 'treatment-8ms': 8}
EXPECTED_BINARY_SHA256 = 'c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e'
EXPECTED_BUILD_RECEIPT_SHA256 = 'af1de18211084cfc4656d2d489f840b496f916ad61f22e2f47d46515ccf6d760'
SCOPE = 'nonscore_acquire_timeout_diagnostic'
CHARGE, FORMAL_HOLD, INHERITED_CHARGED = 500, 14640, 30112
PREDICTION, BODY_CAP = 384 * 1024**2, 8 * 1024**2
PREDICTION_MIB = {'capture_raw_inputs_and_window_audit': 96, 'bounded_timing_snapshots': 32,
                  'bounded_cache_stats_snapshots': 16, 'scalar_details_and_verification': 48,
                  'new_scalar_envelope_increment': 4, 'full_audit_reserve': 112, 'finish_reserve': 64, 'headroom': 12}
OVERLAY = connection.OVERLAY
NEW_SCRIPTS = ('acquire_timeout_diagnostic.py', 'acquire_timeout_diagnostic_runner.py',
               'acquire_timeout_diag_verify.py', 'test_acquire_timeout_diagnostic.py',
               'connection_diagnostic.py', 'diagnostic_runner.py')
SCHEMA_RECEIPTS = {
    'm11-v14-contract-review.json': '847b22679797ea2b560f75cdacc91081ea80edbef71eccdd82e68f785878d313',
    'round-004/m8-observer-freeze-v15.json': 'bb7467045418fef6f16fe84ef3a4016c6565c538c99817acfa75b9c03636bd24',
}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def prefix_inputs(source, labels, destination, labels_destination):
    rows = []
    for path in (source, labels):
        with Path(path).open('rb') as stream:
            prefix = [stream.readline() for _ in range(COUNT)]
        if any(not line or not line.endswith(b'\n') for line in prefix):
            raise ValueError('Frozen8192 prefix is short/incomplete; no recycle allowed')
        rows.append(prefix)
    for index, (raw, label) in enumerate(zip(*rows, strict=True)):
        item, metadata = json.loads(raw), json.loads(label)
        cohort = 'NEW' if index % 2 == 0 else 'REPEAT'
        identity = f'{cohort}-{index // 2:05d}'
        if item.get('session_id') != identity or metadata.get('session_id') != identity or metadata.get('cohort') != cohort:
            raise ValueError('Frozen8192 prefix identity/cohort mismatch')
    for path, content in zip((destination, labels_destination), rows, strict=True):
        with Path(path).open('xb') as stream:
            stream.writelines(content)
    return {'requests': COUNT, 'cohorts': {'NEW': COUNT // 2, 'REPEAT': COUNT // 2},
            'input_sha256': sha(Path(destination)), 'labels_sha256': sha(Path(labels_destination)),
            'selection': 'Mechanical first8192 original binary lines; same order/bytes, no shuffle, duration, pool or recycle'}


def validate_native_cli(argv):
    from aiperf.cli_commands.profile import app
    from aiperf.config.flags.resolver import resolve_config
    _, bound, unused = app.parse_args(argv[2:], exit_on_error=False, print_error=False)
    cli = bound.arguments['cli_config']
    cfg = resolve_config(cli, cli.config_file).benchmark
    phases, dataset = cfg.get_profiling_phases(), cfg.get_default_dataset()
    if (unused or len(phases) != 1 or str(phases[0].type) != 'concurrency'
            or phases[0].requests != COUNT or phases[0].concurrency != CONCURRENCY
            or phases[0].duration is not None or phases[0].sessions is not None
            or phases[0].prefill_concurrency is not None or cfg.runtime.workers != WORKERS
            or str(dataset.format) != 'mooncake_trace' or str(dataset.sampling) != 'sequential'
            or cli.disable_auto_fixed_schedule is not True or str(dataset.cache_bust.target) != 'none'):
        raise RuntimeError('Native8192/C1024/16 sequential count-only CLI contract changed')
    return {'phase': phases[0].model_dump(mode='json', exclude_none=True), 'workers': cfg.runtime.workers,
            'format': str(dataset.format), 'sampling': str(dataset.sampling), 'offline_only': True}


def collection_sources():
    old = read(BASE / 'round-002/screen/protocol.json')
    # The explicit, independently reviewed window-failure collector gate replaced
    # old bench.py. Preserve that old protocol; freeze the current collector here.
    scripts = {name: digest for name, digest in old['script_sha256'].items() if name != 'bench.py'}
    bench.verify_scripts({'script_sha256': scripts,
                          'native_export_source_sha256': old['native_export_source_sha256']})
    review = read(BASE / 'round-003/collector-gate-review-v2.json')
    if review.get('accepted') is not True:
        raise RuntimeError('Current closed-window collector gate has no independent acceptance')
    if sha(BASE / 'bench.py') != '6d5b550fe7a2cf1050f899797a36c38c1515112bfd9b4498adf6e8402717d8d7':
        raise RuntimeError('Reviewed collector gate changed')
    if sha(BASE / 'requests.jsonl') != old['workload_sha256'] or sha(BASE / 'labels.jsonl') != old['labels_sha256']:
        raise RuntimeError('Original frozen workload/labels changed')
    scripts['bench.py'] = sha(BASE / 'bench.py')
    return old, scripts


def verify_identity(root, folder=ROUND):
    folder = Path(folder).resolve(strict=True)
    if folder != ROUND.resolve(strict=True):
        raise ValueError('Only the owned round-004 canonical candidate is authorized')
    if not EXPECTED_CANDIDATE_SHA256 or not EXPECTED_BINARY_SHA256 or not EXPECTED_BUILD_RECEIPT_SHA256 or not OBSERVATION_CONTRACT_READY:
        raise RuntimeError(f'Revision{REVISION} candidate/build identity has not been frozen for dispatch')
    if sha(folder / f'candidate-v{REVISION}.json') != EXPECTED_CANDIDATE_SHA256:
        raise RuntimeError(f'Frozen revision{REVISION} candidate receipt identity changed')
    candidate = bench.verify_candidate(folder, REVISION)
    sealed = read(folder / f'candidate-v{REVISION}.json')
    receipt_path = folder / f'build-receipt-v{REVISION}.json'
    if sha(receipt_path) != EXPECTED_BUILD_RECEIPT_SHA256:
        raise RuntimeError('Frozen canonical build receipt identity changed')
    receipt = read(receipt_path)
    binary, build = receipt.get('binary', {}), receipt.get('build', {})
    path = Path(binary.get('path', '')).resolve(strict=True)
    path.relative_to(folder)
    if (receipt.get('source_files') != sealed['source_files']
            or receipt.get('source_before') != sealed['source_files'] or receipt.get('source_after') != sealed['source_files']
            or receipt.get('candidate_receipt_sha256') != EXPECTED_CANDIDATE_SHA256
            or receipt.get('source_commit') != sealed['source_commit']
            or sealed.get('revision') != REVISION or not sealed['source_files']
            or path != Path(sealed['binary']['path']).resolve(strict=True)
            or binary.get('sha256') != EXPECTED_BINARY_SHA256
            or binary.get('sha256') != candidate['binary']['sha256'] or sha(path) != binary.get('sha256')
            or type(build.get('exit_code')) is not int or build.get('exit_code') != 0 or not build.get('command')
            or build.get('environment', {}).get('CGO_ENABLED') != '0'
            or str(build.get('environment', {}).get('GOMAXPROCS')) != '4'):
        raise RuntimeError(f'Acquire diagnostic build not bound to independently reviewed revision{REVISION}')
    native_stack.ASSETS['gateway'] = (path, binary['sha256'])
    if native_stack.ASSETS['mock'][1] != '9ae942ffad5c35d32fde7824b6c379d620fa81cbf55a8da7135c5845134ce1b7':
        raise RuntimeError('Frozen Mock binary identity changed')
    return {'candidate': candidate, 'revision': REVISION, 'candidate_folder': str(folder),
            'diagnostic_binary': binary, 'build_receipt_sha256': sha(receipt_path),
            'source_files': sealed['source_files'], 'source_commit': sealed['source_commit'],
            'source_root': sealed['source_root']}


def verify_controller_review(root):
    receipt = read(root / 'controller-review.json')
    expected = {name: sha(BASE / name) for name in NEW_SCRIPTS[:4]}
    if (receipt.get('accepted') is not True or receipt.get('script_sha256') != expected
            or receipt.get('candidate_receipt_sha256') != EXPECTED_CANDIDATE_SHA256):
        raise RuntimeError('New controller has no matching independent acceptance')
    return sha(root / 'controller-review.json')


def build_temp_state(folder):
    receipt = read(Path(folder) / f'build-receipt-v{REVISION}.json')
    path = Path(receipt['build']['environment']['GOTMPDIR']).resolve()
    path.relative_to(BASE.resolve(strict=True))
    empty = not path.exists() or path.is_dir() and not any(path.iterdir())
    return {'path': str(path), 'empty_or_cleaned': empty, 'at_utc': utc()}


def scalar_schema_bindings(identity):
    source = Path(identity['source_root'])
    result = {'owner_receipts': {}, 'contracts': {}}
    for name, expected in SCHEMA_RECEIPTS.items():
        if sha(BASE / name) != expected:
            raise RuntimeError('Frozen scalar owner receipt changed: ' + name)
        result['owner_receipts'][name] = {'path': str(BASE / name), 'sha256': expected}
    for name in ('docs/interfaces/api.md', 'docs/interfaces/cache.md'):
        expected = identity['source_files'][name]
        if sha(source / name) != expected:
            raise RuntimeError('Frozen scalar public contract changed: ' + name)
        result['contracts'][name] = {'path': str(source / name), 'sha256': expected}
    return result


def preflight(root, folder=ROUND):
    if sum(PREDICTION_MIB.values()) * 1024**2 != PREDICTION:
        raise RuntimeError('Full diagnostic forecast breakdown mismatch')
    identity = verify_identity(root, folder)
    controller_review = verify_controller_review(root)
    staging = build_temp_state(folder)
    if staging['empty_or_cleaned'] is not True:
        raise RuntimeError('Canonical build/check temporary staging is still occupied; native collection cannot overlap')
    scalar_schema_bindings(identity)
    collection_sources()
    snap = inventory(frozen_roots(BASE / 'constraints-audit.json'))
    charged = bench.charged()
    if snap['errors'] or charged < INHERITED_CHARGED:
        raise RuntimeError('Incomplete inventory or inherited load ledger regression')
    verdict = check(logical_bytes=snap['logical_bytes'], allocated_bytes=snap['allocated_bytes'],
        projected_bytes=2 * PREDICTION, available_memory_bytes=psutil.virtual_memory().available,
        free_disk_bytes=psutil.disk_usage(BASE.anchor).free, charged_seconds=charged,
        reserved_seconds=FORMAL_HOLD + CHARGE, candidate_slots_consumed=3, candidate_slot=3)
    verdict.update(at_utc=utc(), scope=SCOPE, identity=identity, inventory=snap, charged_seconds=charged,
        pair_charge_seconds=CHARGE, formal_hold_seconds=FORMAL_HOLD, prediction_bytes_per_arm=PREDICTION,
        audit_finish_included_bytes=LIMITS['audit_reserve_bytes'] + LIMITS['finish_reserve_bytes'],
        prediction_breakdown_mib=PREDICTION_MIB,
        controller_review_sha256=controller_review, resource_phase='collection_after_canonical_build_and_checks',
        build_staging=staging, canonical_and_completed_temp_already_in_actual_stock=True,
        score_eligible=False, formal_acceptance=False)
    if PREDICTION >= LIMITS['arm_early_bytes']:
        raise RuntimeError('Per-arm forecast exceeds inherited early line')
    save(root / 'admission.json', verdict)
    if verdict['admitted'] is not True:
        raise RuntimeError('Acquire diagnostic admission denied: ' + repr(verdict['failures']))
    return verdict


class AcquireStack(connection.DiagnosticStack):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.role_base_template = copy.deepcopy(self.template)
        self.role = None
        self.expected_config_identity = None

    def set_role(self, role):
        if role not in ROLES or self._arm is not None:
            raise RuntimeError('Invalid role or an existing Gateway arm')
        self.role = role
        self.template = role_template(self.role_base_template, role)

    def _request(self, url, body=None, api_key=None, timeout=15, method=None):
        # Same auxiliary request/body/auth protocol as NativeStack. Bounds only;
        # native AIPerf requests, SSE, metrics processors and trace are untouched.
        headers = {'Content-Type': 'application/json'}
        if api_key:
            headers['Authorization'] = 'Bearer ' + api_key
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.http.open(request, timeout=timeout) as response:
                raw = response.read(BODY_CAP + 1)
                status, response_headers = response.status, dict(response.headers)
                encoding = response.headers.get('Content-Encoding', 'identity').lower()
            if len(raw) > BODY_CAP:
                raise RuntimeError('Auxiliary HTTP encoded response exceeds8MiB')
            if encoding == 'gzip':
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
                    if len(compressed.read(BODY_CAP + 1)) > BODY_CAP:
                        raise RuntimeError('Auxiliary HTTP decoded response exceeds8MiB')
            elif encoding not in ('identity', ''):
                raise RuntimeError('Unsupported auxiliary Content-Encoding')
            return status, response_headers, raw  # Original response bytes preserved.
        except urllib.error.HTTPError as error:
            raw = error.read(BODY_CAP + 1)
            raise RuntimeError(self._redact(f'HTTP {error.code} {url}: {raw[:1200].decode("utf-8", "replace")}')) from None

    def start_arm(self, arm, outdir, case_id):
        if arm != 'l3' or self.role not in ROLES:
            raise ValueError('Both policy roles require a real L3 Gateway')
        result = super().start_arm(arm, outdir, case_id)
        actual = verify_actual_config(Path(outdir), self.role)
        if self.expected_config_identity is not None and actual['normalized_config_sha256'] != self.expected_config_identity:
            raise RuntimeError('Role config differs beyond timeout and declared fresh-instance identities')
        return result

    def capture_cache(self, outdir, tag):
        if tag not in ('before', 'after'):
            raise ValueError('Cache Stats capture is pre/post only')
        directory = self._inside(outdir) / 'native'
        receipt = {'scope': 'pre_and_post', 'capture_phase': tag, 'role': self.role,
                   'auth_class': 'owned_private_admin_key', 'body_cap_bytes': BODY_CAP, 'passed': False,
                   'poll_begin_unix_ns': None, 'poll_end_unix_ns': None}
        raw = b''
        try:
            private = directory / 'private/gateway.yaml'
            with private.open(encoding='utf-8') as stream:
                config = self.yaml.load(stream)
            keys = config.get('auth', {}).get('admin_api_keys', [])
            business = config.get('auth', {}).get('api_keys', [])
            if not keys or any(not isinstance(key, str) or not key or key in business for key in keys):
                raise RuntimeError('Private admin key absent/invalid; business-key fallback forbidden')
            receipt['poll_begin_unix_ns'] = time.time_ns()
            try:
                status, headers, raw = self._request(f"http://127.0.0.1:{self._ports['gateway']}/debug/cache",
                                                   api_key=keys[0], timeout=10, method='GET')
                receipt['http_status'] = status
            finally:
                receipt['poll_end_unix_ns'] = time.time_ns()
            if status != 200:
                raise RuntimeError('Cache Stats HTTP status ' + str(status))
            encoding = {k.lower(): v for k, v in headers.items()}.get('content-encoding', 'identity').lower()
            if encoding == 'gzip':
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
                    decoded = compressed.read(BODY_CAP + 1)
            elif encoding in ('identity', ''):
                decoded = raw
            else:
                raise RuntimeError('Unsupported cache Stats Content-Encoding')
            if len(raw) > BODY_CAP or len(decoded) > BODY_CAP:
                raise RuntimeError('Cache Stats response exceeds8MiB')
            if not isinstance(json.loads(decoded), dict):
                raise RuntimeError('Cache Stats JSON object required')
            path = directory / f'cache-stats-{tag}.json'
            with path.open('xb') as stream:
                stream.write(decoded)
            receipt.update(passed=True, path=str(path), sha256=sha(path), encoded_bytes=len(raw), decoded_bytes=len(decoded))
        except Exception as error:
            path = directory / f'cache-stats-{tag}.partial'
            with path.open('xb') as stream:
                stream.write(raw[:BODY_CAP])
            receipt.update(error=self._redact(str(error)), partial_path=str(path), partial_sha256=sha(path))
        self._write(directory / f'cache-stats-capture-{tag}.json', receipt)
        if not receipt['passed']:
            raise RuntimeError('Bounded administrative cache Stats capture failed; partial retained')

    def snapshot(self, outdir, tag):
        result = super().snapshot(outdir, tag)
        if tag in ('before', 'after') and self._arm['arm'] == 'l3':
            self.capture_cache(outdir, tag)
        return result


def role_template(template, role):
    if role not in ROLES:
        raise ValueError('Unsupported acquire-timeout role')
    result = copy.deepcopy(template)
    result['cache']['l3']['acquire_timeout_ms'] = ROLES[role]
    return result


def normalized_authority(value, port, role):
    if type(port) is not int or not 1 <= port <= 65535:
        raise RuntimeError('Owned fresh endpoint port is invalid: ' + role)
    explicit_scheme = '://' in value
    parsed = urlsplit(value if explicit_scheme else '//' + value)
    if parsed.hostname != '127.0.0.1' or parsed.port != port or parsed.username is not None or parsed.password is not None:
        raise RuntimeError('Endpoint authority does not match owned fresh role: ' + role)
    result = urlunsplit((parsed.scheme, '<fresh-' + role + '-authority>', parsed.path, parsed.query, parsed.fragment))
    return result if explicit_scheme else result.removeprefix('//')


def normalized_config(config, ports):
    result = copy.deepcopy(config)
    if result['server']['listen'] != '127.0.0.1:' + str(ports['gateway']):
        raise RuntimeError('Gateway listen does not match owned fresh port')
    result['server']['listen'] = '<fresh-listen>'
    auth = result['auth']
    tenant_keys = auth.get('key_tenants', {})
    if any(key not in auth.get('api_keys', []) for key in tenant_keys):
        raise RuntimeError('Unknown business-key tenant alias')
    auth['key_tenants'] = {str(index): tenant_keys.get(key) for index, key in enumerate(auth.get('api_keys', []))}
    for key in ('api_keys', 'admin_api_keys'):
        auth[key] = ['<fresh-' + key + '-' + str(index) + '>' for index in range(len(auth.get(key, [])))]
    for model in result['models']:
        for endpoint in model['endpoints']:
            endpoint['url'] = normalized_authority(endpoint['url'], ports['mock'], 'mock')
    l3 = result['cache']['l3']
    l3['acquire_timeout_ms'] = '<declared-role-policy>'
    for role in ('embedding', 'reranker'):
        l3[role]['endpoint'] = normalized_authority(l3[role]['endpoint'], ports[role], role)
    l3['vector_store']['address'] = normalized_authority(l3['vector_store']['address'], ports['qdrant_http'], 'vector')
    l3['vector_store']['collection'] = '<fresh-collection>'
    return result


def verify_actual_config(batch, role):
    if role not in ROLES:
        raise ValueError('Only the two Gateway policy roles are authorized')
    directory = batch / 'native'
    binding = read(directory / 'gateway-config-binding.json')
    private = Path(binding['path']).resolve(strict=True)
    private.relative_to(directory.resolve(strict=True))
    if sha(private) != binding['sha256']:
        raise RuntimeError('Actual private gateway config changed')
    with private.open(encoding='utf-8') as stream:
        actual = YAML(typ='safe').load(stream)
    for key, expected in OVERLAY.items():
        if actual.get('metrics', {}).get(key) != expected:
            raise RuntimeError('Required actual observer config not enabled: ' + key)
    l3 = actual.get('cache', {}).get('l3', {})
    if (l3.get('acquire_timeout_ms') != ROLES[role] or l3.get('max_concurrent_queries') != 4
            or l3.get('profile_queue_capacity') != 1024 or l3.get('vector_store', {}).get('search_concurrency') != 32):
        raise RuntimeError('Actual timeout or unchanged four-slot dependency capacity mismatch')
    redactor = native_stack.NativeStack.__new__(native_stack.NativeStack)
    auth = actual.get('auth', {})
    redactor._secrets = list(auth.get('api_keys', [])) + list(auth.get('admin_api_keys', []))
    if redactor._redact(actual) != read(directory / 'gateway-config-redacted.json'):
        raise RuntimeError('Redacted view does not match hash-bound actual config')
    ports = read(directory / 'ready.json')['ports']
    normalized = json.dumps(normalized_config(actual, ports), sort_keys=True, separators=(',', ':')).encode()
    return {'arm': 'l3', 'role': role, 'acquire_timeout_ms': ROLES[role],
            'normalized_config_sha256': hashlib.sha256(normalized).hexdigest(), 'private_config_sha256': binding['sha256'],
            'redacted_config_sha256': sha(directory / 'gateway-config-redacted.json'), 'metrics_overlay': OVERLAY}


def freeze_protocol(root, admission, prefix):
    from acquire_timeout_diag_verify import SCALAR_SCHEMA, SLOT_STATS_SCHEMA
    old, scripts = collection_sources()
    scripts.update({name: sha(BASE / name) for name in NEW_SCRIPTS})
    inputs = root / 'requests.jsonl'
    argv = runner.command({'endpoint': 'http://127.0.0.1:1/v1/chat/completions', 'api_key': '<offline>'},
                          root / 'batches/acquire-control-2ms', inputs, COUNT, CONCURRENCY, WORKERS)
    resolved = validate_native_cli(argv)
    protocol = {'schema': 'native_acquire_timeout_diagnostic_v1', 'scope': SCOPE, 'at_utc': utc(),
        'requests_per_arm': COUNT, 'capacity': CONCURRENCY, 'concurrency': CONCURRENCY, 'workers': WORKERS,
        'roles': ROLES, 'sequence': list(ROLES), 'both_transports': 'l3_gateway',
        'preregistered_guards': {'errors': 0, 'NEW_reuse': 0, 'L1_L2_MERGED': 0},
        'preregistered_observations': 'Real L3 HIT, TTFT, all-request arithmetic mean TPOT, valid Mock output units/observed span, NEW subgroup, backend running/completed/failed/rejected and selected M8 Stats. Queue transfer alone is not improvement.',
        'score_eligible': False, 'formal_acceptance': False, 'screen_replacement': False,
        'planned_cohorts': prefix['cohorts'], 'input_file': str(inputs), 'labels_file': str(root / 'labels.jsonl'),
        'input_sha256': prefix['input_sha256'], 'workload_sha256': prefix['input_sha256'],
        'labels_sha256': prefix['labels_sha256'], 'prefix_selection': prefix['selection'],
        'parent_full_input_sha256': old['workload_sha256'], 'parent_full_labels_sha256': old['labels_sha256'],
        'candidate': admission['identity'], 'configuration_overlay': {'metrics': OVERLAY, 'cache.l3.acquire_timeout_ms_by_role': ROLES},
        'native_cli': argv, 'native_cli_resolved': resolved, 'script_sha256': scripts,
        'native_export_source_sha256': old['native_export_source_sha256'],
        'aiperf_version': importlib.metadata.version('aiperf'), 'limits': LIMITS,
        'prediction_bytes_per_arm': PREDICTION, 'pair_charge_seconds': CHARGE, 'formal_hold_seconds': FORMAL_HOLD,
        'source_snapshot': 'Same four frozen primes, fresh Gateway process/collection per role, control2ms then treatment8ms, no pool prewarm',
        'native_limits': {'http_connection_limit_per_worker': 384, 'zmq_callback_limit': 1024,
                          'configured_limits_are_not_observed_sustained_concurrency': True},
        'assets': {name: {'path': str(path), 'sha256': digest} for name, (path, digest) in native_stack.ASSETS.items()},
        'debug_capture': {'scope': 'pre_and_post', 'timing_auth': 'business', 'cache_stats_auth': 'admin_only', 'body_cap_bytes': BODY_CAP},
        'mock_counter_poll': 'Same existing metrics HTTP read; running/completed/failed/rejected + begin/end epoch. Missing null; no arrival inference before counter semantics verified.',
        'scalar_marker_schema': SCALAR_SCHEMA,
        'slot_stats_schema': SLOT_STATS_SCHEMA,
        'scalar_schema_bindings': scalar_schema_bindings(admission['identity']),
        'full_semantic_trace': 'Existing disabled/test-only gate unchanged; scalar observers only',
        'no_new_client_hook_or_http_headers_or_payload_changes': True,
        'statistics': 'Native+independent integrity only; actual HTTP avg/peak/span remain observed; no score/target comparison'}
    save(root / 'protocol.json', protocol)
    save(root / 'workload-audit.json', {'schema': 'mechanical_frozen_first8192_v1', **prefix})
    return protocol


def verify_frozen(root, protocol):
    if psutil.virtual_memory().available < LIMITS['memory_floor_bytes'] + LIMITS['next_action_memory_reserve_bytes']:
        raise RuntimeError('Inherited memory floor plus512MiB next-action reserve unavailable')
    identity = verify_identity(root, protocol['candidate']['candidate_folder'])
    if verify_controller_review(root) != read(root / 'admission.json')['controller_review_sha256']:
        raise RuntimeError('Independent controller acceptance changed')
    if scalar_schema_bindings(identity) != protocol['scalar_schema_bindings']:
        raise RuntimeError('Frozen scalar contract/owner bindings changed')
    collection_sources()
    bench.verify_scripts(protocol)
    if (sha(root / 'requests.jsonl') != protocol['input_sha256']
            or sha(root / 'labels.jsonl') != protocol['labels_sha256']
            or sha(Path(protocol['candidate']['candidate_folder']) / f'build-receipt-v{REVISION}.json') != protocol['candidate']['build_receipt_sha256']):
        raise RuntimeError('Frozen acquire prefix/build receipt changed')


def _execute(root, folder=ROUND):
    admission = preflight(root, folder)
    with (root / 'dispatch-lock.json').open('x', encoding='utf-8') as stream:
        json.dump({'scope': SCOPE, 'at_utc': utc(), 'identity': admission['identity']}, stream)
    prefix = prefix_inputs(BASE / 'requests.jsonl', BASE / 'labels.jsonl', root / 'requests.jsonl', root / 'labels.jsonl')
    protocol = freeze_protocol(root, admission, prefix)
    state = {'scope': SCOPE, 'state': 'preparing', 'completed_windows': 0, 'expected_windows': 2,
             'started_at_utc': utc(), 'score_eligible': False}
    stack = None
    bench.event(event='LOAD_CHARGED_BEFORE_ACTIVATION', phase=SCOPE, path=str(root),
        charged_seconds=CHARGE, charged_total_seconds=bench.charged() + CHARGE,
        rule='Two240s outer+10s arms, precharged500, failures never refunded; formal hold14640 unchanged')
    try:
        runner.ROOT = root
        stack = AcquireStack(root, capacity=CONCURRENCY)
        stack.start_dependencies()
        config_identity = None
        for role in ROLES:
            verify_frozen(root, protocol)
            case = 'acquire-' + role
            bench.live_arm_admission(root, case, PREDICTION)
            runner.run_arm(stack, root, role, root / 'requests.jsonl', state, pilot=True)
            batch = root / 'batches' / case
            bench.native_complete(batch, COUNT)  # Includes complete/failure/snapshot/exit controller gate.
            config = verify_actual_config(batch, role)
            if config_identity is not None and config_identity != config['normalized_config_sha256']:
                raise RuntimeError('Policy pair differs beyond timeout and declared fresh-instance identities')
            config_identity = config['normalized_config_sha256']
            stack.expected_config_identity = config_identity
            save(batch / 'observer-config-verification.json', config)
            bench.final_resources(batch)
            verify_frozen(root, protocol)
            seal(batch)
            bench.independent_window(batch, 'l3', COUNT)
            bench.final_resources(batch)
            verify_frozen(root, protocol)
            config = verify_actual_config(batch, role)
            if config_identity is not None and config_identity != config['normalized_config_sha256']:
                raise RuntimeError('Closed role config normalization changed')
            config_identity = config['normalized_config_sha256']
            state['completed_windows'] += 1
            save(root / 'checkpoint.json', state)
        state['state'] = 'windows_closed'
    except Exception as error:
        state.update(state='incomplete', failure=repr(error), traceback=traceback.format_exc())
    finally:
        if stack is not None:
            try:
                stack.close()
                state['cleanup'] = 'Owned process exit observed; semantic drain unverified'
            except Exception as error:
                state.update(state='incomplete', cleanup_failure=repr(error))
        state['finished_at_utc'] = utc()
        save(root / 'checkpoint.json', state)
        bench.event(event='PHASE_CLOSED', phase=SCOPE, path=str(root), state=state['state'],
                    failure=state.get('failure'), completed_windows=state['completed_windows'])
    if state['state'] != 'windows_closed':
        raise RuntimeError('Acquire diagnostic incomplete; charge and partial evidence retained: ' + repr(state))
    try:
        from acquire_timeout_diag_verify import verify_pair
        result = verify_pair(root, expected=COUNT)
        save(root / 'acquire-observation-verification.json', result)
        config_identity = None
        for role in ROLES:
            batch = root / 'batches' / ('acquire-' + role)
            bench.final_resources(batch)
            config = verify_actual_config(batch, role)
            if config_identity is not None and config_identity != config['normalized_config_sha256']:
                raise RuntimeError('Final policy-pair config identity mismatch')
            config_identity = config['normalized_config_sha256']
        verify_frozen(root, protocol)
        if result.get('passed') is not True:
            raise RuntimeError('Closed scalar observation evidence failed independent verification')
        state.update(state='complete', capture_integrity=True, scalar_causal_acceptance='not_granted')
    except Exception as error:
        state.update(state='incomplete', failure=repr(error))
        raise
    finally:
        save(root / 'checkpoint.json', state)
    return state


def validate_root(root):
    root = Path(root).resolve(strict=True)
    if root != (BASE / 'diagnostic-acquire-001').resolve():
        raise ValueError('Only explicitly owned diagnostic-acquire-001 is authorized')
    if (root / 'dispatch-lock.json').exists():
        raise RuntimeError('Acquire dispatch already consumed; never reset failed evidence or budget')
    return root


def execute(root=DEFAULT_ROOT, folder=ROUND, revision=REVISION):
    if type(revision) is not int or revision != REVISION:
        raise ValueError(f'Only the explicitly frozen revision{REVISION} is authorized')
    root = validate_root(root)
    with bench.dispatch_guard(SCOPE):
        return _execute(validate_root(root), folder)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preflight', 'run'))
    parser.add_argument('--root', type=Path, default=DEFAULT_ROOT)
    parser.add_argument('--round', type=Path, default=ROUND)
    parser.add_argument('--revision', type=int, choices=(REVISION,), default=REVISION)
    args = parser.parse_args()
    root = validate_root(args.root)
    if args.action == 'preflight':
        with bench.dispatch_guard('preflight-' + SCOPE):
            result = preflight(validate_root(root), args.round)
    else:
        result = execute(root, args.round, args.revision)
    print(json.dumps({'scope': SCOPE, 'state': result.get('state'), 'admitted': result.get('admitted'),
                      'score_eligible': False}), flush=True)
