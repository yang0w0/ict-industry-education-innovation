"""Short owned stack layout and generic bounded auxiliary-error evidence."""
import hashlib
import json
from pathlib import Path

from acquire_timeout_diagnostic_v2 import AcquireStack, BoundedHTTPFailure, BODY_CAP, decode_bounded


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
