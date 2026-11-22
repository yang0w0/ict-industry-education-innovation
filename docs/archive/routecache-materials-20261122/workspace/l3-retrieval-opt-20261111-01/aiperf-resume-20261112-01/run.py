"""Resume the interrupted local comparison without changing sealed V7 files."""
import argparse
import ctypes
import datetime as dt
import gc
import hashlib
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
import time
import traceback

RUN = Path(__file__).resolve().parent
OUT = RUN.parent
sys.path.insert(0, str(OUT))
import httpx
import psutil
import harness as h
import harness_v7 as v7
from final_validate import fingerprint

v7.BINARY = RUN / 'gateway.exe'
v7.install()
import aiperf_compare as a
a.GATEWAY = v7.BINARY


def save(name, value):
    with (RUN / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inventory():
    names = set(read(OUT / 'epoch-v7/source-after.json'))
    names.update('internal/cache/' + n for n in (
        'semantic_reuse_verifier.go', 'semantic_reuse_verifier_http.go',
        'semantic_reuse_verifier_test.go'))
    return {n: digest(h.ROOT / n) for n in sorted(names)}


def bank():
    points = h.scroll('opt_n11000_v4_hnsw32')
    result = fingerprint(points)
    del points
    gc.collect()
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    if not args.run:
        print('Prepared runner; --run starts the authorized local benchmark.')
        return
    assert not (RUN / 'execution.json').exists(), 'retain completed/failed attempts'
    a.free_ports([28090, 28181, 28182, 28333, 28334, *a.PORTS])
    source_before = inventory()
    save('source-before.json', source_before)
    old = read(OUT / 'epoch-v7/source-after.json')
    changed = [n for n, item in old.items() if source_before[n] != item['sha256']]
    assert not changed, changed
    verifier_receipt = read(OUT.parent / 'verifier-complete-20261112-01/FINAL-RECEIPT.json')
    assert all(source_before['internal/cache/' + n] == sha
               for n, sha in verifier_receipt['source_after'].items())
    preserved = [OUT / 'epoch-v7/dependencies-current.json',
                 OUT / 'epoch-v7/selected-profile.json', OUT / 'bin/candidate-v7-gateway.exe',
                 OUT / 'delivery-sha256-v7.json', OUT / 'final-v7-positive-queries.jsonl',
                 OUT / 'aiperf_compare.py', OUT / 'harness.py', OUT / 'harness_v7.py']
    preserved_before = {str(p): digest(p) for p in preserved}
    save('preserved-before.json', preserved_before)
    save('environment.json', dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),
         os=platform.platform(), python=sys.version, cpu_count=psutil.cpu_count(),
         cpu_physical=psutil.cpu_count(logical=False), memory_total=psutil.virtual_memory().total,
         memory_available=psutil.virtual_memory().available,
         disk_free=psutil.disk_usage(str(OUT)).free, verifier_connected=False,
         runner_sha256=digest(Path(__file__)), scope='local Mock short comparison; no formal B24 or real LLM acceptance'))
    audit = OUT.parent / 'routecache-audit-opt-20261111-01'
    env = dict(os.environ, GOTOOLCHAIN='local', GOENV='off', GOWORK='off',
               CGO_ENABLED='0', GOMAXPROCS='4', GOCACHE=str(audit / 'gocache'),
               GOTMPDIR=str(audit / 'tmp'))
    assert not a.GATEWAY.exists()
    command = [str(audit / 'toolchain/go/bin/go.exe'), 'build', '-p', '1',
               '-mod=readonly', '-trimpath', '-ldflags=-X main.version=l3-resume-20261112',
               '-o', str(a.GATEWAY), './cmd/gateway']
    with (RUN / 'build.log').open('xb') as log:
        result = subprocess.run(command, cwd=h.ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    save('build.json', dict(command=command, exit_code=result.returncode,
                           sha256=digest(a.GATEWAY) if result.returncode == 0 else None))
    assert result.returncode == 0, 'current-source build failed'
    selection = read(OUT / 'epoch-v7/selected-profile.json')
    selection['candidate_binary_sha256'] = digest(a.GATEWAY)
    save('selection.json', selection)
    root, manifest = a.prepare(argparse.Namespace(output=str(RUN), selection=str(RUN / 'selection.json'),
                             positive_queries='final-v7-positive-queries.jsonl', collection=selection['collection']))
    save('run-context.json', dict(prior_thread='01a1ca2f-db92-7102-aad3-560bb9becf1b',
         candidate_source_sha256=digest(RUN / 'source-before.json'),
         inherited_profile_sha256=preserved_before[str(OUT / 'epoch-v7/selected-profile.json')],
         original_787_files_unchanged=True, verifier_component_verified_but_unconnected=True,
         workload='Previously exposed independent V7 positives, paired with unique NEW requests; no parameter tuning',
         baseline='same current binary, caches off, round_robin',
         gateway='same current binary, original frozen V7 routing/L3 options, read-only bank',
         note='Two closed-loop arms consume different-length balanced prefixes; not identical dispatched request sets'))
    processes = []
    closed = []
    execution = dict(state='RUNNING', started_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    awake = ctypes.WinDLL('kernel32', use_last_error=True).SetThreadExecutionState
    awake.argtypes = [ctypes.c_uint32]
    awake.restype = ctypes.c_uint32
    execution['sleep_inhibition_acquired'] = bool(awake(0x80000001))
    try:
        assert execution['sleep_inhibition_acquired']
        commands = [dict(role=item['role'], command=list(item['command']))
                    for item in read(OUT / 'dependencies/processes.json') if item['role'] != 'mock']
        for item in commands:
            if item['role'] in ('embedding', 'reranker'):
                cmd = item['command']
                cmd[cmd.index('-t') + 1] = '4'
                assert '-tb' not in cmd and cmd[cmd.index('-ngl') + 1] == '0'
                cmd.extend(['-tb', '4'])
        save('dependency-commands.json', commands)
        health = {'qdrant': (28333, '/healthz'), 'embedding': (28181, '/health'), 'reranker': (28182, '/health')}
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
                    raise TimeoutError(role + ' not ready')
            print(role + ': ready', flush=True)
        before = bank()
        save('bank-before.json', before)
        assert before == read(OUT / 'final-v7-bank-before.json'), 'bank differs from sealed bank'
        print('bank: 33000 vectors fingerprint matches sealed V7', flush=True)
        a.run_arm(root, manifest, 'baseline')
        a.run_arm(root, manifest, 'gateway')
        summary = a.analyze(root)
        after = bank()
        save('bank-after.json', after)
        assert before == after, 'bank changed'
        execution.update(state='PASS', all_checks_pass=summary['all_checks_pass'], bank_unchanged=True)
    except BaseException as error:
        execution.update(state='FAIL', error=str(error), traceback=traceback.format_exc())
        raise
    finally:
        for role, proc, log in reversed(processes):
            path = RUN / (role + '-closed.json')
            a.close_owned(proc, log, path)
            closed.append(dict(role=role, **read(path)))
        execution['owned_dependencies_closed'] = closed
        execution['cleanup_no_forced_dependencies'] = all(not item['forced'] for item in closed)
        after_source = inventory()
        save('source-after.json', after_source)
        execution['source_unchanged'] = source_before == after_source
        after_preserved = {str(p): digest(p) for p in preserved}
        save('preserved-after.json', after_preserved)
        execution['prior_files_unchanged'] = preserved_before == after_preserved
        execution['sleep_inhibition_released'] = bool(awake(0x80000000))
        execution['finished_utc'] = dt.datetime.now(dt.timezone.utc).isoformat()
        if not all(execution.get(key) for key in ('cleanup_no_forced_dependencies', 'source_unchanged',
                                                  'prior_files_unchanged', 'sleep_inhibition_released')):
            execution['state'] = 'FAIL'
        save('execution.json', execution)
        print(json.dumps(execution, ensure_ascii=False), flush=True)
    assert execution['state'] == 'PASS'


if __name__ == '__main__':
    main()
