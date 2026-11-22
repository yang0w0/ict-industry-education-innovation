"""Summarize native rank batches around a verified, measured early stop."""

from datetime import datetime
import json
from pathlib import Path
import re
import sys


def ms(ns):
    return round(ns / 1_000_000, 5)


def main(scope, output):
    assert scope.parent == Path('/dev/shm') and scope.name.startswith('routecache-decision50-6edb-')
    run = json.loads((scope/'execution.safe.json').read_text())
    assert run['status'] == 'early_stopped' and run['engine_identity_preserved']
    folder = scope/'work'/run['arms'][0]['folder']
    failure = json.loads((scope/'early-stop.safe.json').read_text())
    clock = json.loads((folder/'rank-loop-clock.json').read_text())
    assert clock['bracket'] < 1_000_000 and failure['semantic_reason'] == 'accepted'
    prefix = []
    event = None
    with (folder/'gateway.log').open() as log:
        for row in (json.loads(s) for s in log if s.startswith('{')):
            if row.get('msg') != 'request':
                continue
            if row.get('request_id') == failure['request_id']:
                event = row
            match = re.fullmatch(r'req_\d+_(\d+)_[a-f0-9]+',row.get('request_id',''))
            decision = row.get('semantic_decision_from_ingress_ns')
            if not match or int(match[1]) > 96 or type(decision) is not int:
                continue
            observed = row.get('semantic_observation') or {}
            stamp = datetime.fromisoformat(row['ts']).timestamp() * 1000
            handler_start = stamp - row['duration_ms']
            handler_decision = row.get('semantic_decision_from_handler_ns')
            decision_stamp = handler_start + handler_decision/1e6 if type(handler_decision) is int else None
            prefix.append({'request_sequence':int(match[1]), 'reason':row.get('semantic_reason'),
                           'decision_ms':ms(decision), 'approx_decision_stamp_ms':decision_stamp,
                           **{name:observed.get(name) for name in ('embedding','rerank','vector','local','workflow')}})
    assert event is not None
    assert event['semantic_decision_from_ingress_ns'] == failure['decision_ns']
    end = round(datetime.fromisoformat(event['ts']).timestamp() * 1e9) + clock['mono'] - clock['unix']
    batches = []
    newest = None
    with (folder/'rank-loop.tsv').open() as trace:
        for line in trace:
            slots,tokens,left,*values = map(int,line.split())
            (start, _), (posted, _), (planned, _), (on, cpu_on), (off, cpu_off), (done, _) = zip(values[::2],values[1::2])
            newest = done
            if tokens and end - 120_000_000 <= done and start <= end + 20_000_000:
                batches.append({'start_relative_to_log_ms':ms(start-end), 'end_relative_to_log_ms':ms(done-end),
                                'slots':slots, 'tokens':tokens, 'remaining':left,
                                'setup_ms':ms(on-start), 'build_batch_ms':ms(planned-posted),
                                'decode_and_sync_ms':ms(off-on), 'decode_cpu_ms':ms(cpu_off-cpu_on),
                                'publish_ms':ms(done-off)})
    assert newest is not None
    payload = {'request_log_timing':{k:event[k] for k in ('total_ms','ttft_ms',
                  'gateway_decision_started_elapsed_ms','gateway_decision_completed_elapsed_ms') if k in event},
               'trace_clock_bracket_ns':clock['bracket'], 'trace_end_relative_to_log_ms':ms(newest-end),
               'candidate_batches':batches, 'matched_to_request_by_timestamp_only':True,
               'request_sequence_prefix':sorted(prefix,key=lambda x:x['request_sequence'])}
    for name in ('embedding-gpu.json','embedding-snapshot-binary.safe.json'):
        for path in (folder/name,folder.parent/name):
            if path.is_file():
                payload[name] = json.loads(path.read_text())
                break
    with (scope/output).open('x') as destination:
        json.dump(payload,destination,indent=2,sort_keys=True)


if __name__ == '__main__':
    output = 'startup-phases.safe.json' if len(sys.argv) == 3 and sys.argv[2] == '--phases' else 'early-rank.safe.json'
    main(Path(sys.argv[1]).resolve(strict=True),output)
