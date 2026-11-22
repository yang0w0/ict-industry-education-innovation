"""Freeze and replay the unchanged first 40 pool requests with read-only taps.

This is C1 diagnosis, not a performance/30% acceptance run. Workspace parser
edits are deliberately excluded: execution binds the old accepted binary.
"""
from collections import Counter
import argparse
import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

import httpx
import psutil

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / 'l3-retrieval-opt-20261111-01'
BASELINE = OUT / 'aiperf-enforce-c64-20261112-01'
DELIVERY = ROOT.parent / 'l3-reuse-enforce-20261112-01'
BINARY = DELIVERY / 'checks-01/gateway.exe'
sys.path.insert(0, str(OUT))
import harness as h
import aiperf_compare as a
from console_control_v5 import interrupt_owned_console
from final_validate import fingerprint
from http_tap import Tap
h.owned.interrupt_owned_console = interrupt_owned_console


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, data):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)


def prefix(source, target):
    lines = []
    with source.open('rb') as stream:
        for _ in range(40):
            line = stream.readline()
            assert line.strip(), 'source pool does not contain the fixed 40-record prefix'
            lines.append(line)
    with target.open('xb') as stream:
        stream.write(b''.join(lines))
    return [json.loads(line) for line in lines]


def prepare(folder):
    folder.mkdir()
    original = read(BASELINE / 'PROTOCOL.json')
    assert sha(BINARY) == original['binary_sha256']
    inputs = prefix(BASELINE / 'on/inputs.jsonl', folder / 'inputs.jsonl')
    labels = prefix(BASELINE / 'on/labels.jsonl', folder / 'labels.jsonl')
    assert [row['session_id'] for row in inputs] == [row['session_id'] for row in labels]
    assert [row['sequence'] for row in labels] == list(range(40))
    assert Counter(row['cohort'] for row in labels) == {'NEW': 20, 'REPEAT': 20}
    families = Counter(row['family'] for row in labels if row['cohort'] == 'REPEAT')
    assert len(families) == 10 and set(families.values()) == {2}
    cfg = read(BASELINE / 'on/gateway/instance/config.json')
    assert cfg['cache']['read_only'] is True and cfg['cache']['l3']['reuse_shadow']['mode'] == 'enforce'
    assert cfg['cache']['l3']['execution_core'] == 'legacy'
    cfg['logging']['access_log'] = True
    cfg['cache']['l3']['vector_store']['address'] = 'http://127.0.0.1:28335'
    cfg['cache']['l3']['embedding']['endpoint'] = 'http://127.0.0.1:28184/v1/embeddings'
    cfg['cache']['l3']['reranker']['endpoint'] = 'http://127.0.0.1:28183/rerank'
    save(folder / 'config.json', cfg)
    commands = [copy.deepcopy(row) for row in original['dependency_commands'] if row['role'] != 'judge']
    assert {row['role'] for row in commands} == {'qdrant', 'embedding', 'reranker'}
    judge_source = BASELINE / 'mock_judge.py'
    judge = ROOT / 'mock_judge.py'
    if not judge.exists():
        judge.write_bytes(judge_source.read_bytes())
    assert sha(judge) == sha(judge_source) == original['mock_judge_sha256']
    commands.append(dict(role='judge', command=[sys.executable, '-u', str(judge), '--host', '127.0.0.1', '--port', '29115', '--output', str(folder / 'judge')]))
    save(folder / 'dependency-commands.json', commands)
    accepted = read(DELIVERY / 'FINAL-RECEIPT.json')
    save(folder / 'accepted-source.json', accepted['source_sha256'])
    protocol = dict(frozen_utc=dt.datetime.now(dt.timezone.utc).isoformat(), diagnosis_only=True,
        binary_sha256=sha(BINARY), accepted_source_snapshot_sha256=sha(folder / 'accepted-source.json'),
        current_workspace_source_not_claimed=True, c1_requests=40, repeat_denominator=20,
        family_counts=dict(families), selection='original frozen first 40 records, unchanged and chosen before this run; no HIT filtering',
        config_sha256=sha(folder / 'config.json'), inputs_sha256=sha(folder / 'inputs.jsonl'), labels_sha256=sha(folder / 'labels.jsonl'),
        source_inputs_sha256=sha(BASELINE / 'on/inputs.jsonl'), source_labels_sha256=sha(BASELINE / 'on/labels.jsonl'),
        runner_sha256=sha(Path(__file__)), tap_sha256=sha(ROOT / 'http_tap.py'), judge_sha256=sha(judge),
        original_protocol_sha256=sha(BASELINE / 'PROTOCOL.json'), original_config_sha256=sha(BASELINE / 'on/gateway/instance/config.json'),
        dependencies_sha256=sha(folder / 'dependency-commands.json'),
        baseline_options='same accepted profile, EDU cycle/delay, 4 Mock, score/margin/budgets; max_concurrent remains 2',
        changes=['C1 sequential client', 'restricted diagnostics/access log', 'loopback transparent endpoint taps'],
        limits=['observational overhead; not a performance result', '20 positive requests cannot apportion all previous 513 no_candidates',
                'missing production stage details remain UNKNOWN until matching-version M8 offline analysis'])
    save(folder / 'PROTOCOL.json', protocol)
    print(json.dumps(dict(state='PREPARED', folder=str(folder), requests=40, repeats=20, families=dict(families)), ensure_ascii=False))


def decode(response):
    answer, done, finished = [], False, False
    invalid = 0
    for line in response.text.splitlines():
        if not line.startswith('data:'):
            continue
        raw = line[5:].strip()
        if raw == '[DONE]':
            done = True
            continue
        try:
            packet = json.loads(raw)
            for choice in packet.get('choices', []):
                text = (choice.get('delta') or {}).get('content')
                if isinstance(text, str):
                    answer.append(text)
                finished |= choice.get('finish_reason') == 'stop'
        except (ValueError, AttributeError, TypeError):
            invalid += 1
    return dict(answer=''.join(answer), complete=response.status_code == 200 and done and finished and invalid == 0,
                done=done, finish_stop=finished, invalid_sse_packets=invalid)


def run(folder):
    protocol = read(folder / 'PROTOCOL.json')
    for path, field in ((BINARY, 'binary_sha256'), (Path(__file__), 'runner_sha256'), (ROOT / 'http_tap.py', 'tap_sha256'),
                        (folder / 'config.json', 'config_sha256'), (folder / 'inputs.jsonl', 'inputs_sha256'),
                        (folder / 'labels.jsonl', 'labels_sha256'), (ROOT / 'mock_judge.py', 'judge_sha256')):
        assert sha(path) == protocol[field], str(path)
    assert not (folder / 'execution.json').exists(), 'retain previous attempts'
    a.free_ports([28090, 28181, 28182, 28333, 28334, 28183, 28184, 28335, 29115, *a.PORTS])
    processes, taps = [], []
    cluster = a.Cluster(folder)
    execution = dict(state='RUNNING', binary_sha256=sha(BINARY), diagnosis_only=True)
    gateway = None
    records = []
    try:
        health = {'qdrant': (28333, '/healthz'), 'embedding': (28181, '/health'), 'reranker': (28182, '/health'), 'judge': (29115, '/health')}
        for item in read(folder / 'dependency-commands.json'):
            role = item['role']
            log = (folder / (role + '.log')).open('xb')
            env = {key: value for key, value in os.environ.items() if not key.upper().startswith('QDRANT__')}
            env.update(GOMAXPROCS='4', MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0', MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0')
            proc = subprocess.Popen(item['command'], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT, **h.owned.hidden_console())
            processes.append((role, proc, log))
            save(folder / (role + '-started.json'), dict(pid=proc.pid, command=item['command']))
            port, path = health[role]
            deadline = time.monotonic() + 120
            with httpx.Client(trust_env=False, timeout=2) as client:
                while time.monotonic() < deadline:
                    assert proc.poll() is None, role + ' exited'
                    try:
                        if client.get(f'http://127.0.0.1:{port}{path}').status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(.2)
                else:
                    raise TimeoutError(role + ' startup timeout')
            print(role + ': ready', flush=True)
        before_bank = fingerprint(h.scroll('opt_n11000_v4_hnsw32'))
        assert before_bank == read(OUT / 'final-v7-bank-before.json')
        save(folder / 'bank-before.json', before_bank)
        cluster.start()
        for role, port, upstream in [('qdrant', 28335, 'http://127.0.0.1:28333'), ('embedding', 28184, 'http://127.0.0.1:28181'), ('reranker', 28183, 'http://127.0.0.1:28182')]:
            tap = Tap(role, port, upstream, folder)
            taps.append(tap)
            tap.start()
        log = (folder / 'gateway.log').open('xb')
        env = dict(os.environ, GOMAXPROCS='4', MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0', MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='1')
        gateway = subprocess.Popen([str(BINARY), '-config', str(folder / 'config.json'), '-semantic-shutdown-drain', '8s'],
            cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **h.owned.hidden_console())
        save(folder / 'gateway-started.json', dict(pid=gateway.pid, binary_sha256=sha(BINARY)))
        labels = [json.loads(line) for line in (folder / 'labels.jsonl').open(encoding='utf-8')]
        inputs = [json.loads(line) for line in (folder / 'inputs.jsonl').open(encoding='utf-8')]
        with httpx.Client(trust_env=False, timeout=15, headers={'Authorization': 'Bearer ' + h.KEY}) as client:
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                assert gateway.poll() is None, 'gateway exited'
                try:
                    ready = client.get(h.BASE + '/readyz')
                    if ready.status_code == 200:
                        cache = client.get(h.BASE + '/debug/cache').json()
                        index = cache['semantic_l3'].get('stage1_index', {})
                        if index.get('ready') and index.get('entries') == 33000:
                            break
                except httpx.HTTPError:
                    pass
                time.sleep(.2)
            else:
                raise TimeoutError('gateway/index startup timeout')
            save(folder / 'cache-before.json', cache)
            run_deadline = time.monotonic() + 240
            for item, label in zip(inputs, labels):
                assert time.monotonic() < run_deadline
                assert item['session_id'] == label['session_id']
                marker = dict(sequence=label['sequence'], session_id=label['session_id'], cohort=label['cohort'], family=label.get('family'))
                for tap in taps:
                    tap.mark(marker)
                before = client.get(h.BASE + '/debug/cache').json()
                start = time.monotonic_ns()
                response = client.post(h.BASE + '/v1/chat/completions', json=item['payload'], headers={'X-Request-Id': f'c1diag-{label["sequence"]:03d}'})
                elapsed = (time.monotonic_ns() - start) / 1e6
                after = client.get(h.BASE + '/debug/cache').json()
                decoded = decode(response)
                hit = response.headers.get('x-cache-status') == 'HIT'
                reused = hit or response.headers.get('x-cache-status') == 'MERGED'
                record = dict(**marker, request=item['payload'], expected_answer=label['expected_answer'],
                    request_id=response.headers.get('x-request-id'), status=response.status_code,
                    cache_status=response.headers.get('x-cache-status'), cache_layer=response.headers.get('x-cache-layer'),
                    elapsed_ms=elapsed, **decoded, cache_before=before, cache_after=after,
                    correct_l3_hit=decoded['complete'] and hit and response.headers.get('x-cache-layer') == 'L3' and label['cohort'] == 'REPEAT' and decoded['answer'] == label['expected_answer'],
                    wrong_reuse=reused and (label['cohort'] == 'NEW' or decoded['answer'] != label['expected_answer']))
                records.append(record)
                save(folder / ('request-' + str(label['sequence']).zfill(3) + '.json'), record)
                for tap in taps:
                    tap.mark(None)
                assert record['complete'] and not record['wrong_reuse'], 'HTTP/SSE or reuse correctness failure'
                print(f"C1 {label['sequence'] + 1}/40 {label['cohort']} {record['cache_status']}", flush=True)
            save(folder / 'cache-after.json', after)
        a.close_owned(gateway, log, folder / 'gateway-closed.json')
        gateway = None
        traces = {}
        for line in (folder / 'gateway.log').open(encoding='utf-8', errors='replace'):
            at = line.find('{')
            if at < 0:
                continue
            try:
                row = json.loads(line[at:])
            except ValueError:
                continue
            if row.get('request_id'):
                traces[row['request_id']] = row.get('l3_diagnostic')
        save(folder / 'traces.json', {str(row['sequence']): traces.get(row['request_id']) for row in records})
        after_bank = fingerprint(h.scroll('opt_n11000_v4_hnsw32'))
        save(folder / 'bank-after.json', after_bank)
        assert after_bank == before_bank
        positive = [row for row in records if row['cohort'] == 'REPEAT']
        summary = dict(requests=len(records), repeats=len(positive), correct_l3_hits=sum(row['correct_l3_hit'] for row in positive),
            positive_correct_l3_hit_rate=sum(row['correct_l3_hit'] for row in positive) / len(positive),
            errors=sum(not row['complete'] for row in records), wrong_reuse=sum(row['wrong_reuse'] for row in records),
            bank_unchanged=True, observation_only=True, missing_candidate_stage_details='UNKNOWN until accepted-version M8 overlay explains captured native candidates')
        save(folder / 'summary.json', summary)
        execution.update(state='PASS', all_checks_pass=True, bank_unchanged=True)
    except BaseException as error:
        execution.update(state='FAIL', all_checks_pass=False, error=str(error), traceback=traceback.format_exc())
        raise
    finally:
        if gateway is not None:
            a.close_owned(gateway, log, folder / 'gateway-closed.json')
        cluster.close()
        for tap in reversed(taps):
            tap.close()
        for role, proc, log in reversed(processes):
            a.close_owned(proc, log, folder / (role + '-closed.json'))
        closures = {path.name: read(path) for path in folder.glob('*-closed.json')}
        execution['process_closures'] = closures
        execution['cleanup_no_forced_processes'] = all(not row['forced'] for row in closures.values())
        if not execution['cleanup_no_forced_processes']:
            execution.update(state='FAIL', all_checks_pass=False)
        execution['binary_unchanged'] = sha(BINARY) == protocol['binary_sha256']
        if not execution['binary_unchanged']:
            execution.update(state='FAIL', all_checks_pass=False)
        execution['finished_utc'] = dt.datetime.now(dt.timezone.utc).isoformat()
        save(folder / 'execution.json', execution)
        print(json.dumps(execution, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--prepare', action='store_true')
    group.add_argument('--run', action='store_true')
    parser.add_argument('--attempt', default='01')
    args = parser.parse_args()
    assert args.attempt.isascii() and args.attempt.isalnum()
    folder = ROOT / ('c1-' + args.attempt)
    if args.prepare:
        prepare(folder)
    elif args.run:
        run(folder)
    else:
        print('Prepared diagnostic runner; no services started. Use --prepare, then --run after coordination.')


if __name__ == '__main__':
    main()
