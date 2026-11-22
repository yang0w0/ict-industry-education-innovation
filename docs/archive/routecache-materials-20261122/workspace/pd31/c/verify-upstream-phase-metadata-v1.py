"""Registered-window, read-only pdu13 metadata audit; no network or source writes."""
import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2] / 'pdu13' / 'run'
SUMMARY_SHA = '4203c350e19ab362d368317a64633a07625a4f82717a89ed9ab93c73f5168166'
ENCODED_SHA = '577e1afd01fb45d824695a0506e28d363c822d3d6e2eaa3e2abee292d1663e3c'
DECODED_SHA = '00d420468b83b31cbe8d23160f1d20bb1c8365577dc4384b7f2efa9c7660eb68'
CAPS = dict(encoded=48134470, decoded=512*1048576, line=16*1048576,
            auxiliary=1048576, output=1048576, events=8637, operations=2879,
            wall_seconds=120, cpu_seconds=60)
START, CPU = time.monotonic(), time.process_time()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def budget():
    need(time.monotonic()-START <= CAPS['wall_seconds'], 'wall budget exceeded')
    need(time.process_time()-CPU <= CAPS['cpu_seconds'], 'CPU budget exceeded')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def analyze():
    summary_path = ROOT / 'summary.json'
    need(summary_path.stat().st_size <= CAPS['auxiliary'], 'summary size')
    raw = summary_path.read_bytes()
    need(sha(raw) == SUMMARY_SHA, 'summary identity')
    summary = json.loads(raw)
    capture = summary['stack_close']['native_capture']
    need(capture['capture_valid'] is True and capture['closed'] is True
         and capture['first_failure'] is None, 'original capture validity')
    need(capture['limits']['observe_upstream_phases'] is True
         and capture['limits']['upstream_keepalive'] is False
         and capture['limits']['timeout_seconds'] == 10, 'frozen capture options')
    for field, expected in {'events':8637, 'written':8637, 'events_dropped':0,
            'upstream_rpc_attempts':2879, 'upstream_connections_new':2879,
            'upstream_connections_closed':2879, 'upstream_connections_reused':0,
            'upstream_retry_count':0, 'inflight_at_close':0, 'queue_items_remaining':0}.items():
        need(capture[field] == expected, 'capture counter: '+field)
    archive = Path(capture['events_path'])
    need(archive.is_absolute() and archive.resolve() == (ROOT/'native-stack/native-capture/native-events.jsonl.gz').resolve(), 'archive path')
    need(capture['event_file_sha256'] == ENCODED_SHA and capture['event_file_bytes'] == CAPS['encoded'], 'archive declared identity')
    before = archive.stat()
    need(before.st_size == CAPS['encoded'], 'archive size')
    encoded = hashlib.sha256()
    with archive.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            budget()
            encoded.update(chunk)
    need(encoded.hexdigest() == ENCODED_SHA, 'encoded SHA')
    digest, decoded, count, previous_time = hashlib.sha256(), 0, 0, 0
    pending, seen, connections = {}, set(), set()
    kinds, totals, representatives = collections.Counter(), collections.Counter(), []
    counter_fields = ('connect_attempt_calls', 'connect_completed_calls', 'send_attempt_calls',
        'send_completed_calls', 'send_attempted_bytes', 'send_completed_bytes',
        'send_unknown_size_calls', 'send_completed_unknown_size_calls')
    phase_clocks = ('upstream_connect_start_monotonic_ns', 'upstream_connect_done_monotonic_ns',
        'upstream_send_first_start_monotonic_ns', 'upstream_send_last_start_monotonic_ns',
        'upstream_send_last_done_monotonic_ns')
    required_clocks = ('handler_start_monotonic_ns', 'request_body_complete_monotonic_ns',
        'upstream_start_monotonic_ns', 'upstream_headers_monotonic_ns',
        'upstream_complete_monotonic_ns') + phase_clocks
    with gzip.open(archive, 'rb') as stream:
        while True:
            budget()
            line = stream.readline(CAPS['line']+1)
            if not line:
                break
            need(len(line) <= CAPS['line'] and line.endswith(b'\n'), 'line cap or truncated line')
            decoded += len(line)
            count += 1
            need(decoded <= CAPS['decoded'] and count <= CAPS['events'], 'decoded/event cap')
            digest.update(line)
            event = json.loads(line)
            need(event['sequence_id'] == count and event['clock_id'] == capture['clock_id'], 'sequence/clock identity')
            need(event['event_id'] == capture['clock_id']+':'+str(count), 'event identity')
            now = event['event_monotonic_ns']
            need(type(now) is int and now >= previous_time, 'event clock regression')
            previous_time = now
            op, kind = event['operation_id'], event['kind']
            kinds[kind] += 1
            if kind == 'native_request':
                need(op not in seen and len(seen) < CAPS['operations'], 'operation identity/bound')
                seen.add(op)
                need(event['upstream_keepalive'] is False, 'request keepalive')
                need(type(event['body_bytes']) is int and event['body_bytes'] >= 0, 'request bytes')
                pending[op] = dict(request_event_id=event['event_id'], request_bytes=event['body_bytes'],
                    request_time=now, method=event['method'], target_path=event['target_path'])
                continue
            need(kind in ('native_response', 'native_transport_closed') and op in pending, 'operation order/kind')
            state = pending[op]
            need(event['request_event_id'] == state['request_event_id'], 'request reference')
            attempt, timing = event['upstream_attempt'], event['timing']
            need(type(attempt['phase_observation_version']) is int and attempt['phase_observation_version'] == 1, 'phase version')
            need(attempt['attempt'] == 1 and attempt['from_pool'] is False
                 and attempt['idle_ns'] is None and attempt['forwarded_connection_policy'] == 'close', 'fresh single attempt')
            for key in counter_fields:
                need(type(attempt[key]) is int and attempt[key] >= 0, 'missing/invalid counter: '+key)
            need(attempt['connect_attempt_calls'] == attempt['connect_completed_calls'] == 1, 'fresh connect count')
            need(attempt['send_attempt_calls'] == attempt['send_completed_calls'] == 1+int(state['request_bytes'] > 0), 'header/body send calls')
            need(attempt['send_attempted_bytes'] == attempt['send_completed_bytes'] > state['request_bytes'], 'completed send argument bytes')
            need(attempt['send_unknown_size_calls'] == attempt['send_completed_unknown_size_calls'] == 0, 'unknown send size')
            for key in ('failure_subphase', 'failure_errno', 'failure_winerror'):
                need(key in attempt and attempt[key] is None, 'failure field: '+key)
            need('failed_send_partial_bytes' not in attempt, 'unexpected failed send')
            for key in required_clocks:
                need(type(timing[key]) is int and timing[key] > 0, 'missing/invalid clock: '+key)
            need(not any(key.endswith('_error_monotonic_ns') for key in timing), 'error milestone')
            t = timing
            need(t['handler_start_monotonic_ns'] <= t['request_body_complete_monotonic_ns'] <= state['request_time'] <= t['upstream_start_monotonic_ns']
                 <= t['upstream_send_first_start_monotonic_ns'] <= t['upstream_connect_start_monotonic_ns'] <= t['upstream_connect_done_monotonic_ns']
                 <= t['upstream_send_last_done_monotonic_ns'] <= t['upstream_headers_monotonic_ns'] <= t['upstream_complete_monotonic_ns'] <= now, 'milestone order')
            need(t['upstream_send_first_start_monotonic_ns'] <= t['upstream_send_last_start_monotonic_ns'] <= t['upstream_send_last_done_monotonic_ns'], 'send clock order')
            if kind == 'native_response':
                need('response' not in state and type(event['status']) is int and 100 <= event['status'] <= 599, 'response status/duplicate')
                need(attempt['connection_id'] not in connections, 'connection reused')
                connections.add(attempt['connection_id'])
                state['response'] = dict(event_id=event['event_id'], timing=timing, attempt=attempt)
            else:
                need(event['error'] is None and 'response' in state, 'closed error/missing response')
                res = state['response']
                need(event['response_event_id'] == res['event_id'] and attempt == res['attempt'], 'response/close attempt equality')
                need(all(key in timing and timing[key] == value for key,value in res['timing'].items()), 'response/close timing equality')
                need(type(timing['downstream_complete_monotonic_ns']) is int
                     and timing['upstream_complete_monotonic_ns'] <= timing['downstream_complete_monotonic_ns'] <= now, 'downstream clock')
                for key in counter_fields:
                    totals[key] += attempt[key]
                if len(representatives) < 3:
                    representatives.append(dict(operation_id=op, request_event_id=state['request_event_id'],
                        response_event_id=res['event_id'], close_event_id=event['event_id'], method=state['method'],
                        target_path=state['target_path'], request_body_bytes=state['request_bytes'],
                        upstream_attempt=attempt, timing=timing))
                del pending[op]
    need(count == 8637 and decoded == 90724617 and digest.hexdigest() == DECODED_SHA, 'complete decoded identity')
    need(dict(kinds) == dict(native_request=2879,native_response=2879,native_transport_closed=2879)
         and not pending and len(seen) == len(connections) == 2879, 'full denominator closure')
    after = archive.stat()
    need((before.st_size,before.st_mtime_ns) == (after.st_size,after.st_mtime_ns), 'archive changed')
    need(sha(summary_path.read_bytes()) == SUMMARY_SHA, 'summary changed')
    return dict(status='complete', errors=[], input_summary=dict(path=str(summary_path),sha256=SUMMARY_SHA),
        native=dict(path=str(archive),encoded_bytes=before.st_size,encoded_sha256=ENCODED_SHA,
            decoded_bytes=decoded,decoded_sha256=digest.hexdigest(),gzip_crc_eof=True),
        event_counts=dict(kinds), operations=2879, metadata_records_verified=5758,
        same_rpc_response_close_metadata_equal=True, every_fresh_rpc_connected_once=True,
        missing_milestones_filled=False, per_rpc_counter_totals=dict(totals), representatives=representatives,
        scope='Read-only metadata completeness and consistency; original native/source judges unchanged.',
        byte_semantics='Counters are arguments to successful super.send calls, including HTTP headers and body. They are not independently reconstructed wire bytes, TCP delivery, model tokens, or failed partial progress.',
        limitations=['No transport root cause repair or causality claim.',
            'Send interval includes lazy connect; intervals must not be added as disjoint costs.',
            'Actual archive byte cost includes observation, without isolated counterfactual overhead.'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    out = Path(args.out)
    need(out.is_absolute() and out.parent.is_dir() and not out.exists(), 'output must be new absolute path in existing directory')
    with out.open('x', encoding='utf-8', newline='\n') as destination:
        try:
            result = analyze()
        except Exception as exc:
            result = dict(status='failed', errors=[dict(type=type(exc).__name__,detail=str(exc))])
        result.update(caps=CAPS, wall_seconds=time.monotonic()-START, cpu_seconds=time.process_time()-CPU,
                      helper_sha256=sha(Path(__file__).read_bytes()))
        payload = json.dumps(result, ensure_ascii=True, indent=2)+'\n'
        need(len(payload.encode()) <= CAPS['output'], 'output cap')
        destination.write(payload)
    print(json.dumps(dict(status=result['status'],output=str(out),bytes=len(payload.encode()))))
    return 0 if result['status']=='complete' else 1


if __name__ == '__main__':
    sys.exit(main())
