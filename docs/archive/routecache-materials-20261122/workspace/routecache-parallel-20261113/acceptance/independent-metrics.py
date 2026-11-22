"""Offline native metric audit. Never launches services or declares formal acceptance."""
import argparse
from contextlib import contextmanager
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit


class InvalidEvidence(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise InvalidEvidence(message)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@contextmanager
def opened(path):
    # Retained owner files may be gzip streams with a .jsonl extension.
    path = Path(path)
    with path.open('rb') as stream:
        compressed = stream.read(2) == b'\x1f\x8b'
    with (gzip.open(path, 'rt', encoding='utf-8-sig') if compressed else
          path.open(encoding='utf-8-sig')) as stream:
        yield stream


def read(path):
    with opened(path) as stream:
        return json.load(stream)


def records(path):
    with opened(path) as stream:
        for number, line in enumerate(stream, 1):
            require(bool(line.strip()), f'blank JSONL record at {number}')
            try:
                row = json.loads(line)
            except (ValueError, TypeError) as error:
                raise InvalidEvidence(f'malformed JSONL at {number}') from error
            require(isinstance(row, dict), f'JSONL record must be an object at {number}')
            yield row


def number(value, label):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
            f'invalid finite nonnegative {label}')
    return value


def metric(row, name, unit):
    item = row.get('metrics', {}).get(name, {})
    require(isinstance(item, dict) and item.get('unit') == unit, f'missing/wrong unit: {name}, expected {unit}')
    return number(item.get('value'), name)


def stats(values):
    require(bool(values), 'empty metric population')
    values = sorted(number(x, 'sample') for x in values)
    def percentile(p):
        index = (len(values) - 1) * p
        lower = math.floor(index)
        return values[lower] + (values[math.ceil(index)] - values[lower]) * (index - lower)
    return dict(n=len(values), mean=math.fsum(values) / len(values),
                p50=percentile(.5), p95=percentile(.95), p99=percentile(.99),
                minimum=values[0], maximum=values[-1], zero_count=values.count(0))


def close(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-7)


def audit_native(samples, aggregate, raw=None):
    aggregate_sha256 = sha(aggregate)
    aggregate = read(aggregate)
    require(isinstance(aggregate, dict), 'native aggregate must be an object')
    require(aggregate.get('aiperf_version') == '0.13.0', 'unpinned AIPerf version')
    require(aggregate.get('is_complete') is True and aggregate.get('was_cancelled') is False,
            'native run incomplete or cancelled')
    require(aggregate.get('error_summary') == [], 'native error summary nonempty/missing')
    count = aggregate.get('request_count', {})
    completed = aggregate.get('completed_request_count', {})
    require(count.get('unit') == completed.get('unit') == 'requests', 'request count unit')
    issued = number(count.get('avg'), 'issued count')
    require(issued > 0 and int(issued) == issued and completed.get('avg') == issued,
            'issued/completed population mismatch')
    ttft, tpot, ids = [], [], set()
    zero_hit = zero_other = 0
    cache_statuses, remote_ports = {}, {}
    for row in records(samples):
        meta = row.get('metadata', {})
        require(isinstance(meta, dict) and isinstance(row.get('metrics'), dict) and
                isinstance(row.get('trace_data'), dict), 'missing/invalid native record objects')
        request_id = meta.get('x_request_id')
        require(isinstance(request_id, str) and request_id and request_id not in ids,
                'missing/duplicate native request ID')
        ids.add(request_id)
        require(meta.get('was_cancelled') is False and not row.get('error'),
                'cancelled/error native request')
        require(row.get('trace_data', {}).get('response_status_code') == 200,
                'missing/non-200 request status')
        first = metric(row, 'time_to_first_token', 'ms')
        per_token = metric(row, 'inter_token_latency', 'ms')
        latency = metric(row, 'request_latency', 'ms')
        decode = metric(row, 'decode_duration', 'ms')
        tokens = metric(row, 'output_sequence_length', 'tokens')
        require(tokens >= 1 and int(tokens) == tokens, 'invalid output token denominator')
        require(close(latency - first, decode), 'native latency/TTFT/decode inconsistency')
        require(tokens > 1 or decode == 0, 'undefined one-token TPOT')
        expected = decode / (tokens - 1) if tokens > 1 else 0
        require(close(per_token, expected), 'native TPOT formula mismatch')
        trace = row.get('trace_data', {})
        require(isinstance(trace.get('response_headers', {}), dict), 'invalid response headers')
        headers = {k.lower(): v for k, v in trace.get('response_headers', {}).items()}
        status = str(headers.get('x-cache-status', 'NONE')).upper()
        cache_statuses[status] = cache_statuses.get(status, 0) + 1
        port = str(trace.get('remote_port'))
        remote_ports[port] = remote_ports.get(port, 0) + 1
        if per_token == 0:
            if str(headers.get('x-cache-status', '')).upper() == 'HIT':
                zero_hit += 1
            else:
                zero_other += 1
        ttft.append(first)
        tpot.append(per_token)
    require(len(ids) == issued, 'native rows do not cover every issued request')
    raw_count = None
    if raw is not None:
        raw_ids = set()
        for row in records(raw):
            request_id = row.get('metadata', {}).get('x_request_id')
            require(request_id and request_id not in raw_ids, 'missing/duplicate raw ID')
            require(row.get('status') == 200, 'non-200 raw response')
            raw_ids.add(request_id)
        require(raw_ids == ids, 'native/raw request ID set mismatch')
        raw_count = len(raw_ids)
    result = dict(ttft_ms=stats(ttft), all_request_mean_tpot_ms_per_output_unit=stats(tpot),
                  issued=int(issued), raw_count=raw_count, zero_hit=zero_hit, zero_other=zero_other,
                  cache_statuses=cache_statuses, remote_port_populations=remote_ports)
    for key, measured in [('time_to_first_token', result['ttft_ms']),
                          ('inter_token_latency', result['all_request_mean_tpot_ms_per_output_unit'])]:
        native = aggregate.get(key, {})
        require(native.get('unit') == 'ms' and native.get('count') == issued,
                f'aggregate unit/count mismatch: {key}')
        for field, own in [('avg', 'mean'), ('p50', 'p50'), ('p95', 'p95'), ('p99', 'p99')]:
            require(close(number(native.get(field), field), measured[own]),
                    f'aggregate arithmetic mismatch: {key}.{field}')
    # Keep decoded sample vectors private to the caller; reports never contain prompts or headers.
    result.update(samples_sha256=sha(samples), aggregate_sha256=aggregate_sha256)
    if raw is not None:
        result['raw_sha256'] = sha(raw)
    return result, ttft, tpot


def pair_result(d, g):
    d_ttft, g_ttft = d['ttft_ms']['p99'], g['ttft_ms']['p99']
    d_tpot = d['all_request_mean_tpot_ms_per_output_unit']['mean']
    g_tpot = g['all_request_mean_tpot_ms_per_output_unit']['mean']
    require(d_ttft > 0 and d_tpot > 0, 'zero direct baseline denominator')
    # Compare against products so exact boundary examples do not fail from 1-ratio rounding.
    return dict(D_P99_ms=d_ttft, G_P99_ms=g_ttft, D_mean_TPOT=d_tpot, G_mean_TPOT=g_tpot,
                TTFT_reduction_pct=100 * (1 - g_ttft / d_ttft),
                TPOT_reduction_pct=100 * (1 - g_tpot / d_tpot),
                minimum=g_ttft <= .6 * d_ttft and g_tpot <= .7 * d_tpot,
                stretch=g_ttft <= .5 * d_ttft and g_tpot <= .6 * d_tpot)


def resolve_ref(ref, base):
    require(isinstance(ref, dict) and ref.get('path') and ref.get('sha256'), 'missing file binding')
    path = (base / ref['path']).resolve()
    require(path.is_file(), 'missing bound file: ' + str(path))
    require(sha(path) == ref['sha256'], 'bound SHA256 mismatch: ' + str(path))
    return path


def evaluate(path):
    path = Path(path).resolve()
    manifest = read(path)
    require(isinstance(manifest, dict), 'manifest must be an object')
    require(manifest.get('schema') == 'independent-native-acceptance-v1', 'unknown manifest schema')
    arms = manifest.get('arms', [])
    require([a.get('role') for a in arms] == ['D', 'G', 'G', 'D', 'D', 'G'], 'need DG/GD/DG, six arms')
    require(len({a.get('invocation_id') for a in arms}) == 6 and
            all(a.get('invocation_id') for a in arms), 'six independent arm identities required')
    for key in ('workload_sha256', 'controller_sha256', 'source_sha256', 'backend_sha256'):
        values = {a.get(key) for a in arms}
        require(len(values) == 1 and all(isinstance(x, str) and re.fullmatch('[0-9a-f]{64}', x) for x in values),
                'same series identity required: ' + key)
    for key in ('binary_sha256', 'config_sha256'):
        values = {a.get(key) for a in arms if a['role'] == 'G'}
        require(len(values) == 1 and all(isinstance(x, str) and re.fullmatch('[0-9a-f]{64}', x) for x in values),
                'same G identity required: ' + key)
    if not manifest.get('synthetic', False):
        require(len({a.get('native_samples', {}).get('sha256') for a in arms}) == 6,
                'reused native samples cannot establish six independent real arms')
    results = []
    for arm in arms:
        require(arm.get('concurrency') == 32 and arm.get('dispatch_seconds') == 600,
                'formal shape requires C32/600s each')
        require(arm.get('topology') == ('dual_direct' if arm['role'] == 'D' else 'full_gateway'),
                'D must be direct; G must be full gateway')
        require(arm['role'] != 'G' or arm.get('full_cache_enabled') is True, 'G cache disabled/missing')
        samples = resolve_ref(arm.get('native_samples'), path.parent)
        aggregate = resolve_ref(arm.get('native_aggregate'), path.parent)
        raw = resolve_ref(arm.get('native_raw'), path.parent)
        native = read(aggregate)
        config = native.get('input_config', {})
        phases = config.get('phases', [])
        require(len(phases) == 1 and phases[0].get('concurrency') == 32 and
                phases[0].get('duration') == 600 and phases[0].get('grace_period') == 120,
                'resolved native shape disagrees with manifest')
        urls = config.get('endpoint', {}).get('urls', [])
        require(len(urls) == (2 if arm['role'] == 'D' else 1) and len(set(urls)) == len(urls),
                'native URL topology mismatch')
        require(all(urlsplit(url).hostname == '127.0.0.1' for url in urls), 'unbound native endpoint')
        data, _, _ = audit_native(samples, aggregate, raw)
        results.append(data)
    pairs = [dict(D_index=i, G_index=j, **pair_result(results[i], results[j]))
             for i, j in [(0, 1), (3, 2), (4, 5)]]
    return dict(scope='independent native arithmetic/manifest shape only',
                synthetic=manifest.get('synthetic', False), manifest_sha256=sha(path), arms=results, pairs=pairs,
                all_pairs_minimum=all(p['minimum'] for p in pairs),
                all_pairs_stretch=all(p['stretch'] for p in pairs),
                formal_acceptance='NOT_EVALUATED',
                owner_gate_receipts='Required separately: source/topology proof, correctness, resources, accounting, authorization and stop lifecycle',
                pooled_is_acceptance_criterion=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        result = dict(status='VALID_ARITHMETIC', **evaluate(args.manifest))
    except (InvalidEvidence, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        result = dict(status='INVALID_EVIDENCE', error=str(error), formal_acceptance='NOT_EVALUATED')
    root = Path(__file__).resolve().parent
    require(args.out.resolve().is_relative_to(root), 'output must stay in acceptance directory')
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
    print(json.dumps({k: v for k, v in result.items() if k in
                      ('status', 'error', 'all_pairs_minimum', 'all_pairs_stretch', 'formal_acceptance')}))
    return 0 if result['status'] == 'VALID_ARITHMETIC' else 2


if __name__ == '__main__':
    raise SystemExit(main())
