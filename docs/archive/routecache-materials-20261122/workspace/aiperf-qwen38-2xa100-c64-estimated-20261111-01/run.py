"""C64 D/G comparison using two shared, explicitly estimated A100 resources."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import urllib.request

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent / 'routecache-final-engineering-20261106'
PREVIOUS = OUT.parent / 'aiperf-4mock-trace-c64-20261111-01'
AIPERF = OUT.parent / 'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Scripts/aiperf.exe'
PORTS = [19101, 19102, 19103, 19104]
OWNED = []
HANDLES = []


def now():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat()


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def http(port, endpoint):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{endpoint}', timeout=4) as response:
        body = response.read().decode('utf-8')
    return json.loads(body) if body.lstrip().startswith(('{', '[')) else body


def start(args, log):
    handle = log.open('wb')
    HANDLES.append(handle)
    child_env = os.environ.copy()
    child_env.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    proc = subprocess.Popen([str(a) for a in args], cwd=ROOT, env=child_env,
                            stdout=handle, stderr=subprocess.STDOUT,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    OWNED.append(proc)
    return proc


def stop(proc):
    if proc.poll() is None:
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True, timeout=20)
        proc.wait(timeout=10)


def ready(port, endpoint, proc):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f'process {proc.pid} exited {proc.returncode}; see logs')
        try:
            return http(port, endpoint)
        except (OSError, ValueError):
            time.sleep(.2)
    raise RuntimeError(f'readiness deadline exceeded for {port}{endpoint}')


def face_run(face, model):
    folder = OUT / face
    folder.mkdir()
    processes = []
    receipt = {'face': face, 'started_at': now(), 'calibration_status': 'estimated',
               'runtime_parameter_changes': [], 'cleanup': []}
    try:
        cluster_args = [OUT / 'bin/shared-gpu.exe', '-profile', OUT / 'profile/qwen38-27b-2xa100-int4.json',
                        '-mode', 'serve', '-allow-estimated']
        cluster = start(cluster_args, folder / 'cluster.log')
        processes.append(cluster)
        for port in PORTS:
            ready(port, '/health', cluster)
        port = 19091 if face == 'baseline' else 19090
        proxy_args = ([ROOT / 'bin/baseline.exe', '-addr', f'127.0.0.1:{port}', '-backends',
                       ','.join(f'http://127.0.0.1:{p}' for p in PORTS)] if face == 'baseline' else
                      [ROOT / 'bin/gateway.exe', '-config', OUT / 'config.yaml'])
        proxy = start(proxy_args, folder / f'{face}.log')
        processes.append(proxy)
        ready(port, '/healthz', proxy)
        time.sleep(3)
        receipt['cluster_command'] = [str(a) for a in cluster_args]
        receipt['initial_status'] = [http(p, '/admin/status') for p in PORTS]
        args = [AIPERF, 'profile', '--model', model, '--url', f'http://127.0.0.1:{port}',
                '--endpoint-type', 'chat', '--streaming', '--concurrency', '64',
                '--benchmark-duration', '60', '--benchmark-grace-period', '120',
                '--request-timeout-seconds', '120', '--request-count', '19366',
                '--wait-for-model-timeout', '0', '--workers-max', '4', '--record-processors', '2',
                '--input-file', OUT / 'inputs.jsonl', '--custom-dataset-type', 'single_turn',
                '--dataset-sampling-strategy', 'sequential', '--tokenizer', 'builtin',
                '--use-server-token-count', '--use-legacy-max-tokens',
                '--extra-inputs', 'temperature:0', '--random-seed', '20261111',
                '--export-level', 'raw', '--artifact-dir', folder / 'aiperf']
        if face == 'gateway':
            args += ['--api-key', 'sk-bench-local']
        receipt['command'] = [str(a) for a in args]
        save(folder / 'receipt.json', receipt)
        bench = start(args, folder / 'console.log')
        processes.append(bench)
        print(f'{now()} {face}: C64 AIPerf starting; ESTIMATED shared hardware', flush=True)
        deadline = time.monotonic() + 300
        first = None
        exported_at = None
        with (folder / 'telemetry.jsonl').open('w', encoding='utf-8') as telemetry:
            while bench.poll() is None:
                if time.monotonic() > deadline:
                    raise RuntimeError(f'{face}: 300 second execution deadline exceeded')
                if cluster.poll() is not None or proxy.poll() is not None:
                    raise RuntimeError(f'{face}: owned service stopped during benchmark')
                states = [http(p, '/admin/status') for p in PORTS]
                tick = time.monotonic()
                if first is None and any(s.get('inflight', 0) or s.get('completed', 0) for s in states):
                    first = tick
                    receipt['first_load_observed_at'] = now()
                    print(f'{now()} {face}: load observed', flush=True)
                sample = {'at': now(), 'monotonic_ns': time.monotonic_ns(),
                          'load_elapsed_s': tick - first if first is not None else None,
                          'nodes': states}
                if face == 'gateway':
                    sample['gateway_metrics'] = http(port, '/metrics')
                telemetry.write(json.dumps(sample, ensure_ascii=False) + '\n')
                telemetry.flush()
                export = folder / 'aiperf/profile_export_aiperf.json'
                if export.exists():
                    exported_at = exported_at or tick
                    if tick - exported_at > 35 and all(s.get('inflight', 0) == 0 for s in states):
                        receipt['client_shutdown_forced_after_export'] = True
                        stop(bench)
                        break
                time.sleep(.2 if first is None else 1)
        receipt['aiperf_exit_code'] = bench.poll()
        receipt['final_status'] = [http(p, '/admin/status') for p in PORTS]
        receipt['finished_at'] = now()
        export = json.loads((folder / 'aiperf/profile_export_aiperf.json').read_text(encoding='utf-8'))
        receipt['export_is_complete'] = export.get('is_complete')
        print(f'{now()} {face}: export_complete={export.get("is_complete")}, exit={bench.poll()}', flush=True)
        if export.get('is_complete') is not True:
            raise RuntimeError(f'{face}: incomplete export')
        return receipt
    except BaseException as exc:
        receipt['error'] = repr(exc)
        raise
    finally:
        for proc in reversed(processes):
            was_alive = proc.poll() is None
            stop(proc)
            receipt['cleanup'].append({'pid': proc.pid, 'terminated_after_measurement': was_alive,
                                       'exit_code': proc.returncode})
        save(folder / 'receipt.json', receipt)


def main():
    for port in PORTS + [19090, 19091]:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', port))
    if not (OUT / 'bin/shared-gpu.exe').is_file():
        raise RuntimeError('build the isolated shared-gpu binary before running')
    shutil.copytree(ROOT / 'services/mock-backend/profiles', OUT / 'profile')
    profile_path = OUT / 'profile/qwen38-27b-2xa100-int4.json'
    profile = json.loads(profile_path.read_text(encoding='utf-8'))
    if profile['calibration_status'] != 'estimated' or len(profile['gpus']) != 2 or len(profile['replicas']) != 4:
        raise RuntimeError('expected 2 estimated GPUs with 4 replicas')
    model = profile['model']['id']
    for name in ['inputs.jsonl', 'trace-map.jsonl', 'dataset-manifest.json', 'azure-conversation.csv']:
        shutil.copyfile(PREVIOUS / name, OUT / name)
    config = (ROOT / 'config/config.bench-4mock.yaml').read_text(encoding='utf-8')
    config = config.replace('127.0.0.1:18090', '127.0.0.1:19090')
    config = config.replace('qwen2.5-14b-instruct', model)
    for old, new in zip([9101, 9102, 9103, 9104], PORTS):
        config = config.replace(f'127.0.0.1:{old}', f'127.0.0.1:{new}')
    for old, new in [('mock-fast-1', 'mock-1'), ('mock-fast-2', 'mock-2'), ('mock-slow-1', 'mock-3'), ('mock-slow-2', 'mock-4')]:
        config = config.replace(f'id: "{old}"', f'id: "{new}"')
    (OUT / 'config.yaml').write_text(config, encoding='utf-8')
    plan = subprocess.run([str(OUT / 'bin/shared-gpu.exe'), '-profile', str(profile_path), '-mode', 'check', '-allow-estimated'],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    (OUT / 'profile-check.log').write_text(plan.stdout + plan.stderr, encoding='utf-8')
    if plan.returncode or not json.loads(plan.stdout).get('serve_ready'):
        raise RuntimeError('estimated hardware profile check failed')
    checked = subprocess.run([str(ROOT / 'bin/gateway.exe'), '-config', str(OUT / 'config.yaml'), '-check-config'],
                             capture_output=True, text=True, encoding='utf-8', errors='replace')
    (OUT / 'config-check.log').write_text(checked.stdout + checked.stderr, encoding='utf-8')
    if checked.returncode:
        raise RuntimeError('gateway configuration check failed')
    manifest = {'created_at': now(), 'calibration_status': 'estimated', 'source_root': str(ROOT),
                'purpose': 'hardware-constrained simulation, not a real A100/Qwen measurement',
                'target': 'Qwen3.8-27B INT4, 2xA100 80GB, 2 independent replicas per GPU',
                'concurrency': 64, 'duration_s': 60, 'grace_s': 120, 'request_timeout_s': 120,
                'order': ['baseline', 'gateway'], 'runtime_parameter_changes': [],
                'gateway_cache': False, 'gateway_prefix_affinity': False, 'mock_prefix_cache': False,
                'profile': profile,
                'sha256': {name: sha(OUT / name) for name in ['inputs.jsonl', 'trace-map.jsonl', 'azure-conversation.csv', 'config.yaml', 'profile/qwen38-27b-2xa100-int4.json', 'bin/shared-gpu.exe']}}
    manifest['sha256'].update({f'source-bin/{name}': sha(ROOT / 'bin' / name) for name in ['gateway.exe', 'baseline.exe']})
    save(OUT / 'manifest.json', manifest)
    results = [face_run(face, model) for face in ['baseline', 'gateway']]
    save(OUT / 'execution.json', {'finished_at': now(), 'results': results})


if __name__ == '__main__':
    try:
        main()
    finally:
        for process in reversed(OWNED):
            stop(process)
        for handle in HANDLES:
            handle.close()
