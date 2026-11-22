"""Replay dispatch without reading prompt text or changing the benchmark."""

from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import gzip
import json
import math
import sys


ROOT = Path('/dev/shm/routecache-exact-rewrite-ab-20261120-r1')
REFERENCE = ROOT / 'resume'
NODES = tuple(f'gpu{i}' for i in range(4))
MIN_SAMPLES = 16
TPOT_TOLERANCE_MS = 2
NS = 1_000_000_000


def json_file(path):
    return json.loads(path.read_bytes())


def read_ledger(path):
    with gzip.open(path, 'rt', encoding='utf-8') as source:
        rows = [json.loads(line) for line in source]
    result = {row['session']: row for row in rows}
    assert len(result) == len(rows)
    return result


def quantile(values, q):
    values = sorted(values)
    return values[math.ceil(len(values) * q) - 1] if values else None


def capture(reference, origins):
    receipt = json_file(reference / 'execution.safe.json')
    assert receipt['status'] == 'finished' and receipt['engine_identity_preserved']
    arm = next(arm for arm in receipt['arms'] if arm['name'] == 'gateway')
    assert arm['seconds'] == 600 and arm['concurrency'] == 64
    folder = reference / 'work' / arm['folder']
    sessions = {}
    with (folder / 'aiperf' / 'profile_export.jsonl').open(encoding='utf-8') as source:
        for native in map(json.loads, source):
            meta = native['metadata']
            session = meta['conversation_id']
            if meta.get('benchmark_phase') != 'profiling' or session not in origins:
                continue
            headers = {name.lower(): value for name, value in native['trace_data']['response_headers'].items()}
            request = headers['x-request-id']
            assert request not in sessions
            sessions[request] = session
    records = {}
    with (folder / 'gateway.log').open(encoding='utf-8') as source:
        for line in source:
            if not line.startswith('{'):
                continue
            log = json.loads(line)
            session = sessions.get(log.get('request_id'))
            if not session or log.get('msg') != 'request':
                continue
            ledger = origins[session]
            obs = log['gateway_observation']
            attempts = obs['attempts']
            assert len(attempts) == 1
            sent = attempts[0]['adapter_dispatch']['unix_ns']
            first = obs['upstream_first_visible']['unix_ns']
            done = obs['handler_finalize']['unix_ns']
            prompt = int(log['estimated_prompt_tokens'])
            node = log['backend_id']
            assert session not in records and node in NODES and sent < first < done and prompt > 0
            records[session] = {
                'node': node, 'sent': sent, 'first': first, 'done': done, 'prompt': prompt,
                'actual_prompt': log.get('prompt_tokens'), 'tpot': ledger['tpot_ms'],
                'service_ms': log['upstream_first_visible_ttft_ms'],
            }
    assert set(records) == set(origins)
    return records


def reconstruct(records):
    events = sorted((row[key], phase, session) for session, row in records.items()
                    for phase, key in enumerate(('done', 'first', 'sent')))
    state = {node: [0, 0, 0] for node in NODES}
    for _, phase, session in events:
        row = records[session]
        load = state[row['node']]
        if phase == 0:
            load[1] -= 1
        elif phase == 1:
            load[0] -= 1
            load[1] += 1
            load[2] -= row['prompt']
        else:
            row['loads'] = {node: tuple(s) for node, s in state.items()}
            load[0] += 1
            load[2] += row['prompt']
        assert min(load) >= 0
    assert all(s == [0, 0, 0] for s in state.values())


def key(kind, row, node):
    pending, decode, work = row['loads'][node]
    prefill = pending // 2 if kind == 'count' else (work + 127) // 128
    return node, prefill, decode // 2, (row['prompt'] + 31) // 32


def fit(records, kind):
    cells = defaultdict(list)
    for row in records:
        cells[key(kind, row, row['node'])].append(row)
    curves = {}
    for cell, rows in cells.items():
        if len(rows) < MIN_SAMPLES:
            continue
        services = sorted(row['service_ms'] for row in rows)
        tpots = [row['tpot'] for row in rows if row['tpot'] is not None and row['tpot'] > 0]
        if len(tpots) >= MIN_SAMPLES:
            curves[cell] = len(rows), services[math.ceil(len(rows) / 2) - 1], services[math.ceil(len(rows) * .75) - 1], mean(tpots)
    return curves


def summarize(data):
    return {**data['counts'],
            'p50_absolute_error_ms': quantile(data['errors'], .5),
            'p90_absolute_error_ms': quantile(data['errors'], .9),
            'p50_guarded_gap_ms': quantile(data['gaps'], .5),
            'p90_guarded_gap_ms': quantile(data['gaps'], .9)}


def eval_row(row, kind, curves, outcomes):
    for data in outcomes:
        data['counts']['tested'] += 1
    node = row['node']
    own = curves.get(key(kind, row, node))
    peers = [peer for peer, (pending, decode, _) in row['loads'].items()
             if peer != node and pending < 9 and pending + decode < 16]
    for data in outcomes:
        data['counts']['peer_apparent_room'] += int(bool(peers))
    if own is None:
        return
    alternatives = [curves[k] for peer in peers if (k := key(kind, row, peer)) in curves]
    gaps = [own[1] - alt[2] for alt in alternatives if alt[2] < own[1]]
    guarded = [own[1] - alt[2] for alt in alternatives if alt[2] < own[1] and alt[3] <= own[3] + TPOT_TOLERANCE_MS]
    for data in outcomes:
        data['counts']['selected_curve_available'] += 1
        data['errors'].append(abs(own[1] - row['service_ms']))
        data['counts']['comparable_peer'] += int(bool(alternatives))
        data['counts']['predicted_faster'] += int(bool(gaps))
        data['counts']['predicted_faster_tpot_guard'] += int(bool(guarded))
        if guarded:
            data['gaps'].append(max(guarded))


def tail(rows):
    bound = quantile([row['ttft_ms'] for row in rows.values()], .99)
    return {session for session, row in rows.items() if row['ttft_ms'] >= bound}


def main(out):
    gateway = read_ledger(REFERENCE / 'gateway-requests.safe.jsonl.gz')
    direct = read_ledger(ROOT / 'measure' / 'direct-requests.safe.jsonl.gz')
    shared = {session: gateway[session] for session in gateway.keys() & direct.keys()}
    assert all(row['seq'] == direct[session]['seq'] for session, row in shared.items())
    origins = {session: row for session, row in gateway.items() if row['origin']}
    records = capture(REFERENCE, origins)
    reconstruct(records)
    populations = {'all_origins': set(origins), 'full_tail': tail(gateway), 'direct_matched_tail': tail(shared)}
    start = min(row['sent'] for row in records.values())
    results = {}
    for kind in ('count', 'prefill_work'):
        outcomes = {name: {'counts': Counter(), 'errors': [], 'gaps': []} for name in populations}
        for minute in range(1, 11):
            cutoff = start + minute * 60 * NS
            curves = fit((row for row in records.values() if row['first'] < cutoff), kind)
            for session, row in records.items():
                if cutoff <= row['sent'] < cutoff + 60 * NS:
                    eval_row(row, kind, curves, [outcomes[name] for name, sessions in populations.items() if session in sessions])
        results[kind] = {name: summarize(data) for name, data in outcomes.items()}
    prompt = Counter(row['prompt'] for row in records.values())
    report = {'shared': len(shared), 'origins_joined': len(records),
              'populations': {name: len(sessions) for name, sessions in populations.items()},
              'max_actual_prompt_tokens': max(row['actual_prompt'] or 0 for row in records.values()),
              'estimated_prompt_tokens_top': prompt.most_common(5),
              'models': results, 'tpot_tolerance_ms': TPOT_TOLERANCE_MS,
              'scope': 'historical end-to-end event replay; first minute trains only; no visibility into live reservations or counterfactual execution'}
    output = [{'backend': node, 'pending_bin': work, 'decode_bin': decode, 'prompt_bin': prompt_bin,
               'n': n, 'p50_ms': p50, 'p75_ms': p75, 'mean_tpot_ms': tpot}
              for (node, work, decode, prompt_bin), (n, p50, p75, tpot) in sorted(fit(records.values(), 'prefill_work').items())]
    for name, value in [('replay.safe.json', report), ('prefill-curves.safe.json', output)]:
        with (out / name).open('x', encoding='utf-8') as sink:
            json.dump(value, sink, indent=2)
    print(json.dumps(report, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
