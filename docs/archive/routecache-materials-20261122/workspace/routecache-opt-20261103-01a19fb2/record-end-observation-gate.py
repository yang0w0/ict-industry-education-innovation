"""Closed-artifact gate for the optional native record observer; starts nothing."""
from __future__ import annotations

import json
import math
from pathlib import Path

from helpers import ROOT, sha

CAPS = {'records_per_PID': 8192, 'bytes_per_PID': 8388608, 'line_bytes': 1024, 'writers': 4}
TIMING_SCOPE = 'post native SSE-reader-loop marker, before response/session context exit; not OS EOF/connector release'


def _integer(value, *, positive=False):
    return type(value) is int and value >= (1 if positive else 0)


def _plain(path):
    value = path.lstat()
    if not path.is_file() or getattr(value, 'st_file_attributes', 0) & 0x400:
        raise ValueError('Observer artifact is not a plain file')
    return value


def _small_json(path):
    if _plain(path).st_size > 4096:
        raise ValueError('Observer metadata exceeds frozen cap')
    return json.loads(path.read_text(encoding='utf-8'))


def _intervals(rows):
    events = {}
    area = 0
    for row in rows:
        start, end = row['start_perf_ns'], row['consumer_sse_loop_finished_perf_ns']
        events[start] = events.get(start, 0) + 1
        events[end] = events.get(end, 0) - 1
        area += end - start
    points = sorted(events)
    active = peak = 0
    for point in points:
        active += events[point]
        peak = max(peak, active)
    span = points[-1] - points[0]
    return {'scope': TIMING_SCOPE, 'intervals': 'half-open [request start, native post-reader-loop marker)',
            'integral_ns': area, 'observed_span_ns': span,
            'mean': area / span if span > 0 else None, 'peak': peak,
            'full_HTTP_call_return_or_connector_release_concurrency': None}


def verify(root, expected, *, expected_count):
    """expected is {exact native client UUID: exact native start_perf_ns}."""
    if not _integer(expected_count, positive=True) or not expected or len(expected) != expected_count:
        raise ValueError('A complete nonempty expected UUID/start mapping is mandatory')
    if any(not isinstance(key, str) or not key or not _integer(value, positive=True)
           for key, value in expected.items()):
        raise ValueError('Expected UUID/start mapping is malformed')
    root = Path(root)
    if not root.is_absolute():
        raise ValueError('Observer root must be an explicit absolute path')
    for part in reversed((root, *root.parents)):
        if getattr(part.lstat(), 'st_file_attributes', 0) & 0x400:
            raise ValueError('Observer root cannot traverse a reparse point')
    root = root.resolve(strict=True)
    if not root.is_dir() or not root.is_relative_to(ROOT.resolve(strict=True)):
        raise ValueError('Observer root must remain within the owned task')
    artifacts, failures, rows, seen = {}, [], [], set()
    registry_path = root / 'registry.json'
    registry = _small_json(registry_path)
    artifacts[str(registry_path)] = sha(registry_path)
    writers = registry.get('writers')
    if (registry.get('schema') != 'native_end_registry_v1' or registry.get('valid') is not True
            or not isinstance(writers, list) or not 1 <= len(writers) <= CAPS['writers']):
        raise ValueError('Observer registry is invalid or outside declared writer cap')
    identities, declared = set(), set()
    for writer in writers:
        pid, created = writer.get('pid'), writer.get('create_time')
        if (not _integer(pid, positive=True) or type(created) not in (int, float)
                or not math.isfinite(created) or created <= 0
                or pid in declared or (pid, created) in identities):
            raise ValueError('Observer writer identity is malformed or duplicated')
        declared.add(pid); identities.add((pid, created))
        status_path = root / f'native-end-{pid}.status.json'
        status = _small_json(status_path)
        artifacts[str(status_path)] = sha(status_path)
        if (status.get('schema') != 'native_end_status_v1' or status.get('pid') != pid
                or status.get('create_time') != created or status.get('closed') is not True
                or status.get('accepted') is not True or status.get('errors') != []
                or status.get('caps') != CAPS or status.get('timing_scope') != TIMING_SCOPE):
            failures.append({'kind': 'observer_status_rejected', 'pid': pid})
        path = root / f'native-end-{pid}.jsonl'
        size = _plain(path).st_size
        if size > CAPS['bytes_per_PID']:
            raise ValueError('Observer row file exceeds declared byte cap')
        artifacts[str(path)] = sha(path)
        count = 0
        with path.open('rb') as stream:
            while raw := stream.readline(CAPS['line_bytes'] + 1):
                count += 1
                if len(raw) > CAPS['line_bytes'] or not raw.endswith(b'\n') or count > CAPS['records_per_PID']:
                    raise ValueError('Observer line/count exceeds bound or trailing row is incomplete')
                row = json.loads(raw)
                key = row.get('client_uuid')
                times = [row.get(name) for name in ('start_perf_ns', 'last_content_perf_ns',
                         'last_message_perf_ns', 'consumer_sse_loop_finished_perf_ns')]
                valid = (type(row.get('v')) is int and row.get('v') == 1
                         and isinstance(key, str) and key in expected and key not in seen
                         and row.get('request_client_uuid') == key
                         and row.get('raw_end_field_state') == 'positive_int'
                         and row.get('status') == 200 and row.get('error_present') is False
                         and row.get('cancelled') is False and row.get('complete_native_SSE_marker') is True
                         and row.get('reasons') == [] and all(_integer(value, positive=True) for value in times)
                         and times == sorted(times) and times[0] == expected.get(key))
                if not valid:
                    failures.append({'kind': 'observer_row_rejected', 'pid': pid, 'line': count, 'client_uuid': key})
                if isinstance(key, str): seen.add(key)
                rows.append(row)
        if (not all(_integer(status.get(name)) for name in ('records_written', 'records_seen', 'bytes_written'))
                or status.get('records_written') != count or status.get('records_seen') != count
                or status.get('bytes_written') != size):
            failures.append({'kind': 'observer_status_count_or_bytes_mismatch', 'pid': pid})
    actual_files = {path.name for path in root.glob('native-end-*.jsonl')}
    if actual_files != {f'native-end-{pid}.jsonl' for pid in declared}:
        failures.append({'kind': 'undeclared_or_missing_writer_file'})
    if seen != set(expected) or len(rows) != expected_count:
        failures.append({'kind': 'observer_UUID_set_or_count_mismatch', 'observed': len(seen),
                         'expected': expected_count, 'rows': len(rows)})
    if any(sha(Path(path)) != digest for path, digest in artifacts.items()):
        raise ValueError('Observer artifacts changed during closed verification')
    passed = not failures
    total = (sum(row['consumer_sse_loop_finished_perf_ns'] - row['last_content_perf_ns'] for row in rows)
             if passed else None)
    return {'schema': 'native_record_end_observation_gate_v1', 'passed': passed,
            'timing_scope': TIMING_SCOPE, 'expected': expected_count, 'rows': len(rows), 'unique_UUIDs': len(seen),
            'failures': failures, 'source_artifact_sha256': artifacts,
            'Gamma_read_marker_total_ns': total,
            'Gamma_read_marker_mean_ns': total / expected_count if total is not None else None,
            'full_HTTP_call_return_Gamma': None,
            'observed_read_marker_concurrency': _intervals(rows) if passed else None,
            'native_metrics_or_export_mutated': False, 'performance_or_formal_acceptance': False,
            'requires_closed_native_processes_and_source_freeze_in_parent_controller': True}
