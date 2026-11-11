"""Invoke the pinned native AIPerf CLI; never implements business load generation."""
from __future__ import annotations

import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import core


def command(cfg, role, inputs, out, concurrency, seconds, count):
    n = cfg['native']
    argv = [sys.executable, '-m', 'aiperf', 'profile', '--model', cfg['model']]
    for url in cfg['topology'][role]['urls']:
        argv += ['--url', url]
    return argv + ['--endpoint-type', 'chat', '--streaming', '--input-file', str(inputs),
                   '--custom-dataset-type', 'raw_payload', '--dataset-sampling-strategy', 'sequential',
                   '--concurrency', str(concurrency), '--request-count', str(count),
                   '--benchmark-duration', str(seconds), '--benchmark-grace-period', str(n['grace_seconds']),
                   '--request-timeout-seconds', str(n['timeout_seconds']), '--wait-for-model-timeout', '0',
                   '--tokenizer', cfg['tokenizer'], '--use-server-token-count',
                   '--random-seed', str(n['random_seed']), '--workers-max', str(n['workers']),
                   '--record-processors', str(n['processors']), '--url-strategy', 'round_robin',
                   '--export-level', 'raw', '--export-http-trace', '--no-gpu-telemetry', '--no-server-metrics',
                   '--ui', 'none', '--log-level', 'WARNING', '--artifact-dir', str(out / 'artifacts')]


def resolve(argv):
    if importlib.metadata.version('aiperf') != '0.13.0':
        raise ValueError('Require aiperf==0.13.0')
    from aiperf.cli_commands.profile import app
    from aiperf.config.flags.resolver import resolve_config
    _, bound, unused = app.parse_args(argv[4:], exit_on_error=False, print_error=False)
    if unused:
        raise ValueError('Unparsed native flags')
    cli = bound.arguments['cli_config']
    resolved = resolve_config(cli, cli.config_file)
    phase = resolved.benchmark.get_profiling_phases()[0]
    data = resolved.benchmark.get_default_dataset()
    if str(data.format) != 'raw_payload' or str(data.sampling) != 'sequential' or str(phase.type) != 'concurrency':
        raise ValueError('Native format/sampling/load mode drift')
    return {'concurrency':phase.concurrency, 'duration':phase.duration, 'requests':phase.requests,
            'grace':phase.grace_period, 'format':str(data.format), 'sampling':str(data.sampling)}


def terminate_owned(process, observed=None):
    """Bounded exact parent + observed descendant cleanup; never touches services."""
    import psutil
    try:
        children = process.children(recursive=True)
    except psutil.NoSuchProcess:
        children = []
    owned = list((observed or {}).values()) + children + [process]
    live={}
    denied=[]
    for item in owned:
        try:
            if item.is_running():
                live[(item.pid,item.create_time())]=item
        except psutil.NoSuchProcess:
            pass
        except psutil.AccessDenied:
            denied.append(item.pid)
        except psutil.AccessDenied:
            denied.append(item.pid)
        except psutil.AccessDenied:
            denied.append(item.pid)
    owned=list(live.values())
    for item in owned:
        try:
            item.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(owned, timeout=5)
    for item in alive:
        try:
            item.kill()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(alive, timeout=5)
    return sorted(set(denied+[p.pid for p in alive]))


def run(cfg, role, inputs, out, concurrency, seconds, count, guard=None):
    import psutil
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    argv = command(cfg, role, inputs, out, concurrency, seconds, count)
    resolved = resolve(argv)
    core.write_json(out / 'command.json', {'argv':argv, 'resolved':resolved,
                    'key_env':cfg['topology'][role]['key_env'], 'input_sha256':core.sha(inputs)})
    spec = {'argv':argv, 'key_env':cfg['topology'][role]['key_env']}
    core.write_json(out / 'child.json', spec)
    env = os.environ.copy()
    env.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1',
               TOKENIZERS_PARALLELISM='false', AIPERF_DATASET_MMAP_CACHE_ENABLED='false',
               AIPERF_HTTP_CONNECTION_LIMIT=str(max(256, concurrency*2)))
    started = time.monotonic()
    limit = seconds + cfg['native']['grace_seconds'] + cfg['native']['startup_allowance_seconds']
    outcome = {'returncode':None, 'error':None, 'cleanup_alive':[], 'formal_acceptance':'NOT_EVALUATED'}
    with (out / 'stdout.log').open('xb') as stdout, (out / 'stderr.log').open('xb') as stderr:
        process = psutil.Popen([sys.executable, str(Path(__file__).resolve()), '_child', str(out/'child.json')],
                               env=env, cwd=core.ROOT, stdout=stdout, stderr=stderr)
        observed = {(process.pid,process.create_time()):process}
        try:
            while process.poll() is None:
                try:
                    for item in process.children(recursive=True):
                        observed[(item.pid,item.create_time())]=item
                except psutil.NoSuchProcess:
                    pass
                if time.monotonic() - started > limit:
                    raise TimeoutError('Native process lifecycle timeout')
                if guard:
                    guard()
                time.sleep(.25)
            outcome['returncode'] = process.returncode
        except BaseException as exc:
            outcome['error'] = type(exc).__name__
            outcome['cleanup_alive'] = terminate_owned(process,observed)
            if isinstance(exc, KeyboardInterrupt):
                raise
        finally:
            alive=[p for p in observed.values() if p.is_running()]
            if alive:
                outcome['cleanup_alive'] = terminate_owned(process,observed)
                if outcome['error'] is None:
                    outcome['error']='leftover_descendants'
            outcome['elapsed_seconds'] = time.monotonic() - started
            core.write_json(out / 'process.json', outcome)
    return outcome


def child(spec_path):
    spec = json.loads(Path(spec_path).read_text(encoding='utf-8'))
    argv = spec['argv']
    key = os.environ.get(spec['key_env'])
    if not key:
        raise ValueError('Missing endpoint credential environment variable')
    # Secret is never a process command-line argument, receipt value or shell interpolation.
    sys.argv = ['aiperf'] + argv[3:] + ['--api-key', key]
    from aiperf.cli import app
    app()


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != '_child':
        raise SystemExit('Use bench.py; this is the isolated native CLI child')
    child(sys.argv[2])
