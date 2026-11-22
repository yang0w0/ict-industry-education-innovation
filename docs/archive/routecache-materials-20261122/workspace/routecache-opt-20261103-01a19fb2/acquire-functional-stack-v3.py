"""Short owned stack layout and generic bounded auxiliary-error evidence."""
import hashlib
import json
from pathlib import Path
import copy
from ruamel.yaml import YAML

from acquire_timeout_diagnostic_v2 import AcquireStack, BoundedHTTPFailure, BODY_CAP, decode_bounded
import acquire_timeout_diagnostic_v2 as frozen
from native_stack import NativeStack, ASSETS


def verify_actual_config_v3(batch, role):
    if role not in frozen.ROLES:
        raise ValueError('Only actual L3 policy roles are authorized')
    directory = Path(batch) / 'native'
    binding = frozen.read(directory / 'gateway-config-binding.json')
    private = Path(binding['path']).resolve(strict=True)
    private.relative_to(directory.resolve(strict=True))
    if frozen.sha(private) != binding['sha256']:
        raise RuntimeError('Actual private gateway config changed')
    with private.open(encoding='utf-8') as stream: actual = YAML(typ='safe').load(stream)
    for key, expected in frozen.OVERLAY.items():
        if actual.get('metrics', {}).get(key) != expected:
            raise RuntimeError('Actual private observer flags mismatch')
    l3 = actual['cache']['l3']
    if (l3.get('acquire_timeout_ms') != frozen.ROLES[role] or l3.get('max_concurrent_queries') != 4
            or l3.get('profile_queue_capacity') != 1024 or l3.get('vector_store', {}).get('search_concurrency') != 32):
        raise RuntimeError('Actual private policy/resource mismatch')
    # NativeStack generated key_tenants in API-key sequence order; YAML sorted
    # mapping keys, and multiple masked keys collide. Reconstruct that exact
    # producer order instead of dropping or loosening any tenant field.
    produced = copy.deepcopy(actual); auth = produced['auth']; tenants = auth.get('key_tenants', {})
    if set(tenants) != set(auth['api_keys']):
        raise RuntimeError('Actual business-key tenant membership mismatch')
    template_path, template_hash = ASSETS['business_template']
    if frozen.sha(template_path) != template_hash:
        raise RuntimeError('Frozen business template identity changed')
    with template_path.open(encoding='utf-8') as stream: template = YAML(typ='safe').load(stream)
    original = template['auth']
    expected_tenants = [original.get('key_tenants', {}).get(key, 'test-tenant-a') for key in original['api_keys']]
    if [tenants[key] for key in auth['api_keys']] != expected_tenants:
        raise RuntimeError('Actual API-key index to tenant association differs from frozen template')
    auth['key_tenants'] = {key: tenants[key] for key in auth['api_keys']}
    redactor = NativeStack.__new__(NativeStack)
    redactor._secrets = list(auth['api_keys']) + list(auth.get('admin_api_keys', []))
    if redactor._redact(produced) != frozen.read(directory / 'gateway-config-redacted.json'):
        raise RuntimeError('Redacted view differs from exact reconstructed producer config')
    normalized = json.dumps(frozen.normalized_config(actual, frozen.read(directory / 'ready.json')['ports']),
                            sort_keys=True, separators=(',', ':')).encode()
    return {'arm': 'l3', 'role': role, 'acquire_timeout_ms': frozen.ROLES[role],
        'private_config_sha256': binding['sha256'], 'redacted_config_sha256': frozen.sha(directory / 'gateway-config-redacted.json'),
        'normalized_config_sha256': hashlib.sha256(normalized).hexdigest(), 'metrics_overlay': frozen.OVERLAY,
        'tenant_mask_order': 'reconstructed from actual API-key sequence, all fields still compared'}


class FunctionalStackV3(AcquireStack):
    def __init__(self, root, capacity=1024, base_name='nc'):
        if base_name not in ('nc', 'nt'):
            raise ValueError('Only declared short owned stack bases nc/nt are allowed')
        super().__init__(root, capacity=capacity, base_name='native-stack')
        source = self.base.resolve(strict=True)
        target = (self.root / base_name).resolve()
        source.relative_to(self.root); target.relative_to(self.root)
        expected = {'user-steering.json', 'source-trace.jsonl', 'asset-verification.json'}
        if (source.name != 'native-stack' or target.exists() or set(item.name for item in source.iterdir()) != expected
                or any(not item.is_file() or item.is_symlink() for item in source.iterdir())):
            raise RuntimeError('Fresh constructor directory identity mismatch; no rename permitted')
        source.rename(target)  # Exact newly-created owned metadata directory, before any process starts.
        self.base = target
        self._aux_body_bytes = 0
        self._aux_sequence = 0

    def start_arm(self, arm, outdir, case_id):
        if arm != 'l3' or self.role not in frozen.ROLES:
            raise ValueError('Actual L3 role required')
        result = NativeStack.start_arm(self, arm, outdir, case_id)
        actual = verify_actual_config_v3(outdir, self.role)
        if self.expected_config_identity is not None and actual['normalized_config_sha256'] != self.expected_config_identity:
            raise RuntimeError('Role config identity differs beyond declared fresh fields/timeout')
        return result

    def _request(self, url, body=None, api_key=None, timeout=15, method=None):
        if getattr(self, '_aux_capture_stopped', False):
            raise RuntimeError('Auxiliary raw-evidence budget reached; no further HTTP request dispatched')
        try:
            return super()._request(url, body, api_key, timeout, method)
        except BoundedHTTPFailure as error:
            with self._lock:
                directory = self.base / 'aux-http-errors'
                directory.mkdir(exist_ok=True)
                self._aux_sequence = getattr(self, '_aux_sequence', 0) + 1
                stem = f'{self._aux_sequence:06d}'
                path = directory / (stem + '.body')
                with path.open('xb') as stream: stream.write(error.raw[:BODY_CAP])
                safe_url = url.replace(api_key, '[REDACTED]') if api_key else url
                headers = {key: str(value).replace(api_key, '[REDACTED]') if api_key else str(value)
                           for key, value in error.headers.items()}
                decoded_within_cap = None
                try: decode_bounded(error.raw, error.headers); decoded_within_cap = not error.body_limit_exceeded
                except Exception: decoded_within_cap = False
                request_bytes = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
                receipt = {'scope': 'generic_aux_http_failure_before_rethrow', 'http_status': error.status,
                    'response_headers': headers, 'request': {'url': safe_url, 'method': method or ('POST' if body is not None else 'GET'),
                        'headers': {'Authorization': '[REDACTED]'} if api_key else {},
                        'body_sha256': hashlib.sha256(request_bytes).hexdigest() if request_bytes is not None else None},
                    'body_path': str(path), 'body_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                    'retained_bytes': path.stat().st_size, 'encoded_bytes_observed': error.observed_bytes,
                    'body_limit_exceeded': error.body_limit_exceeded, 'decoded_within_cap': decoded_within_cap,
                    'original_response_body_unmodified': True}
                self._write(directory / (stem + '.json'), receipt)
                self._aux_body_bytes = getattr(self, '_aux_body_bytes', 0) + path.stat().st_size
                if self._aux_body_bytes >= 24 * 1024**2:
                    self._aux_capture_stopped = True  # Keep next8MiB body reserve; fail setup, never silently discard a reply.
                error.persisted_aux_body = str(path)
            raise
