"""Independent exploratory AIPerf run. No production files are modified."""
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import time
import urllib.request

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent / 'routecache-final-engineering-20261106'
AIPERF = OUT.parent / 'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Scripts/aiperf.exe'
MODEL = 'qwen2.5-14b-instruct'
PORTS = [19101, 19102, 19103, 19104]
WAVES = [
    [(120, 8), (160, 10), (260, 14), (320, 18)],
    [(160, 10), (120, 8), (320, 18), (260, 14)],
    [(320, 18), (160, 10), (120, 8), (260, 14)],
    [(260, 14), (320, 18), (160, 10), (120, 8)],
    [(120, 8), (260, 14), (320, 18), (160, 10)],
    [(160, 10), (120, 8), (260, 14), (320, 18)],
]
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
    proc = subprocess.Popen([str(x) for x in args], cwd=ROOT, stdout=handle,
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


def wave(phase):
    def update(item):
        index, (base, tpot) = item
        start = time.monotonic_ns()
        actual = http(PORTS[index], f'/admin/config?baseLatencyMs={base}&tpotMs={tpot}', method='POST')
        if actual.get('base_latency_ms') != base or actual.get('tpot_ms') != tpot:
            raise RuntimeError(f'Mock {index+1} did not apply wave {phase}: {actual}')
        return {'node': index + 1, 'requested_base_ms': base,
                'requested_tpot_ms': tpot, 'monotonic_ns': start,
                'returned_monotonic_ns': time.monotonic_ns(), 'actual': actual}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(update, enumerate(WAVES[phase])))


def run_face(face):
    folder = OUT / face
    folder.mkdir()
    owned = []
    result = {'face': face, 'started_at': now(), 'waves': [], 'cleanup': []}
    try:
        for index, port in enumerate(PORTS):
            base, tpot = WAVES[0][index]
            args = [ROOT / 'bin/mock-backend.exe', '-addr', f'127.0.0.1:{port}',
                    '-node-id', f'mock-{index + 1}', '-model-name', MODEL,
                    '-base-latency-ms', str(base), '-tpot-ms', str(tpot),
                    '-tokens-min', '64', '-tokens-max', '64',
                    '-queue-threshold', '16', '-queue-slope-ms', '40',
                    '-max-queue-delay-ms', '1500', '-max-inflight', '512',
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
                '--endpoint-type', 'chat', '--streaming', '--concurrency', '128',
                '--benchmark-duration', '60', '--benchmark-grace-period', '30',
                '--request-timeout-seconds', '30', '--request-count', '100000',
                '--wait-for-model-timeout', '0', '--workers-max', '4',
                '--record-processors', '2', '--input-file', str(OUT / 'inputs.jsonl'),
                '--custom-dataset-type', 'random_pool', '--conversation-num', '14400',
                '--tokenizer', 'builtin', '--use-server-token-count',
                '--use-legacy-max-tokens', '--extra-inputs', 'max_tokens:64',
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
        phase = 0
        last_sample = -10
        exported_at = None
        with (folder / 'telemetry.jsonl').open('w', encoding='utf-8') as telemetry:
            while bench.poll() is None:
                tick = time.monotonic()
                if tick - began > 240:
                    raise RuntimeError(f'{face}: AIPerf exceeded 240s total deadline')
                states = [http(p, '/admin/status') for p in PORTS]
                if anchor is None and any(s.get('inflight', 0) or s.get('completed', 0) for s in states):
                    anchor = tick
                    result['first_load_observed_at'] = now()
                    result['wave_anchor_monotonic_ns'] = time.monotonic_ns()
                    print(f'{now()} {face}: measurement load observed', flush=True)
                elapsed = tick - anchor if anchor is not None else None
                if elapsed is not None and elapsed < 60:
                    next_phase = min(int(elapsed // 10), 5)
                    if next_phase > phase:
                        phase = next_phase
                        changed = wave(phase)
                        result['waves'].append({'phase': phase, 'elapsed_s': elapsed,
                                                'at': now(), 'changes': changed})
                        save(folder / 'receipt.json', result)
                        print(f'{now()} {face}: wave {phase} at {elapsed:.3f}s', flush=True)
                if tick - last_sample >= 1:
                    sample = {'at': now(), 'monotonic_ns': time.monotonic_ns(),
                              'load_elapsed_s': elapsed, 'phase': phase, 'nodes': states}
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
    with (OUT / 'inputs.jsonl').open('w', encoding='utf-8') as handle:
        for index in range(14400):
            handle.write(json.dumps({'text': f'Sample {index:05d}. Explain briefly how an inference gateway handles cache lookup, queueing, and streamed output.'}) + '\n')
    manifest = {'created_at': now(), 'purpose': 'exploratory dynamic-routing only; two arms, no formal acceptance',
                'source_root': str(ROOT), 'platform': platform.platform(), 'cpu_count': os.cpu_count(),
                'concurrency': 128, 'duration_s': 60, 'grace_s': 30,
                'fixed_mock_output_units': 64, 'warmup_requests': 0,
                'wave_interval_s': 10, 'waves_base_ms_tpot_ms': WAVES,
                'wave_anchor': 'first observed Mock inflight/completion, polling <=0.12s before load',
                'order': ['baseline', 'gateway'], 'mock_prefix_cache': False,
                'gateway_cache': False, 'gateway_prefix_affinity': False,
                'sha256': {name: sha(ROOT / 'bin' / name) for name in ['gateway.exe', 'baseline.exe', 'mock-backend.exe']}}
    manifest['sha256']['config.yaml'] = sha(OUT / 'config.yaml')
    manifest['sha256']['inputs.jsonl'] = sha(OUT / 'inputs.jsonl')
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
