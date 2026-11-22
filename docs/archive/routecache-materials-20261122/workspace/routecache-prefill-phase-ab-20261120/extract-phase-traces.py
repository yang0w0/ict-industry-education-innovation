"""Export timing and token counts from the two validated gateway windows."""

from pathlib import Path
import gzip
import json
import sys


SHM = Path('/dev/shm')
PRIOR = SHM / 'routecache-prefill-work-ab-20261120'
sys.path.insert(0, str(PRIOR))
from replay_prefill_work import REFERENCE, capture, read_ledger


def visible_stamps(row):
    stamps = []
    for frame in row.get('responses', ()):
        for packet in frame.get('packets', ()):
            value = packet.get('value')
            if not isinstance(value, str) or not value.startswith('{'):
                continue
            if any(isinstance(delta.get('content'), str) and delta['content']
                   for choice in json.loads(value).get('choices', ())
                   if (delta := choice.get('delta'))):
                stamps.append(frame['perf_ns'])
                break
    return stamps


def export(out, label, reference, arm, filename):
    receipt = json.loads((reference / 'execution.safe.json').read_bytes())
    job = next(job for job in receipt['arms'] if job['name'] == arm)
    assert receipt['status'] == 'finished' and receipt['engine_identity_preserved']
    assert job['seconds'] == 600 and job['concurrency'] == 64
    directory = reference / 'work' / job['folder']
    ledger = read_ledger(reference / filename)
    origins = {sid: row for sid, row in ledger.items() if row['origin']}
    if arm == 'gateway':
        records = capture(reference, origins)
    else:
        records = capture_candidate(directory, origins)
    joined = 0
    with (directory / 'aiperf' / 'profile_export_raw.jsonl').open(encoding='utf-8') as source:
        for raw in map(json.loads, source):
            meta = raw['metadata']
            sid = meta['conversation_id']
            if meta.get('benchmark_phase') != 'profiling' or sid not in records:
                continue
            row = records[sid]
            assert 'decode_events' not in row
            clock = visible_stamps(raw)
            assert clock and clock == sorted(clock)
            # Anchor the client's inter-frame intervals to the gateway's observed first body.
            row['decode_events'] = [row['first'] + stamp - clock[0] for stamp in clock[1:]
                                    if row['first'] <= row['first'] + stamp - clock[0] < row['done']]
            row['client_ttft_ms'] = origins[sid]['ttft_ms']
            joined += 1
    assert joined == len(origins)
    with gzip.open(out / f'{label}-phase.safe.jsonl.gz', 'xt', encoding='utf-8', compresslevel=3) as sink:
        for session, row in sorted(records.items(), key=lambda pair: pair[1]['sent']):
            sink.write(json.dumps({'session': session, **row}, separators=(',', ':')) + '\n')
    print(label, joined, 'visible frames after first', sum(len(row['decode_events']) for row in records.values()), flush=True)


def capture_candidate(folder, origins):
    by_request = {}
    with (folder / 'aiperf' / 'profile_export.jsonl').open(encoding='utf-8') as source:
        for native in map(json.loads, source):
            meta = native['metadata']
            sid = meta['conversation_id']
            if meta.get('benchmark_phase') != 'profiling' or sid not in origins:
                continue
            headers = {name.lower(): value for name, value in native['trace_data']['response_headers'].items()}
            request = headers['x-request-id']
            assert request not in by_request
            by_request[request] = sid
    records = {}
    with (folder / 'gateway.log').open(encoding='utf-8') as source:
        for line in source:
            if not line.startswith('{'):
                continue
            log = json.loads(line)
            session = by_request.get(log.get('request_id'))
            if not session or log.get('msg') != 'request':
                continue
            obs = log['gateway_observation']
            attempts = obs['attempts']
            assert len(attempts) == 1 and session not in records
            records[session] = {'node': log['backend_id'], 'sent': attempts[0]['adapter_dispatch']['unix_ns'],
                                'first': obs['upstream_first_visible']['unix_ns'], 'done': obs['handler_finalize']['unix_ns'],
                                'prompt': int(log['estimated_prompt_tokens']), 'actual_prompt': log.get('prompt_tokens'),
                                'tpot': origins[session]['tpot_ms'], 'service_ms': log['upstream_first_visible_ttft_ms']}
    assert set(records) == set(origins)
    return records


if __name__ == '__main__':
    output = Path(sys.argv[1]).resolve(strict=True)
    export(output, 'control', REFERENCE, 'gateway', 'gateway-requests.safe.jsonl.gz')
    export(output, 'work', PRIOR / 'measure-r2', 'candidate', 'candidate-requests.safe.jsonl.gz')
