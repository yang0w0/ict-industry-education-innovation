"""Independent exploratory AIPerf run. No production files are modified."""
import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import socket
import subprocess
import time
import urllib.request

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent / 'routecache-final-engineering-20261106'
AIPERF = OUT.parent / 'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Scripts/aiperf.exe'
MODEL = 'qwen2.5-14b-instruct'
PORTS = [19101, 19102, 19103, 19104]
TRACE_URL = 'https://raw.githubusercontent.com/Azure/AzurePublicDataset/master/data/AzureLLMInferenceTrace_conv.csv'
TRACE_SHA256 = '2f1e5b666d4e3055fdbba98598ce2ec307767b9064e03e2fa46676dbcc7d0bf8'
TRACE_DOC = 'https://github.com/Azure/AzurePublicDataset/blob/master/AzureLLMInferenceDataset2023.md'
HANDLES = []
PROCESSES = []


def now():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def http(port, path, body=None, method=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=data,
                                 headers={'Content-Type': 'application/json'}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=3) as response:
            text = response.read().decode()
    except OSError as exc:
        raise RuntimeError(f'HTTP {method or req.get_method()} :{port}{path}: {exc}') from exc
    return json.loads(text) if text.lstrip().startswith(('{', '[')) else text


def launch(args, log):
    handle = log.open('wb')
    HANDLES.append(handle)
    child_env = os.environ.copy()
    child_env.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    proc = subprocess.Popen([str(x) for x in args], cwd=ROOT, stdout=handle, env=child_env,
                            stderr=subprocess.STDOUT,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    PROCESSES.append(proc)
    return proc


def stop(proc):
    if proc.poll() is None:
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                       capture_output=True, timeout=20)
        proc.wait(timeout=10)


def ready(port, path, proc):
    until = time.monotonic() + 20
    while time.monotonic() < until:
        if proc.poll() is not None:
            raise RuntimeError(f'process {proc.pid} exited: {proc.returncode}')
        try:
            return http(port, path)
        except OSError:
            time.sleep(.2)
    raise RuntimeError(f'not ready: {port}{path}')


def prepare_dataset():
    source = OUT / 'azure-conversation.csv'
    if not source.exists():
        with urllib.request.urlopen(TRACE_URL, timeout=40) as response:
            source.write_bytes(response.read())
    if sha(source) != TRACE_SHA256:
        raise RuntimeError('public trace SHA256 differs from inspected source')
    source_rows = list(csv.DictReader(source.open(encoding='utf-8', newline='')))
    indexed = list(enumerate(source_rows))
    random.Random(20261111).shuffle(indexed)
    clamped = 0
    with (OUT / 'inputs.jsonl').open('w', encoding='utf-8') as inputs, (OUT / 'trace-map.jsonl').open('w', encoding='utf-8') as mapping:
        for sequence, (original_index, row) in enumerate(indexed):
            source_input = int(row['ContextTokens'])
            output = int(row['GeneratedTokens'])
            mock_input = max(3, source_input)
            clamped += mock_input != source_input
            char_count = max(1, 2 * mock_input - 6)
            text = 'x' * char_count
            assert (len(text) + 4) // 2 + 1 == mock_input
            session_id = f'trace-{sequence:06d}'
            inputs.write(json.dumps({'session_id': session_id, 'text': text, 'output_length': output}) + '\n')
            mapping.write(json.dumps({'session_id': session_id, 'sequence': sequence, 'source_index': original_index,
                                      'timestamp': row['TIMESTAMP'], 'source_input_tokens': source_input,
                                      'mock_input_units': mock_input, 'output_units': output,
                                      'text_sha256': hashlib.sha256(text.encode()).hexdigest()}) + '\n')
    description = {'source_url': TRACE_URL, 'source_documentation': TRACE_DOC,
                   'source_sha256': TRACE_SHA256, 'license': 'CC-BY Attribution; see source documentation',
                   'attribution': 'Patel et al., Splitwise: Efficient generative LLM inference using phase splitting, ISCA 2024',
                   'rows': len(indexed), 'shuffle_seed': 20261111, 'sampling': 'fixed shuffled rows, sequential without replacement before request cap',
                   'timestamps_replayed': False, 'arrival': 'closed-loop concurrency 64, not original production timestamps',
                   'prompt_text': 'synthetic ASCII matching the existing Mock estimator, not a real tokenizer',
                   'input_units_clamped_2_to_3': clamped,
                   'source_timestamp_first': source_rows[0]['TIMESTAMP'], 'source_timestamp_last': source_rows[-1]['TIMESTAMP'],
                   'input_tokens': {'min': min(int(r['ContextTokens']) for r in source_rows), 'max': max(int(r['ContextTokens']) for r in source_rows)},
                   'output_units': {'min': min(int(r['GeneratedTokens']) for r in source_rows), 'max': max(int(r['GeneratedTokens']) for r in source_rows)}}
    save(OUT / 'dataset-manifest.json', description)
    print(f'{now()} dataset frozen: {len(indexed)} public trace length pairs', flush=True)
    return description


def run_face(face):
    folder = OUT / face
    folder.mkdir()
    owned = []
    result = {'face': face, 'started_at': now(), 'cleanup': [], 'runtime_parameter_changes': []}
    try:
        for index, port in enumerate(PORTS):
            args = [ROOT / 'bin/mock-backend.exe', '-addr', f'127.0.0.1:{port}',
                    '-node-id', f'mock-{index + 1}', '-model-name', MODEL,
                    '-base-latency-ms', '120', '-tpot-ms', '8',
                    '-tokens-min', '1000', '-tokens-max', '1000',
                    '-queue-threshold', '16', '-queue-slope-ms', '40',
                    '-max-queue-delay-ms', '1500', '-max-inflight', '200',
                    '-tpot-batch-profile', 'legacy',
                    '-prefix-cache-capacity', '0', '-seed', str(20261111 + index),
                    '-deterministic-request-seed']
            proc = launch(args, folder / f'mock-{index+1}.log')
            owned.append(proc)
            ready(port, '/health', proc)
        if face == 'baseline':
            port = 19091
            service_args = [ROOT / 'bin/baseline.exe', '-addr', f'127.0.0.1:{port}',
                            '-backends', ','.join(f'http://127.0.0.1:{p}' for p in PORTS)]
        else:
            port = 19090
            service_args = [ROOT / 'bin/gateway.exe', '-config', OUT / 'config.yaml']
        proxy = launch(service_args, folder / f'{face}.log')
        owned.append(proxy)
        ready(port, '/healthz', proxy)
        time.sleep(3)
        result['initial_status'] = [http(p, '/admin/status') for p in PORTS]
        args = [AIPERF, 'profile', '--model', MODEL, '--url', f'http://127.0.0.1:{port}',
                '--endpoint-type', 'chat', '--streaming', '--concurrency', '64',
                '--benchmark-duration', '60', '--benchmark-grace-period', '120',
                '--request-timeout-seconds', '120', '--request-count', '19366',
                '--wait-for-model-timeout', '0', '--workers-max', '4',
                '--record-processors', '2', '--input-file', str(OUT / 'inputs.jsonl'),
                '--custom-dataset-type', 'single_turn', '--dataset-sampling-strategy', 'sequential',
                '--tokenizer', 'builtin', '--use-server-token-count',
                '--use-legacy-max-tokens',
                '--extra-inputs', 'temperature:0', '--random-seed', '20261111',
                '--export-level', 'raw', '--artifact-dir', str(folder / 'aiperf')]
        if face == 'gateway':
            args += ['--api-key', 'sk-bench-local']
        result['command'] = [str(a) for a in args]
        save(folder / 'receipt.json', result)
        bench = launch(args, folder / 'console.log')
        owned.append(bench)
        print(f'{now()} {face}: AIPerf starting pid={bench.pid}', flush=True)
        began = time.monotonic()
        anchor = None
        last_sample = -10
        exported_at = None
        with (folder / 'telemetry.jsonl').open('w', encoding='utf-8') as telemetry:
            while bench.poll() is None:
                tick = time.monotonic()
                if tick - began > 300:
                    raise RuntimeError(f'{face}: AIPerf exceeded 300s total deadline')
                states = [http(p, '/admin/status') for p in PORTS]
                if anchor is None and any(s.get('inflight', 0) or s.get('completed', 0) for s in states):
                    anchor = tick
                    result['first_load_observed_at'] = now()
                    result['load_anchor_monotonic_ns'] = time.monotonic_ns()
                    print(f'{now()} {face}: measurement load observed', flush=True)
                elapsed = tick - anchor if anchor is not None else None
                if tick - last_sample >= 1:
                    sample = {'at': now(), 'monotonic_ns': time.monotonic_ns(),
                              'load_elapsed_s': elapsed, 'nodes': states}
                    if face == 'gateway':
                        sample['gateway_metrics'] = http(port, '/metrics')
                    telemetry.write(json.dumps(sample, ensure_ascii=False) + '\n')
                    telemetry.flush()
                    last_sample = tick
                export = folder / 'aiperf/profile_export_aiperf.json'
                if export.exists():
                    if exported_at is None:
                        exported_at = tick
                        print(f'{now()} {face}: AIPerf export written', flush=True)
                    if tick - exported_at > 35 and all(s.get('inflight', 0) == 0 for s in states):
                        result['client_shutdown_forced_after_export'] = True
                        stop(bench)
                        break
                time.sleep(.12 if anchor is None else .4)
        result['aiperf_exit_code'] = bench.poll()
        result['final_status'] = [http(p, '/admin/status') for p in PORTS]
        result['finished_at'] = now()
        export = folder / 'aiperf/profile_export_aiperf.json'
        if not export.exists():
            raise RuntimeError(f'{face}: no AIPerf export; see console.log')
        exported = json.loads(export.read_text(encoding='utf-8'))
        result['export_is_complete'] = exported.get('is_complete')
        print(f'{now()} {face}: complete={result["export_is_complete"]}, exit={bench.poll()}', flush=True)
        if exported.get('is_complete') is not True:
            raise RuntimeError(f'{face}: export incomplete')
        return result
    except BaseException as exc:
        result['error'] = repr(exc)
        raise
    finally:
        for proc in reversed(owned):
            was_alive = proc.poll() is None
            stop(proc)
            result['cleanup'].append({'pid': proc.pid, 'terminated_after_measurement': was_alive,
                                      'exit_code': proc.returncode})
        save(folder / 'receipt.json', result)


def main():
    for port in PORTS + [19090, 19091]:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', port))
    config = (ROOT / 'config/config.bench-4mock.yaml').read_text(encoding='utf-8')
    config = config.replace('127.0.0.1:18090', '127.0.0.1:19090')
    for old, new in zip([9101, 9102, 9103, 9104], PORTS):
        config = config.replace(f'127.0.0.1:{old}', f'127.0.0.1:{new}')
    (OUT / 'config.yaml').write_text(config, encoding='utf-8')
    dataset = prepare_dataset()
    manifest = {'created_at': now(), 'purpose': 'exploratory dynamic-routing only; two arms, no formal acceptance',
                'source_root': str(ROOT), 'platform': platform.platform(), 'cpu_count': os.cpu_count(),
                'concurrency': 64, 'duration_s': 60, 'grace_s': 120,
                'output_units': 'per-request public trace GeneratedTokens', 'warmup_requests': 0,
                'node_profile': {'base_latency_ms': 120, 'tpot_ms': 8, 'queue_threshold': 16,
                                 'queue_slope_ms': 40, 'max_queue_delay_ms': 1500, 'max_inflight': 200,
                                 'tpot_batch_profile': 'legacy', 'tokens_min': 1000, 'tokens_max': 1000},
                'runtime_speed_changes': False, 'homogeneous_nodes': True,
                'absolute_latency_calibration': 'UNKNOWN; existing project simulation curve, not calibrated GPU service times',
                'dataset': dataset, 'python_environment': {'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'},
                'order': ['baseline', 'gateway'], 'mock_prefix_cache': False,
                'gateway_cache': False, 'gateway_prefix_affinity': False,
                'sha256': {name: sha(ROOT / 'bin' / name) for name in ['gateway.exe', 'baseline.exe', 'mock-backend.exe']}}
    manifest['sha256']['config.yaml'] = sha(OUT / 'config.yaml')
    manifest['sha256']['inputs.jsonl'] = sha(OUT / 'inputs.jsonl')
    manifest['sha256']['trace-map.jsonl'] = sha(OUT / 'trace-map.jsonl')
    manifest['sha256']['azure-conversation.csv'] = sha(OUT / 'azure-conversation.csv')
    save(OUT / 'manifest.json', manifest)
    checked = subprocess.run([str(ROOT / 'bin/gateway.exe'), '-config', str(OUT / 'config.yaml'), '-check-config'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    (OUT / 'config-check.log').write_text(checked.stdout + checked.stderr, encoding='utf-8')
    if checked.returncode:
        raise RuntimeError('gateway config check failed')
    results = [run_face(face) for face in ['baseline', 'gateway']]
    save(OUT / 'execution.json', {'finished_at': now(), 'results': results})


if __name__ == '__main__':
    try:
        main()
    finally:
        for process in reversed(PROCESSES):
            stop(process)
        for handle in HANDLES:
            handle.close()
