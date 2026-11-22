"""User-authorized standalone fixed-arrival AIPerf diagnostic; old runs are read-only."""
import argparse
import json
import math
import os
from pathlib import Path
import random
import re
import subprocess
import time
import traceback

import psutil

from runner import ROOT, ENVROOT, GIB, utc, save, sha, size_of, stop_benchmark
from native_stack import NativeStack, ASSETS, MODEL
from scheduler_probe import validate_cli

TIERS = [(128, 50), (256, 100), (512, 200), (1024, 400), (2048, 800), (4096, 1600)]
SECONDS = 60
WORKERS = 32


def prepare_traces(tiers):
    pool = [json.loads(line)['text'] for line in (ROOT / 'inputs.jsonl').read_text(encoding='utf-8').splitlines()]
    traces = {}
    (ROOT / 'traces').mkdir(exist_ok=False)
    for capacity, rate in tiers:
        path = ROOT / 'traces' / f'c{capacity:04d}-r{rate:04d}.jsonl'
        rng = random.Random(2026110303)
        with path.open('x', encoding='utf-8') as stream:
            for index in range(rate * SECONDS):
                payload = {'model': MODEL, 'messages': [{'role': 'user', 'content': pool[rng.randrange(len(pool))]}],
                           'temperature': 0, 'max_tokens': 512, 'stream': True}
                row = {'session_id': f'c{capacity}-{index:06d}', 'timestamp': index * 1000.0 / rate, 'payload': payload}
                stream.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
        traces[str(rate)] = {'path': str(path), 'sha256': sha(path), 'count': rate * SECONDS, 'capacity': capacity,
                             'last_timestamp_ms': (rate * SECONDS - 1) * 1000.0 / rate}
    return traces


def command(info, out, trace, rate):
    return [str(ENVROOT / 'venv/Scripts/aiperf.exe'), 'profile', '--model', info['model'],
            '--url', info['endpoint'].removesuffix('/v1/chat/completions'), '--endpoint-type', 'chat',
            '--api-key', info['api_key'], '--streaming', '--fixed-schedule',
            '--input-file', str(trace), '--custom-dataset-type', 'mooncake_trace',
            '--dataset-sampling-strategy', 'sequential', '--benchmark-duration', str(SECONDS),
            '--request-count', str(rate * SECONDS), '--benchmark-grace-period', '150',
            '--request-timeout-seconds', '120', '--wait-for-model-timeout', '0',
            '--tokenizer', 'builtin', '--use-server-token-count', '--use-legacy-max-tokens',
            '--random-seed', '2026110303', '--workers-max', str(WORKERS), '--record-processors', '4',
            '--ui', 'none', '--no-gpu-telemetry', '--export-level', 'raw', '--artifact-dir', str(out / 'artifacts')]


def environment(out):
    env = os.environ.copy()
    env.update(TIKTOKEN_CACHE_DIR=str(ENVROOT / 'tiktoken-cache'), HF_HUB_OFFLINE='1',
               TOKENIZERS_PARALLELISM='false', NO_PROXY='127.0.0.1,localhost', no_proxy='127.0.0.1,localhost',
               PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1',
               TEMP=str(out / 'temp'), TMP=str(out / 'temp'),
               AIPERF_DATASET_MMAP_CACHE_DIR=str(ROOT / 'dataset-mmap-cache'),
               AIPERF_DATASET_MMAP_BASE_PATH=str(out / 'mmap'), AIPERF_DATASET_MMAP_CACHE_ENABLED='false',
               AIPERF_HTTP_CONNECTION_LIMIT='65000', AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD='24',
               AIPERF_ZMQ_PULL_MAX_CONCURRENCY='1024', AIPERF_TIMING_HIGH_RES_TIMER='true')
    return env


def run_arm(stack, capacity, rate, arm, trace, state):
    case = f'c{capacity:04d}-{arm}'
    out = ROOT / 'batches' / case
    out.mkdir(parents=True, exist_ok=False)
    stack.capacity = capacity
    window = {'case': case, 'requested_rate': rate, 'capacity': capacity, 'arm': arm, 'state': 'preparing',
              'seconds': SECONDS, 'planned_requests': rate * SECONDS, 'started_at_utc': utc(),
              'failure': None, 'exit_code': None, 'limitations': [], 'owned_children_still_alive': []}
    save(out / 'window.json', window)
    state.update(state='preparing', case=case)
    save(ROOT / 'checkpoint.json', state)
    print(json.dumps({'event': 'preparing', 'case': case}), flush=True)
    proc, children = None, {}
    try:
        info = stack.start_arm(arm, out, case)
        stack.prime(arm)
        stack.snapshot(out, 'before')
        (out / 'temp').mkdir()
        argv = command(info, out, trace, rate)
        save(out / 'resolved-schedule-check.json', validate_cli(argv[2:]))
        redacted = list(argv)
        redacted[redacted.index('--api-key') + 1] = '<task-local-redacted>'
        save(out / 'launch.json', {'at_utc': utc(), 'argv': redacted, 'trace_sha256': sha(trace),
                                  'requested_rate': rate, 'capacity': capacity, 'concurrency_gate': None,
                                  'http_connection_limit_per_worker': 65000, 'workers_max': WORKERS,
                                  'record_processors': 4, 'callback_concurrency': 1024})
        begin = time.monotonic()
        last_disk_check = -10.0
        evidence_bytes = 0
        psutil.cpu_percent(interval=None)
        with (out / 'aiperf.stdout.log').open('xb') as stdout, (out / 'aiperf.stderr.log').open('xb') as stderr, (out / 'resources.jsonl').open('x', encoding='utf-8') as samples:
            proc = subprocess.Popen(argv, cwd=out, env=environment(out), stdout=stdout, stderr=stderr,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            window.update(state='running', aiperf_pid=proc.pid, benchmark_started_at_utc=utc())
            save(out / 'window.json', window)
            state.update(state='running', case=case, aiperf_pid=proc.pid)
            save(ROOT / 'checkpoint.json', state)
            print(json.dumps({'event': 'window_started', 'case': case, 'pid': proc.pid}), flush=True)
            while proc.poll() is None:
                try:
                    for child in psutil.Process(proc.pid).children(recursive=True):
                        children[child.pid] = child.create_time()
                except psutil.NoSuchProcess:
                    pass
                elapsed = time.monotonic() - begin
                if elapsed - last_disk_check >= 10:
                    evidence_bytes = size_of(out)
                    last_disk_check = elapsed
                sample = {'at_utc': utc(), 'elapsed_seconds': elapsed,
                          'available_memory_bytes': psutil.virtual_memory().available,
                          'volume_free_bytes': psutil.disk_usage(ROOT.anchor).free,
                          'evidence_bytes': evidence_bytes, 'host_cpu_percent': psutil.cpu_percent(interval=None),
                          'processes': []}
                for pid in [proc.pid, *children.keys(), *stack.live_pids()]:
                    try:
                        child = psutil.Process(pid)
                        sample['processes'].append({'pid': pid, 'rss': child.memory_info().rss})
                    except psutil.NoSuchProcess:
                        pass
                try:
                    _, _, raw = stack._request(f"http://127.0.0.1:{stack._ports['mock']}/metrics", timeout=2)
                    values = re.findall(r'^vllm:num_requests_running(?:\{[^\n]*\})?\s+([0-9.]+)', raw.decode(), re.M)
                    sample['mock_running'] = sum(map(float, values)) if values else None
                except Exception as error:
                    sample['mock_probe_error'] = repr(error)
                samples.write(json.dumps(sample) + '\n')
                samples.flush()
                reason = None
                if sample['available_memory_bytes'] < 4 * GIB:
                    reason = 'available_memory_below_4GiB'
                elif sample['volume_free_bytes'] < 24 * GIB:
                    reason = 'volume_free_below_24GiB'
                elif evidence_bytes > 4 * GIB:
                    reason = 'arm_evidence_exceeds_4GiB'
                elif elapsed > 480:
                    reason = 'aiperf_outer_timeout_480s'
                if reason:
                    window['limitations'].append(reason)
                    raise RuntimeError(reason)
                time.sleep(1)
        window.update(exit_code=proc.wait(), benchmark_wall_seconds=time.monotonic() - begin)
        if window['exit_code'] != 0:
            raise RuntimeError(f"AIPerf exit {window['exit_code']}")
        path = out / 'artifacts/profile_export_aiperf.json'
        if not path.is_file():
            raise RuntimeError('AIPerf summary missing')
        summary = json.loads(path.read_text(encoding='utf-8'))
        window['brief'] = {key: summary.get(key) for key in ('request_count', 'error_request_count', 'request_throughput',
                         'time_to_first_token', 'inter_token_latency', 'output_token_throughput', 'effective_concurrency')}
        window['state'] = 'complete'
    except Exception as error:
        window.update(state='failed', failure=repr(error), traceback=traceback.format_exc())
    finally:
        window['owned_children_still_alive'] = stop_benchmark(proc, children)
        if proc is not None:
            window['exit_code'] = proc.poll()
        try:
            stack.snapshot(out, 'after')
        except Exception as error:
            window['snapshot_failure'] = repr(error)
        try:
            stack.stop_arm()
        except Exception as error:
            window.update(state='failed', cleanup_failure=repr(error))
        window['finished_at_utc'] = utc()
        save(out / 'window.json', window)
        print(json.dumps({'event': 'window_closed', 'case': case, 'state': window['state'],
                          'failure': window['failure'], 'limitations': window['limitations']}), flush=True)
    if window['owned_children_still_alive'] or window.get('cleanup_failure'):
        raise RuntimeError('owned processes not confirmed stopped')
    return window


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--capacities', type=int, nargs='+', default=[capacity for capacity, rate in TIERS])
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--run-frozen', action='store_true')
    args = parser.parse_args()
    if args.run_frozen:
        protocol = json.loads((ROOT / 'protocol.json').read_text(encoding='utf-8'))
        for name, digest in protocol['script_sha256'].items():
            if sha(ROOT / name) != digest:
                raise RuntimeError(f'frozen script changed: {name}')
        for trace in protocol['trace_files'].values():
            if sha(Path(trace['path'])) != trace['sha256']:
                raise RuntimeError('frozen trace changed')
        return execute(protocol)
    if any(capacity not in dict(TIERS) for capacity in args.capacities):
        raise ValueError('unsupported capacity')
    tiers = [(capacity, dict(TIERS)[capacity]) for capacity in args.capacities]
    with (ROOT / 'campaign-reservation.json').open('x', encoding='utf-8') as stream:
        json.dump({'at_utc': utc(), 'purpose': 'user-authorized 128+ open-loop diagnostic'}, stream)
    traces = prepare_traces(tiers)
    save(ROOT / 'preflight-config.json', {str(rate): validate_cli(command(
         {'model': MODEL, 'endpoint': 'http://127.0.0.1:1/v1/chat/completions', 'api_key': '<offline>'},
         ROOT / 'batches' / f'c{capacity:04d}-baseline', Path(traces[str(rate)]['path']), rate)[2:]) for capacity, rate in tiers})
    protocol = {'schema': 'aiperf_fixed_arrival_openloop_v1', 'at_utc': utc(),
                'tiers': [{'capacity': capacity, 'requested_rate': rate} for capacity, rate in tiers],
                'rates_rps': [rate for capacity, rate in tiers],
                'arms': ['baseline', 'l3'], 'seconds_each': SECONDS, 'trace_files': traces,
                'baseline': 'direct Mock', 'l3': 'full Gateway L1/L2/L3 with real embedding/reranker/Qdrant',
                'arrival_mode': 'fixed_schedule mooncake_trace; timestamps i/rate in milliseconds; unique single-turn session IDs',
                'input_sequence': 'same frozen trace file and seed for both arms; cross-rate traces share same random-pool prefix',
                'input_pool_size': 14400, 'pool_sha256': sha(ROOT / 'inputs.jsonl'),
                'capacity_policy': 'Mock max-inflight and Gateway instance/queues equal original capacity tier',
                'rate_selection': '50/100/200/400/800/1600RPS approximate the prior closed-loop baseline successful throughput for capacity128..4096; both arms use same planned arrival trace',
                'client_concurrency_gate': None, 'prefill_concurrency_gate': None,
                'workers_max': WORKERS, 'http_connection_limit_each_worker': 65000,
                'callback_concurrency': 1024, 'heartbeat_missed_threshold': 24, 'record_processors': 4,
                'request_timeout_seconds': 120, 'grace_seconds': 150, 'outer_timeout_seconds': 480,
                'available_memory_floor_bytes': 4 * GIB, 'prestart_memory_floor_bytes': 8 * GIB,
                'disk_free_floor_bytes': 24 * GIB, 'arm_evidence_limit_bytes': 4 * GIB,
                'whole_evidence_limit_bytes': 32 * GIB,
                'arrival_rate_relative_tolerance': .01, 'duration_boundary_tolerance_seconds': .25,
                'credit_schedule_residual_p99_limit_ms': 50, 'start_schedule_residual_p99_limit_ms': 100,
                'cache_initial_state': 'fresh process/collection each arm, same four source primes; no prior warm cache',
                'mock_model': {'base_latency_ms': 120, 'tpot_ms': 8, 'queue_threshold': 16,
                               'queue_slope_ms': 30, 'queue_max_ms': 800, 'batch_threshold': 6,
                               'batch_slope': .08, 'batch_max_multiple': 4, 'rng_seed': 2026110101},
                'unit': 'server-reported Mock work units, including cached delivery; not real-model tokens',
                'failure_policy': 'retain failed/underdelivered/resource-stopped cells; no retries selecting good outcomes',
                'historical_campaign': 'unchanged; no previous finite campaign resumed',
                'assets': {key: {'path': str(path), 'sha256': digest} for key, (path, digest) in ASSETS.items()},
                'script_sha256': {name: sha(ROOT / name) for name in ('openloop_runner.py', 'runner.py', 'native_stack.py', 'scheduler_probe.py')}}
    save(ROOT / 'protocol.json', protocol)
    if args.prepare_only:
        save(ROOT / 'checkpoint.json', {'state': 'prepared', 'expected_windows': len(tiers) * 2})
        return 0
    return execute(protocol)


def execute(protocol):
    tiers = protocol['tiers']
    traces = protocol['trace_files']
    state = {'state': 'starting', 'started_at_utc': utc(), 'completed_windows': 0, 'attempted_windows': 0,
             'expected_windows': len(tiers) * 2, 'failed_windows': []}
    save(ROOT / 'checkpoint.json', state)
    stack = None
    try:
        if psutil.virtual_memory().available < 8 * GIB:
            raise RuntimeError('prestart available memory below 8GiB')
        stack = NativeStack(ROOT, capacity=tiers[0]['capacity'])
        stack.start_dependencies()
        for tier in tiers:
            capacity, rate = tier['capacity'], tier['requested_rate']
            for arm in ('baseline', 'l3'):
                if psutil.virtual_memory().available < 8 * GIB:
                    raise RuntimeError('between-cell available memory below 8GiB')
                result = run_arm(stack, capacity, rate, arm, Path(traces[str(rate)]['path']), state)
                state['attempted_windows'] += 1
                if result['state'] == 'complete':
                    state['completed_windows'] += 1
                else:
                    state['failed_windows'].append(result['case'])
                with (ROOT / 'campaign-results.jsonl').open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(result, ensure_ascii=False) + '\n')
                save(ROOT / 'checkpoint.json', state)
                if result['state'] != 'complete' and not (ROOT / 'batches' / result['case'] / 'artifacts/profile_export_aiperf.json').exists():
                    raise RuntimeError('client/setup/export failure without native statistics; stop dispatch for diagnosis')
                if size_of(ROOT) > 32 * GIB:
                    raise RuntimeError('whole evidence exceeds 32GiB')
        state['state'] = 'complete_with_failures' if state['failed_windows'] else 'complete'
    except Exception as error:
        state.update(state='incomplete', failure=repr(error), traceback=traceback.format_exc())
        print(json.dumps({'event': 'campaign_error', 'error': repr(error)}), flush=True)
    finally:
        try:
            if stack is not None:
                stack.close()
            state['cleanup'] = 'owned process exit observed; semantic drain not proved'
        except Exception as error:
            state.update(state='incomplete', cleanup_failure=repr(error))
        state['finished_at_utc'] = utc()
        save(ROOT / 'checkpoint.json', state)
    return 0 if state['state'].startswith('complete') else 1


if __name__ == '__main__':
    raise SystemExit(main())
