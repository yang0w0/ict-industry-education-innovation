"""Additional read-only policy gate; main runs it in a registered serial window.

The original source/raw/physical judges remain mandatory and unchanged.
Only successful closed captures can pass this metadata gate.
"""
import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import time

CAPS = dict(auxiliary_total=4*1048576, encoded=512*1048576,
            decoded=512*1048576, line=16*1048576, output=1048576,
            events=150000, operations=50000, wall_seconds=120, cpu_seconds=60)
START, CPU = time.monotonic(), time.process_time()
INPUTS = []


def need(ok, message):
    if not ok:
        raise ValueError(message)


def integer(value, label, minimum=0):
    need(type(value) is int and value >= minimum, 'invalid integer: '+label)
    return value


def digest(data):
    return hashlib.sha256(data).hexdigest()


def budget():
    need(time.monotonic()-START <= CAPS['wall_seconds'], 'wall budget')
    need(time.process_time()-CPU <= CAPS['cpu_seconds'], 'CPU budget')


def small(path, expected):
    path = Path(path)
    need(path.is_absolute() and path.is_file(), 'absolute existing auxiliary input required')
    size = path.stat().st_size
    need(size+sum(row['bytes'] for row in INPUTS) <= CAPS['auxiliary_total'], 'auxiliary cap')
    raw = path.read_bytes()
    need(len(raw) == size and digest(raw) == expected, 'auxiliary identity: '+str(path))
    INPUTS.append(dict(path=str(path),bytes=size,sha256=expected))
    return json.loads(raw)


def analyze(args):
    summary = small(args.summary, args.summary_sha256)
    plan = small(args.plan, args.plan_sha256)
    need(args.summary.name == 'summary.json' and args.summary.parent == Path(plan['out']), 'summary/plan output root')
    root = Path(plan['budget_root']).resolve()
    need(args.summary.resolve().is_relative_to(root), 'summary escaped registered root')
    policy_ref = plan['series_supplement']
    policy = small(policy_ref['path'], policy_ref['sha256'])
    need(plan['source_hashes'][policy_ref['path']] == policy_ref['sha256'], 'policy source binding')
    need(policy['observer_api']['new_series_O'] is True, 'keepalive observer supplement')
    need(policy['guarded_pool'] == dict(upstream_pool_policy='guarded_idle',upstream_pool_max_idle_ms=250), 'frozen guarded policy')
    limits = plan['capture_limits']
    for key,value in dict(upstream_keepalive=True,observe_upstream_phases=True,
                         upstream_pool_policy='guarded_idle',upstream_pool_max_idle_ms=250,timeout_seconds=10).items():
        need(type(limits[key]) is type(value) and limits[key] == value, 'plan option: '+key)
    max_inflight = integer(limits['max_inflight'], 'max_inflight', 1)
    need(max_inflight <= 64, 'registered checker inflight bound')
    close = summary['stack_close']
    capture = close['native_capture']
    need(summary['complete'] is True and summary['first_failure'] is None
         and close['all_original_instances_exited'] is True, 'completed original run required')
    need(summary['source_audit'].get('evidence_valid') is True, 'original source gate required')
    need(capture['closed'] is True and capture['capture_valid'] is True
         and capture['first_failure'] is None and capture['limits'] == limits, 'capture validity/config identity')
    need(capture['upstream_connection_mode'] == 'keepalive_pool', 'actual keepalive pool mode')
    for key in ('events_dropped','inflight_at_close','queue_items_remaining','upstream_retry_count'):
        need(integer(capture[key],key) == 0, 'capture failure counter: '+key)
    expected_events = integer(capture['events'],'events',1)
    need(expected_events == capture['written'] and expected_events <= CAPS['events'], 'event cap/count')
    need(expected_events % 3 == 0 and expected_events//3 <= CAPS['operations'], 'operation bound')
    expected_decoded = integer(capture['raw_canonical_bytes'],'raw_canonical_bytes',1)
    need(expected_decoded <= CAPS['decoded'], 'decoded declared cap')
    archive = Path(capture['events_path'])
    need(archive.is_absolute() and archive.resolve() == (root/'run/native-stack/native-capture/native-events.jsonl.gz').resolve(), 'owned archive path')
    need(Path(close['native_events_path']).resolve() == archive.resolve(), 'archive references differ')
    before = archive.stat()
    need(before.st_size == capture['event_file_bytes'] <= CAPS['encoded'], 'encoded size/cap')
    encoded = hashlib.sha256()
    with archive.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            budget()
            encoded.update(chunk)
    need(encoded.hexdigest() == capture['event_file_sha256'], 'encoded SHA')
    pending, seen_ops, connections = {}, set(), {}
    totals, reasons, kinds = collections.Counter(), collections.Counter(), collections.Counter()
    representatives = {}
    decoded, sequence, previous_event_time = 0, 0, 0
    decoded_hash = hashlib.sha256()
    phase_keys = ('upstream_send_first_start_monotonic_ns','upstream_send_last_start_monotonic_ns',
                  'upstream_send_last_done_monotonic_ns','upstream_start_monotonic_ns',
                  'upstream_headers_monotonic_ns','upstream_complete_monotonic_ns',
                  'handler_start_monotonic_ns','request_body_complete_monotonic_ns')
    counter_keys = ('connect_attempt_calls','connect_completed_calls','send_attempt_calls',
                    'send_completed_calls','send_attempted_bytes','send_completed_bytes',
                    'send_unknown_size_calls','send_completed_unknown_size_calls')
    with gzip.open(archive,'rb') as stream:
        while True:
            budget()
            line = stream.readline(CAPS['line']+1)
            if not line:
                break
            need(len(line) <= CAPS['line'] and line.endswith(b'\n'), 'line cap/truncation')
            decoded += len(line)
            sequence += 1
            need(decoded <= CAPS['decoded'] and sequence <= expected_events, 'decoded/event bounds')
            decoded_hash.update(line)
            event = json.loads(line)
            need(event['sequence_id'] == sequence and event['clock_id'] == capture['clock_id'], 'sequence/clock')
            need(event['event_id'] == capture['clock_id']+':'+str(sequence), 'event identity')
            now = integer(event['event_monotonic_ns'],'event clock',1)
            need(now >= previous_event_time, 'event clock regression')
            previous_event_time = now
            op,kind = event['operation_id'],event['kind']
            kinds[kind] += 1
            if kind == 'native_request':
                need(op not in seen_ops and len(seen_ops) < CAPS['operations'], 'duplicate/too many operations')
                seen_ops.add(op)
                need(event['upstream_keepalive'] is True, 'actual request keepalive policy')
                pending[op] = dict(request_id=event['event_id'],request_time=now,
                    body_bytes=integer(event['body_bytes'],'request body bytes'),method=event['method'],path=event['target_path'])
                need(len(pending) <= max_inflight, 'pending original operations exceed inflight bound')
                continue
            need(kind in ('native_response','native_transport_closed') and op in pending, 'operation order/kind')
            state = pending[op]
            need(event['request_event_id'] == state['request_id'], 'request reference')
            attempt,timing = event['upstream_attempt'],event['timing']
            if kind == 'native_transport_closed':
                need('response' in state and event['error'] is None, 'closed missing response or transport failure')
                response = state['response']
                need(event['response_event_id'] == response['event_id'] and attempt == response['attempt'], 'RPC attempt snapshot mismatch')
                need(all(timing.get(k) == v for k,v in response['timing'].items()), 'RPC timing snapshot mismatch')
                downstream = integer(timing['downstream_complete_monotonic_ns'],'downstream clock',1)
                need(response['event_time'] <= downstream <= now, 'downstream clock order')
                connection = connections[attempt['connection_id']]
                need(connection['active_operation'] == op, 'overlapping connection ownership')
                connection.update(active_operation=None,last_closed_ns=now)
                categories = ['reused' if attempt['from_pool'] else 'fresh']
                if attempt['pool_retired']:
                    categories.append('retirement')
                for category in categories:
                    if category not in representatives:
                        representatives[category] = dict(operation_id=op,request_event_id=state['request_id'],
                            response_event_id=response['event_id'],close_event_id=event['event_id'],
                            method=state['method'],target_path=state['path'],body_bytes=state['body_bytes'],
                            upstream_attempt=attempt,timing=timing)
                del pending[op]
                continue
            need('response' not in state, 'duplicate response')
            need(integer(attempt['attempt'],'attempt') == 1 and integer(attempt['phase_observation_version'],'phase version') == 1, 'single dispatched observed attempt')
            need(type(attempt['from_pool']) is bool and attempt['forwarded_connection_policy'] == 'no_connection_header', 'connection policy')
            need(attempt['pool_policy'] == 'guarded_idle' and type(attempt['pool_max_idle_ms']) is int
                 and attempt['pool_max_idle_ms'] == 250, 'per-RPC frozen pool policy')
            for key in counter_keys:
                integer(attempt[key],key)
            for key in ('failure_subphase','failure_errno','failure_winerror'):
                need(key in attempt and attempt[key] is None, 'nonempty/missing failure field')
            need('failed_send_partial_bytes' not in attempt, 'failed send observed')
            need(attempt['send_attempt_calls'] == attempt['send_completed_calls'] == 1+int(state['body_bytes'] > 0), 'send call count')
            need(attempt['send_attempted_bytes'] == attempt['send_completed_bytes'] > state['body_bytes'], 'send argument byte conservation')
            need(attempt['send_unknown_size_calls'] == attempt['send_completed_unknown_size_calls'] == 0, 'unknown send argument size')
            for key in phase_keys:
                integer(timing[key],key,1)
            need(not any(k.endswith('_error_monotonic_ns') for k in timing), 'error milestone present')
            start = integer(attempt['pool_checkout_start_monotonic_ns'],'checkout start',1)
            done = integer(attempt['pool_checkout_done_monotonic_ns'],'checkout done',1)
            need(timing['handler_start_monotonic_ns'] <= timing['request_body_complete_monotonic_ns'] <= state['request_time'] <= start <= done
                 <= timing['upstream_start_monotonic_ns'] <= timing['upstream_send_first_start_monotonic_ns']
                 <= timing['upstream_send_last_start_monotonic_ns'] <= timing['upstream_send_last_done_monotonic_ns']
                 <= timing['upstream_headers_monotonic_ns'] <= timing['upstream_complete_monotonic_ns'] <= now, 'per-RPC clock ordering')
            checks = attempt['pool_checks']
            need(isinstance(checks,list) and len(checks) <= max_inflight
                 and integer(attempt['pool_inspected'],'inspected') == len(checks), 'checkout inspection bound')
            retired,eligible,previous_check_done = 0,[],start
            for check in checks:
                cid = check['connection_id']
                need(cid in connections and not connections[cid]['retired'] and connections[cid]['active_operation'] is None, 'unknown/retired/active pool entry')
                cs = integer(check['check_start_monotonic_ns'],'check start',1)
                cd = integer(check['check_done_monotonic_ns'],'check done',1)
                idle = integer(check['idle_ns'],'checked idle')
                need(previous_check_done <= cs <= cd <= done and connections[cid]['last_closed_ns'] <= cs, 'check/previous-use order')
                need(idle <= cs-connections[cid]['last_closed_ns'], 'idle exceeds time since prior close event')
                previous_check_done = cd
                reason = check['reason']
                need(reason in ('eligible','expired','local_closed','readable','exceptional'), 'inspection failure/unknown reason')
                need((idle >= 250000000) if reason == 'expired' else (idle < 250000000), 'reason versus checked idle age')
                need(not any(k in check for k in ('error_type','retire_close_error','errno','winerror')), 'inspection/close error detail')
                if reason == 'eligible':
                    need(check is checks[-1] and 'retire_close_succeeded' not in check, 'eligible must be final unretired entry')
                    eligible.append(check)
                else:
                    need(check['retire_close_succeeded'] is True, 'retirement close not successful')
                    retired += 1
                    reasons[reason] += 1
                    connections[cid]['retired'] = True
            need(integer(attempt['pool_retired'],'retired') == retired, 'per-RPC retirement count')
            cid = attempt['connection_id']
            need(isinstance(cid,str) and cid, 'connection identity')
            if attempt['from_pool']:
                need(len(eligible) == 1 and eligible[0]['connection_id'] == cid, 'chosen reused connection lacks eligible check')
                need(integer(attempt['idle_ns'],'selected idle') >= eligible[0]['idle_ns'], 'selected idle regressed')
                need(attempt['idle_ns'] <= timing['upstream_start_monotonic_ns']-connections[cid]['last_closed_ns'], 'selected idle exceeds prior close interval')
                need(attempt['connect_attempt_calls'] == attempt['connect_completed_calls'] == 0, 'reused connection reconnected')
                need(not any(k.startswith('upstream_connect_') for k in timing), 'reused RPC retained connect clock')
                totals['reused'] += 1
                totals['selected_idle_at_or_over_threshold_after_check'] += int(attempt['idle_ns'] >= 250000000)
            else:
                need(not eligible and cid not in connections and attempt['idle_ns'] is None, 'fresh identity/pool selection')
                need(attempt['connect_attempt_calls'] == attempt['connect_completed_calls'] == 1, 'fresh connect counters')
                cs = integer(timing['upstream_connect_start_monotonic_ns'],'connect start',1)
                cd = integer(timing['upstream_connect_done_monotonic_ns'],'connect done',1)
                need(timing['upstream_send_first_start_monotonic_ns'] <= cs <= cd <= timing['upstream_send_last_done_monotonic_ns'], 'lazy connect clock order')
                connections[cid] = dict(retired=False,active_operation=None,last_closed_ns=0)
                totals['new'] += 1
            need(connections[cid]['active_operation'] is None and not connections[cid]['retired'], 'connection concurrently leased or retired')
            connections[cid]['active_operation'] = op
            totals.update(checkouts=1,inspected=len(checks),retired=retired,retired_closed=retired)
            for key in counter_keys:
                totals[key] += attempt[key]
            state['response'] = dict(event_id=event['event_id'],event_time=now,attempt=attempt,timing=timing)
    need(sequence == expected_events and decoded == expected_decoded and not pending, 'EOF/full denominator closure')
    operations = len(seen_ops)
    need(dict(kinds) == dict(native_request=operations,native_response=operations,native_transport_closed=operations), 'three-event conservation')
    need(totals['new']+totals['reused'] == operations == capture['upstream_rpc_attempts'], 'new+reuse/RPC counts')
    need(totals['new'] == len(connections) == capture['upstream_connections_new'] == capture['upstream_connections_closed'], 'created/closed connection conservation')
    need(totals['reused'] == capture['upstream_connections_reused'] and totals['reused'] > 0, 'actual guarded reuse required for candidate screen')
    guard = capture['upstream_pool_guard']
    need(guard['policy'] == 'guarded_idle' and guard['max_idle_ms'] == 250, 'summary pool policy')
    for key in ('checkouts','inspected','retired','retired_closed'):
        need(integer(guard[key],key) == totals[key], 'summary pool total: '+key)
    need(integer(guard['inspection_errors'],'inspection errors') == integer(guard['retire_close_errors'],'retire close errors') == 0
         and guard['retirement_reasons'] == dict(reasons), 'summary errors/reasons')
    need(all(c['active_operation'] is None for c in connections.values()), 'active connection at EOF')
    after = archive.stat()
    need((before.st_size,before.st_mtime_ns) == (after.st_size,after.st_mtime_ns), 'archive changed during audit')
    for item in INPUTS:
        need(digest(Path(item['path']).read_bytes()) == item['sha256'], 'auxiliary changed during audit')
    return dict(status='complete',errors=[],inputs=INPUTS,native=dict(path=str(archive),
        encoded_bytes=before.st_size,encoded_sha256=encoded.hexdigest(),decoded_bytes=decoded,
        decoded_sha256=decoded_hash.hexdigest(),gzip_crc_eof=True),operations=operations,event_counts=dict(kinds),
        metadata_records_verified=operations*2,totals=dict(totals),retirement_reasons=dict(reasons),
        actual_reuse_observed=True,connection_count_reduction_vs_one_fresh_per_actual_RPC=operations-totals['new'],
        response_close_metadata_equal=True,reused_connect_clocks_absent=True,missing_clocks_filled=False,
        retired_connection_never_reused=True,observed_connection_leases_do_not_overlap=True,
        representatives=representatives,source_failure_revalidated=False,
        limitations=['Additional metadata consistency gate,not a replacement native/source/raw/physical judge.',
            'Byte counts are send arguments,not independently reconstructed wire bytes or remote delivery.',
            'Idle age is checked at inspection; later selected age may exceed250ms through scheduling without proving policy violation.',
            'Readability does not prove EOF. Metadata does not expose socket tuple,TCP state or unique OS cause.',
            'Final connection closes are reconciled via original summary counters,not independently observed OS close timestamps.',
            'A successful capture/reuse observation does not establish a transport root-cause repair or performance qualification.'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--summary',type=Path,required=True)
    parser.add_argument('--summary-sha256',required=True)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--plan-sha256',required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    for path in (args.summary,args.plan):
        need(path.is_absolute() and path.is_file(), 'absolute existing input required')
    for value in (args.summary_sha256,args.plan_sha256):
        need(re.fullmatch('[0-9a-f]{64}',value) is not None, 'exact SHA256 required')
    need(args.out.is_absolute() and args.out.parent.resolve() == Path(__file__).resolve().parent
         and not args.out.exists(), 'new output in C evidence directory required')
    with args.out.open('x',encoding='utf-8',newline='\n') as destination:
        try:
            result = analyze(args)
        except Exception as exc:
            result = dict(status='failed',errors=[dict(type=type(exc).__name__,detail=str(exc))],inputs=INPUTS)
        result.update(caps=CAPS,helper_sha256=digest(Path(__file__).read_bytes()),
                      wall_seconds=time.monotonic()-START,cpu_seconds=time.process_time()-CPU)
        payload = json.dumps(result,ensure_ascii=True,indent=2)+'\n'
        need(len(payload.encode()) <= CAPS['output'], 'output cap')
        destination.write(payload)
    print(json.dumps(dict(status=result['status'],output=str(args.out),bytes=len(payload.encode()))))
    return 0 if result['status'] == 'complete' else 1


if __name__ == '__main__':
    sys.exit(main())
