"""Commands for the self-contained Windows gateway delivery package."""
import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.request
import uuid

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1]
SCHEMA = 'routecache-portable-active-v1'
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def write_json(path, data):
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


@contextmanager
def process_lock(package):
    state = package / 'state'
    state.mkdir(parents=True, exist_ok=True)
    with (state / 'manager.lock').open('a+b') as handle:
        if handle.tell() == 0:
            handle.write(b'\0')
            handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError('Another project manager is already running; use status or stop.') from error
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def active_run(package):
    state = (package / 'state').resolve()
    path = state / 'active.json'
    if not path.is_file():
        return None, None
    active = json.loads(path.read_text(encoding='utf-8'))
    name = active.get('run', '')
    if active.get('schema') != SCHEMA or not re.fullmatch(r'run-[a-f0-9]{12}', name):
        raise ValueError('Invalid project run record')
    run = (state / name).resolve()
    if run.parent != state:
        raise ValueError('Run must stay inside this package state directory')
    return active, run


def request_stop(package):
    active, run = active_run(package)
    if active is None or active.get('phase') in ('stopped', 'failed'):
        print('项目当前未运行。')
        return None
    if not run.is_dir():
        raise RuntimeError('Run directory is not available; no process was signalled.')
    (run / 'stop.requested').touch(exist_ok=True)
    print('已向本项目发送停止请求；不会停止其他服务。')
    return run


def config():
    return json.loads((SOURCE / 'config/config.final.acceptance.yaml').read_text(encoding='utf-8'))


def request(path, data=None, authenticated=False):
    settings = config()
    base = 'http://' + settings['server']['listen']
    headers = {'Content-Type': 'application/json'}
    if authenticated:
        headers['Authorization'] = 'Bearer ' + settings['auth']['api_keys'][0]
    raw = None if data is None else json.dumps(data, ensure_ascii=False).encode('utf-8')
    with HTTP.open(urllib.request.Request(base + path, raw, headers), timeout=30) as response:
        return response.status, dict(response.headers), response.read()


def verify(package):
    manifest = json.loads((package / 'manifest.json').read_text(encoding='utf-8'))
    failures = []
    for row in manifest['files']:
        path = (package / row['path']).resolve()
        if not path.is_relative_to(package) or not path.is_file():
            failures.append(row['path'])
            continue
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if digest != row['sha256'] or path.stat().st_size != row['bytes']:
            failures.append(row['path'])
    print(f"校验 {len(manifest['files'])} 个文件；失败 {len(failures)} 个。")
    for failure in failures:
        print(failure)
    return 1 if failures else 0


def start(package):
    with process_lock(package):
        state = package / 'state'
        run = state / ('run-' + uuid.uuid4().hex[:12])
        # The marker directory exists before model loading, so stop also works
        # during startup. Stack itself requires a new output subdirectory.
        run.mkdir()
        output = run / 'services'
        active = {'schema': SCHEMA, 'run': run.name, 'phase': 'starting', 'manager_pid': os.getpid()}
        write_json(state / 'active.json', active)
        spec = importlib.util.spec_from_file_location('portable_local_stack', HERE / 'local_stack.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        stack = module.Stack(package / 'runtime/assets', package / 'runtime/bin', output,
                             stop_requested=(run / 'stop.requested').exists)
        failed = False
        try:
            print('正在校验运行依赖并加载模型，请等待启动完成。', flush=True)
            stack.start()
            active['phase'] = 'ready'
            active['service_pids'] = {role: process.pid for role, process in stack.processes}
            write_json(state / 'active.json', active)
            print('启动完成：http://' + config()['server']['listen'], flush=True)
            print('可运行 request-demo.cmd。停止请运行 stop.cmd，或在本窗口按 Ctrl+C。', flush=True)
            while not (run / 'stop.requested').exists():
                if any(process.poll() is not None for _, process in stack.processes):
                    raise RuntimeError('A project service exited; inspect state run logs.')
                time.sleep(.5)
        except (KeyboardInterrupt, InterruptedError):
            pass
        except BaseException as error:
            active['error'] = str(error)
            failed = True
        finally:
            active['phase'] = 'stopping'
            write_json(state / 'active.json', active)
            try:
                stack.close()
            except BaseException as error:
                active['shutdown_error'] = str(error)
                failed = True
            active['phase'] = 'failed' if failed else 'stopped'
            write_json(state / 'active.json', active)
            print('启动或运行失败，请查看 state 中的 active.json 和服务日志。' if failed else '项目已停止。', flush=True)
        return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('start', 'stop', 'status', 'demo', 'verify'))
    parser.add_argument('--package', type=Path, default=SOURCE.parent)
    args = parser.parse_args()
    package = args.package.resolve()
    try:
        if args.command == 'start':
            return start(package)
        if args.command == 'verify':
            return verify(package)
        if args.command == 'stop':
            run = request_stop(package)
            if run is None:
                return 0
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline:
                active, current = active_run(package)
                if current != run:
                    raise RuntimeError('Run identity changed; stop did not target the new run.')
                if active['phase'] in ('stopped', 'failed'):
                    print('停止完成。' if active['phase'] == 'stopped' else '服务已退出；请查看失败记录。')
                    return 0 if active['phase'] == 'stopped' else 1
                time.sleep(.5)
            raise TimeoutError('Stop is not confirmed; inspect status and run logs.')
        if args.command == 'status':
            active, run = active_run(package)
            print('项目状态：' + (active['phase'] if active else 'stopped'))
            if active and active['phase'] == 'ready':
                status, _, _ = request('/readyz')
                print('网关就绪：' + str(status))
            if run:
                print('本轮日志：' + str(run / 'services'))
            return 0
        prompt = '请计算整数21与34的和，这是本地网关示例请求。'
        for number in range(1, 4):
            status, headers, raw = request('/v1/chat/completions', {
                'model': config()['models'][0]['name'],
                'messages': [{'role': 'user', 'content': prompt}],
                'temperature': 0, 'max_tokens': 16}, authenticated=True)
            lower = {key.lower(): value for key, value in headers.items()}
            result = json.loads(raw)
            print(json.dumps({'request': number, 'http': status, 'cache': lower.get('x-cache-status'),
                              'layer': lower.get('x-cache-layer'),
                              'content': result['choices'][0]['message']['content']}, ensure_ascii=False))
        print('生成后端为 Mock；真实 CPU Embedding/Reranker 和 Qdrant 提供 L3。')
        return 0
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        print('操作失败：' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
