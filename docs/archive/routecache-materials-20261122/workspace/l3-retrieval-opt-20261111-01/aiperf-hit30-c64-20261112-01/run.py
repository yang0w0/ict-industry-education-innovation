"""Frozen C64/60s goal candidate, unchanged full workload and GT."""
import argparse
import copy
import ctypes
import datetime as dt
import gc
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback

RUN = Path(__file__).resolve().parent
OUT = RUN.parent
DELIVERY = OUT.parent / 'l3-hit30-20261112-01'
BINARY = DELIVERY / 'checks-01/gateway.exe'
sys.path.insert(0, str(OUT))
import httpx
import psutil
import harness as h
import harness_v7 as v7
from final_validate import fingerprint
v7.BINARY = BINARY
v7.install()
import aiperf_compare as a
a.GATEWAY = BINARY

original_config = a.make_config


def make_config(collection, options, face):
    cfg = original_config(collection, options, face)
    if face == 'baseline':
        cfg['cache']['l3']['reuse_shadow']['enabled'] = False
        cfg['cache']['l3']['reuse_shadow']['mode'] = 'shadow'
    return cfg


a.make_config = make_config


def save(name, value):
    with (RUN / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def source_inventory():
    return {name: sha(h.ROOT / name) for name in read(DELIVERY / 'QUALIFIED.json')['source_sha256']}


def bank():
    points = h.scroll('opt_n11000_v4_hnsw32')
    result = fingerprint(points)
    del points
    gc.collect()
    return result


def judge_status():
    with httpx.Client(trust_env=False, timeout=3) as client:
        response = client.get('http://127.0.0.1:29115/status')
        response.raise_for_status()
        return response.json()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--blackbox-receipt', type=Path, default=DELIVERY / 'blackbox-01/receipt.json')
    args = parser.parse_args()
    if not args.run:
        print('Prepared only; --run starts the authorized local goal benchmark.')
        return
    assert not (RUN / 'PROTOCOL.json').exists(), 'retain previous attempts; use a new run folder'
    a.free_ports([28090, 28181, 28182, 28333, 28334, 29115, *a.PORTS])
    before_source = source_inventory()
    qualified = read(DELIVERY / 'QUALIFIED.json')
    assert qualified['all_checks_pass'] and before_source == qualified['source_sha256']
    binary_sha = sha(BINARY)
    assert binary_sha == qualified['binary_sha256']
    assert read(args.blackbox_receipt)['all_checks_pass']
    assert binary_sha == read(args.blackbox_receipt)['binary_sha256']
    save('source-before.json', before_source)
    preserved = [OUT / name for name in ('epoch-v7/dependencies-current.json', 'epoch-v7/selected-profile.json',
          'bin/candidate-v7-gateway.exe', 'delivery-sha256-v7.json', 'final-v7-positive-queries.jsonl',
          'aiperf_compare.py', 'harness.py', 'harness_v7.py')]
    preserved += [DELIVERY / 'QUALIFIED.json', DELIVERY / 'validation-02/checks.json',
                  args.blackbox_receipt,
                  OUT.parent / 'l3-reuse-shadow-20261112-01/delivery-sha256.json']
    before_files = {str(path): sha(path) for path in preserved}
    save('preserved-before.json', before_files)
    roots = {}
    for name, mode in (('on', 'enforce'),):
        selection = read(OUT / 'epoch-v7/selected-profile.json')
        selection['candidate_binary_sha256'] = binary_sha
        selection['options'].update({'execution_core': 'legacy', 'reuse_shadow.enabled': True, 'reuse_shadow.mode': mode,
             'reuse_shadow.endpoint': 'http://127.0.0.1:29115/judge', 'reuse_shadow.model': 'mock-semantic-reviewer',
             'reuse_shadow.api_key': '', 'reuse_shadow.timeout_ms': 1000, 'reuse_shadow.max_response_bytes': 65536,
             'reuse_shadow.max_candidates': 2, 'reuse_shadow.max_concurrent': 2, 'reuse_shadow.max_calls': 50000})
        selection_path = RUN / ('selection-' + name + '.json')
        save(selection_path.name, selection)
        roots[name] = a.prepare(argparse.Namespace(output=str(RUN / name), selection=str(selection_path),
             positive_queries='final-v7-positive-queries.jsonl', collection=selection['collection']))
    assert all(sha(roots['on'][0] / name) == sha(OUT / 'aiperf-enforce-c64-20261112-01/on' / name) for name in ('inputs.jsonl', 'labels.jsonl'))
    commands = [dict(role=item['role'], command=list(item['command']))
                for item in read(OUT / 'dependencies/processes.json') if item['role'] != 'mock']
    for item in commands:
        if item['role'] in ('embedding', 'reranker'):
            cmd = item['command']
            cmd[cmd.index('-t') + 1] = '4'
            assert '-tb' not in cmd and cmd[cmd.index('-ngl') + 1] == '0'
            cmd.extend(['-tb', '4'])
    commands.append(dict(role='judge', command=[sys.executable, '-u', str(RUN / 'mock_judge.py'),
                         '--host', '127.0.0.1', '--port', '29115', '--output', str(RUN / 'judge')]))
    save('PROTOCOL.json', dict(frozen_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
         runner_sha256=sha(Path(__file__)), mock_judge_sha256=sha(RUN / 'mock_judge.py'), binary_sha256=binary_sha,
         source_inventory_sha256=sha(RUN / 'source-before.json'), concurrency=64, dispatch_seconds=60,
         grace_seconds=120, order=['candidate_enforce'], all_gateway_cores='legacy',
         acceptance=dict(minimum_positive_correct_l3_hit_rate=0.30,
              denominator='all dispatched REPEAT requests, including errors and cancellations',
              require_zero_wrong_reuse=True, require_zero_main_http_errors=True),
         comparison='single frozen candidate; old baseline not rerun', four_mock_settings=roots['on'][1]['nodes'],
         frozen_manifests={name: sha(root / 'manifest.json') for name, (root, _) in roots.items()},
         dependency_commands=commands, judge_mode='received-order cyclic E/D/U with 20/35/50ms delay; no semantic/GT decision',
         limits=['single sequential run; different balanced-length prefixes; shared dependency warm-state',
                 'Mock judgments are scripted test opinions; actual HIT requires independent gates and is audited against frozen GT',
                 'legacy current arms are not direct repeats of previous staged measurements']))
    save('environment.json', dict(os=platform.platform(), python=sys.version, cpu_count=psutil.cpu_count(),
         cpu_physical=psutil.cpu_count(logical=False), memory_total=psutil.virtual_memory().total,
         memory_available=psutil.virtual_memory().available, disk_free=psutil.disk_usage(str(OUT)).free))
    processes = []
    execution = dict(state='RUNNING', started_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    awake = ctypes.WinDLL('kernel32', use_last_error=True).SetThreadExecutionState
    awake.argtypes = [ctypes.c_uint32]
    awake.restype = ctypes.c_uint32
    execution['sleep_inhibition_acquired'] = bool(awake(0x80000001))
    try:
        assert execution['sleep_inhibition_acquired']
        health = {'qdrant': (28333, '/healthz'), 'embedding': (28181, '/health'),
                  'reranker': (28182, '/health'), 'judge': (29115, '/health')}
        depenv = dict(os.environ, GOMAXPROCS='4', MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0',
                      MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0')
        for item in commands:
            role = item['role']
            log = (RUN / (role + '.log')).open('xb')
            proc = subprocess.Popen(item['command'], cwd=RUN, env=depenv, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT, **h.owned.hidden_console())
            processes.append((role, proc, log))
            save(role + '-started.json', dict(pid=proc.pid, command=item['command']))
            port, path = health[role]
            deadline = time.monotonic() + 120
            with httpx.Client(trust_env=False, timeout=2) as client:
                while time.monotonic() < deadline:
                    assert proc.poll() is None, role + ' exited during startup'
                    try:
                        if client.get(f'http://127.0.0.1:{port}{path}').status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(.2)
                else:
                    raise TimeoutError(role + ' startup timeout')
            print(role + ': ready', flush=True)
        before_bank = bank()
        save('bank-before.json', before_bank)
        assert before_bank == read(OUT / 'final-v7-bank-before.json')
        print('bank: sealed 33000-vector fingerprint matched', flush=True)
        arms = {}
        for name, root_name, face in (('candidate_enforce', 'on', 'gateway'),):
            root, manifest = roots[root_name]
            print(name + ': preparing C64/60s', flush=True)
            status_before = judge_status()
            save(name + '-judge-before.json', status_before)
            a.run_arm(root, manifest, face)
            status_after = judge_status()
            save(name + '-judge-after.json', status_after)
            labels = {row['session_id']: row for row in a.rows(root / 'labels.jsonl')}
            arms[name] = a.analyze_arm(root, face, labels)
            assert arms[name]['all_checks_pass'], name + ' evidence checks failed'
            if name == 'candidate_enforce':
                shadow = arms[name]['cache_after']['semantic_l3']['reuse_shadow']
                actual = status_after['received'] - status_before['received']
                assert actual <= shadow['calls_reserved'] <= 50000
                assert shadow['active'] == 0 and status_after['inflight'] == 0
            print(name + ': analysis complete', flush=True)
        repeat = arms['candidate_enforce']['groups']['REPEAT']
        required_hits = (3 * repeat['dispatched'] + 9) // 10
        target_reached = repeat['dispatched'] > 0 and repeat['correct_l3_hits'] >= required_hits
        save('summary.json', dict(arms=arms, all_checks_pass=all(arm['all_checks_pass'] for arm in arms.values()),
             goal_target_reached=target_reached, required_correct_repeat_hits=required_hits))
        after_bank = bank()
        save('bank-after.json', after_bank)
        assert before_bank == after_bank
        execution.update(state='PASS', all_checks_pass=True, bank_unchanged=True, goal_target_reached=target_reached)
    except BaseException as error:
        execution.update(state='FAIL', error=str(error), traceback=traceback.format_exc())
        raise
    finally:
        cleanup_errors = []
        closed = []
        for role, proc, log in reversed(processes):
            try:
                path = RUN / (role + '-closed.json')
                a.close_owned(proc, log, path)
                closed.append(dict(role=role, **read(path)))
            except BaseException as error:
                cleanup_errors.append(dict(role=role, error=str(error)))
        execution.update(owned_dependencies_closed=closed, cleanup_errors=cleanup_errors,
                         cleanup_no_forced_dependencies=not cleanup_errors and all(not item['forced'] for item in closed))
        after_source = source_inventory()
        save('source-after.json', after_source)
        after_files = {str(path): sha(path) for path in preserved}
        save('preserved-after.json', after_files)
        execution.update(source_unchanged=before_source == after_source, prior_files_unchanged=before_files == after_files,
                         binary_unchanged=sha(BINARY) == binary_sha, sleep_inhibition_released=bool(awake(0x80000000)),
                         finished_utc=dt.datetime.now(dt.timezone.utc).isoformat())
        if not all(execution.get(key) for key in ('source_unchanged', 'prior_files_unchanged', 'binary_unchanged',
                                                   'cleanup_no_forced_dependencies', 'sleep_inhibition_released')):
            execution['state'] = 'FAIL'
        save('execution.json', execution)
        print(json.dumps(execution, ensure_ascii=False), flush=True)
    assert execution['state'] == 'PASS'


if __name__ == '__main__':
    main()
