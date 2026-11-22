"""Portable private Windows E2E support; never edits or operates owner services."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import zipfile
from prepare import ROOT, read, save, sha

PORTS = [48090, 9001, 9002, 9003]
THREAD = '01a1d356-9a61-7e83-856d-6fbbf3f7fe90'
# The existing route line's console_control_v5 protocol, copied as an isolated helper.
INTERRUPT = """import ctypes,sys,time
k=ctypes.WinDLL('kernel32',use_last_error=True)
Handler=ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_uint)
h=Handler(lambda event: True)
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])): sys.exit(2)
k.SetConsoleCtrlHandler(h,True)
ok=k.GenerateConsoleCtrlEvent(1,0)
time.sleep(.15)
k.FreeConsole()
sys.exit(0 if ok else 3)
"""


def verify():
    binding = read(ROOT / 'BINDING.json')
    assert sha(ROOT / 'FILES-SHA256.json') == binding['source_manifest_sha256']
    assert sha(ROOT / 'GO-SHA256.json') == binding['go_manifest_sha256']
    files = read(ROOT / 'FILES-SHA256.json')
    for name, h in files.items():
        assert sha(ROOT / 'source' / name) == h, name
    go = read(ROOT / 'GO-SHA256.json')
    actual_go = {p.relative_to(ROOT / 'source').as_posix(): sha(p)
                 for p in (ROOT / 'source').rglob('*')
                 if p.is_file() and (p.suffix == '.go' or p.name in ('go.mod', 'go.sum'))}
    assert actual_go == go, 'Go/build receipt mismatch'
    race = read(ROOT / 'evidence/integration-race.json')
    assert race['exit_code'] == 0 and race['samefile_verified'] and race['alias_removed']
    assert {n.replace('\\', '/'): h for n, h in race['source_sha256'].items()} == {
        n: h for n, h in go.items() if n.endswith('.go')}, 'Inherited race/source mismatch'
    for name, h in binding['binaries'].items():
        assert sha(ROOT / 'bin' / name) == h, name
    for name, record in binding['origins'].items():
        assert sha(ROOT / 'evidence' / name) == record['sha256'], name
    frozen = read(ROOT / 'evidence/sdk/FROZEN.json')
    assert sha(ROOT / 'inputs/sdk-packages.zip') == frozen['zip_sha256']
    sdk = read(ROOT / 'evidence/sdk/FILES-SHA256.json')
    for name, h in sdk.items():
        assert sha(ROOT / 'runtime/sdk' / name) == h, name
    result = {'source_files': len(files), 'go_files': len(go), 'sdk_files': len(sdk),
              'source_manifest_sha256': binding['source_manifest_sha256'], 'binaries': binding['binaries']}
    if (ROOT / 'SOURCE-FROZEN.json').exists():
        frozen_source = read(ROOT / 'SOURCE-FROZEN.json')
        assert frozen_source['source_manifest_sha256'] == binding['source_manifest_sha256']
        assert frozen_source['binaries'] == binding['binaries']
        assert sha(ROOT / 'inputs/tested-source.zip') == frozen_source['source_zip_sha256']
        result['source_zip_sha256'] = frozen_source['source_zip_sha256']
    return result


def free_ports():
    for port in PORTS:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', port))


def scan_activity():
    """Read actual compiler/service handles; retain no command-line secrets."""
    command = """$names=@('go.exe','compile.exe','link.exe','gateway.exe','mock-backend.exe','qdrant.exe','llama-server.exe','aiperf.exe','python.exe','pythonw.exe')
@(Get-CimInstance Win32_Process | Where-Object {$_.Name -in $names} | Select-Object ProcessId,Name,CreationDate,CommandLine) | ConvertTo-Json -Compress"""
    process = subprocess.run(['pwsh', '-NoProfile', '-Command', command],
                             capture_output=True, text=True, check=True,
                             creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
    rows = json.loads(process.stdout or '[]')
    if isinstance(rows, dict):
        rows = [rows]
    active = []
    for row in rows:
        if row['ProcessId'] == os.getpid():
            continue
        name, cmd = row['Name'].lower(), row.get('CommandLine') or ''
        busy = name not in ('go.exe', 'python.exe', 'pythonw.exe')
        if name == 'go.exe':
            busy = bool(re.search(r'\b(build|test|vet|run)\b', cmd))
        if name.startswith('python'):
            busy = bool(re.search(r'[/\\](run_partitioned_lifecycle|native_reproduce|run_repository_e2e|e2e_check|run_validation|bench|benchmark|run_policy_search)\.py\b', cmd, re.I)) or '-m aiperf' in cmd
        if busy:
            active.append({k: row[k] for k in ('ProcessId', 'Name', 'CreationDate')})
    return active


def hidden_console():
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return {'creationflags': subprocess.CREATE_NEW_CONSOLE, 'startupinfo': info}


def close_owned(role, proc, log, out):
    result = {'pid': proc.pid, 'forced': False, 'role': role}
    try:
        if proc.poll() is None:
            helper = subprocess.run([sys.executable, '-B', '-c', INTERRUPT, str(proc.pid)],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
            result['interrupt_helper_exit'] = helper.returncode
            try:
                proc.wait(timeout=18)
            except subprocess.TimeoutExpired:
                result['forced'] = True
                proc.kill()
                proc.wait(timeout=5)
        result['exit_code'] = proc.returncode
    finally:
        log.close()
        save(out / (role + '-closed.json'), result)
    return result


def start_owned(role, command, health, env, out, owned):
    log = (out / (role + '.log')).open('xb')
    try:
        proc = subprocess.Popen(command, cwd=out, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, **hidden_console())
    except BaseException:
        log.close()
        raise
    owned.append((role, proc, log))
    save(out / (role + '-started.json'), {'pid': proc.pid, 'command': command,
                                         'executable_sha256': sha(Path(command[0]))})
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        assert proc.poll() is None, role + ' startup exit'
        try:
            with client.open(health, timeout=2) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError):
            time.sleep(.2)
    raise TimeoutError(role + ' readiness timeout')


def run(args):
    assert os.name == 'nt', 'This frozen SDK/binary bundle is Windows amd64'
    assert read(ROOT / 'BINDING.json')['stage'] == 'INTEGRATION_V7_SEALED_ADAPTIVE_P1'
    identity = verify()
    assert 'source_zip_sha256' in identity, 'Freeze the exact private source before running'
    grant = read(args.grant)
    assert grant['thread_id'] == THREAD and grant['state'] == 'GRANTED'
    assert grant['source_manifest_sha256'] == identity['source_manifest_sha256']
    assert grant['binaries'] == identity['binaries']
    assert grant['request_sha256'] == sha(ROOT / 'WINDOW-REQUEST.md')
    if grant.get('coordinator_message'):
        handover = grant['coordinator_message']
        assert handover['thread_id'] == '01a1d26f-bfb4-7330-a17d-5cbcddcda329'
        handover_path = Path(handover['path'])
        assert handover_path.is_absolute() and sha(handover_path) == handover['sha256']
        assert THREAD in handover_path.read_text('utf-8-sig'), 'Grant belongs to another line'
    else:
        assert len(grant.get('owner_messages', [])) == 2, 'Explicit coordinator or both owning-line handover required'
    assert time.time() < grant['expires_unix'], 'Expired window is not permission'
    windows = list(dict.fromkeys([args.cache_window, args.routing_window, *args.peer_window,
                                  *(Path(p) for p in grant.get('peer_windows', []))]))
    assert all(p.is_absolute() and p.is_file() for p in windows)
    idle = {'RELEASED', 'REQUESTED', 'WAITING_FOR_GRANTED_HANDOFF'}
    assert all(read(path)['state'] in idle for path in windows), 'An owner retains its batch window'
    activity = scan_activity()
    assert not activity, 'Live compile/service/load handles: ' + json.dumps(activity)
    free_ports()
    out = (ROOT / args.out).resolve()
    assert out.is_relative_to(ROOT) and out != ROOT
    out.mkdir(exist_ok=False)
    save(out / 'grant.json', grant)
    save(out / 'owner-windows-at-start.json', {str(p): read(p) for p in windows})
    save(out / 'process-preflight.json', {'active_resource_processes': activity, 'checked_unix': time.time()})
    config = read(ROOT / 'evidence/config.fixture.json')
    config['server']['listen'] = '127.0.0.1:48090'
    assert config['auth']['trusted_proxies'] == ['127.0.0.1/32']
    assert config['auth']['allow_anonymous'] is False
    assert config['auth']['allow_admin_with_api_key'] is False
    assert config['cache']['l3']['enabled'] is False
    save(out / 'config.json', config)
    runtime = ROOT / 'runtime'
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(('QDRANT__', 'LLAMA_ARG_', 'MAAS_GATEWAY_', 'GATEWAY_'))}
    env.update(GOENV='off', GOTOOLCHAIN='local', GOWORK='off', GOMAXPROCS='4',
               CGO_ENABLED='0', GOPROXY='off', GOFLAGS='-mod=readonly -p=2',
               GOROOT=str(args.go.parent.parent),
               GOCACHE=str(runtime / 'gocache'), GOPATH=str(runtime / 'gopath'),
               GOMODCACHE=str(runtime / 'modcache'), GOTMPDIR=str(runtime / 'gotmp'),
               TEMP=str(runtime / 'temp'), TMP=str(runtime / 'temp'),
               MAAS_GATEWAY_PROJECT_ROOT=str(ROOT / 'source'), MAAS_GATEWAY_ARTIFACTS_ROOT=str(out / 'artifacts'),
               MAAS_GATEWAY_GO_BIN=str(args.go), GATEWAY_BASE='http://127.0.0.1:48090',
               GATEWAY_KEY='sk-dev-local-only', GATEWAY_ADMIN_KEY='sk-admin-local-only',
               GATEWAY_MODEL='qwen2.5-14b-instruct', PYTHONPATH=str(runtime / 'sdk'),
               PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8', PYTHONUTF8='1',
               MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0', MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0',
               PATH=str(args.go.parent) + os.pathsep + str(args.python.parent) + os.pathsep + os.environ['PATH'])
    # Reuse the frozen interpreter, never install into or mutate its environment.
    sdk_probe = subprocess.run([str(args.python), '-B', '-s', str(ROOT / 'sdk_probe.py')],
        env=env, capture_output=True, text=True, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    (out / 'sdk-runtime.log').write_text(sdk_probe.stdout, encoding='utf-8')
    own_window = ROOT / 'performance-window.json'
    consumption = ROOT / 'grants' / (sha(args.grant) + '.consumed.json')
    consumption.parent.mkdir(exist_ok=True)
    with consumption.open('x', encoding='utf-8') as stream:
        json.dump({'grant_sha256': sha(args.grant), 'out': str(out), 'pid': os.getpid(),
                   'consumed_unix': time.time()}, stream, indent=2)
    save(own_window, {'state': 'ACTIVE', 'pid': os.getpid(), 'thread_id': THREAD,
                      'started_unix': time.time(), 'out': str(out), 'phase': 'private integration functional gate'})
    owned = []
    result = {'status': 'RUNNING', **identity, 'config_sha256': sha(out / 'config.json'),
              'grant_consumption': str(consumption),
              'support_tool_sha256': {p.name: sha(p) for p in ROOT.glob('*.py')},
              'config_base_sha256': sha(ROOT / 'evidence/config.fixture.json'),
              'config_delta_from_qualified_fixture': {'server.listen': ['127.0.0.1:28099', '127.0.0.1:48090']},
              'source_version': 'INTEGRATION-v7 + sealed adaptive P1',
              'scope': 'Functional engineering only; L3 disabled; no benchmark/formal admission',
              'race': 'CGO_ENABLED=0 in run-all; exact Go-source-matched directed race receipt reused',
              'started_unix': time.time()}
    started = time.monotonic()
    try:
        for port, role in [(9001, 'mock-a'), (9002, 'mock-b'), (9003, 'mock-c')]:
            command = [str(ROOT / 'bin/mock-backend.exe'), '-addr', f'127.0.0.1:{port}',
                       '-node-id', role, '-model-name', 'mock', '-base-latency-ms', '120',
                       '-tpot-ms', '8', '-tokens-min', '16', '-tokens-max', '40',
                       '-max-inflight', '200', '-prefix-cache-capacity', '0']
            start_owned(role, command, f'http://127.0.0.1:{port}/health', env, out, owned)
        start_owned('gateway', [str(ROOT / 'bin/gateway.exe'), '-config', str(out / 'config.json'),
                               '-semantic-shutdown-drain', '8s'], 'http://127.0.0.1:48090/readyz', env, out, owned)
        command = ['pwsh', '-NoProfile', '-File', str(ROOT / 'source/tests/run-all.ps1')]
        result['command'] = command
        print('run-all starting', flush=True)
        with (out / 'run-all.log').open('xb') as log:
            proc = subprocess.Popen(command, cwd=ROOT / 'source', env=env, stdout=log,
                                    stderr=subprocess.STDOUT, **hidden_console())
            save(out / 'run-all-started.json', {'pid': proc.pid, 'command': command})
            try:
                result['exit_code'] = proc.wait(timeout=1200)
            except subprocess.TimeoutExpired:
                close_owned('run-all-timeout', proc, log, out)
                raise
        text = (out / 'run-all.log').read_text('utf-8', errors='replace')
        # The final suite rows occur after the last summary delimiter; exact names are retained.
        rows = re.findall(r'^\s*\[(PASS|FAIL)\]\s+([^\r\n]+)$', text, re.MULTILINE)[-10:]
        result['suite_summary'] = [{'suite': name, 'passed': state == 'PASS'} for state, name in rows]
        names = [name if not name.startswith('go test') else 'go test' for _, name in rows]
        result['all_expected_suites_passed'] = names == [
            'structure-gate.ps1', 'go vet', 'go test', 'smoke-p0.ps1', 'p1-routing.ps1',
            'p2-cache.ps1', 'p3-prefix.ps1', 'p2_singleflight.py', 'p4-reliability.ps1',
            'contract_openai_sdk.py'] and all(state == 'PASS' for state, _ in rows)
        result['status'] = 'PASS' if result['exit_code'] == 0 else 'FAIL'
    except BaseException:
        result.update(status='FAIL', error=traceback.format_exc())
    finally:
        closures = []
        for role, proc, log in reversed(owned):
            try:
                closures.append(close_owned(role, proc, log, out))
            except BaseException:
                closures.append({'role': role, 'error': traceback.format_exc(), 'forced': None})
        result.update(closures=closures, seconds=time.monotonic() - started,
                      finished_unix=time.time(), all_closed_no_force=len(closures) == 4 and
                      all(c.get('exit_code') == 0 and c.get('forced') is False for c in closures))
        try:
            free_ports()
            result['ports_verified_free'] = PORTS
        except OSError as error:
            result['port_error'] = repr(error)
        try:
            result['post_run_identity'] = verify()
        except BaseException:
            result['source_drift'] = traceback.format_exc()
        result['functional_gate_passed'] = (result['status'] == 'PASS' and result['all_closed_no_force']
            and result.get('all_expected_suites_passed') is True
            and result.get('ports_verified_free') == PORTS and 'source_drift' not in result)
        save(out / 'RESULT.json', result)
        save(own_window, {'state': 'RELEASED' if result['all_closed_no_force'] and result.get('ports_verified_free') else 'CLEANUP_FAILED',
                          'released_unix': time.time(), 'result': str(out / 'RESULT.json'),
                          'all_closed_no_force': result['all_closed_no_force']})
    print(json.dumps({'functional_gate_passed': result['functional_gate_passed'],
                      'exit_code': result.get('exit_code'), 'seconds': result['seconds']}), flush=True)
    return 0 if result['functional_gate_passed'] else 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['verify', 'run', 'freeze', 'resources'])
    parser.add_argument('--python', type=Path)
    parser.add_argument('--go', type=Path)
    parser.add_argument('--grant', type=Path)
    parser.add_argument('--cache-window', type=Path)
    parser.add_argument('--routing-window', type=Path)
    parser.add_argument('--peer-window', type=Path, action='append', default=[])
    parser.add_argument('--out', default='runs/integration-v7-adaptive-01')
    args = parser.parse_args()
    if args.action == 'resources':
        activity = scan_activity()
        save(ROOT / 'RESOURCE-PREFLIGHT.json', {'active_resource_processes': activity, 'checked_unix': time.time()})
        print(json.dumps({'active_resource_processes': activity}))
        return 0
    if args.action == 'run':
        assert all(x and x.is_absolute() and x.is_file() for x in
                   (args.python, args.go, args.grant, args.cache_window, args.routing_window, *args.peer_window))
        return run(args)
    identity = verify()
    if args.python:
        assert args.python.is_absolute() and args.python.is_file()
        sdk = subprocess.run([str(args.python), '-B', '-s', str(ROOT / 'sdk_probe.py')],
                             capture_output=True, text=True, check=True)
        save(ROOT / 'SDK-VERIFIED.json', json.loads(sdk.stdout))
        identity['sdk_imports_verified'] = len(json.loads(sdk.stdout)['packages'])
    if args.action == 'freeze':
        target = ROOT / 'inputs/tested-source.zip'
        assert not target.exists(), 'Never overwrite a frozen source'
        with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as bundle:
            for name in sorted(read(ROOT / 'FILES-SHA256.json')):
                bundle.write(ROOT / 'source' / name, name)
        with zipfile.ZipFile(target) as bundle:
            assert bundle.testzip() is None
            for name, h in read(ROOT / 'FILES-SHA256.json').items():
                assert hashlib.sha256(bundle.read(name)).hexdigest() == h, name
        identity['source_zip_sha256'] = sha(target)
        save(ROOT / 'SOURCE-FROZEN.json', identity)
    print(json.dumps(identity))
    return 0


if __name__ == '__main__':
    sys.exit(main())
