"""Single-host, separate-collection launcher. Never authorizes shared collections.

SQLite serializes cooperating launchers; it is NOT a Qdrant fencing service.
Unclean runs permanently quarantine their collection. Failover uses a fresh
collection, so even delayed operations from the former process are isolated.
"""
import argparse
from contextlib import contextmanager
import copy
import hashlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time
import uuid
from urllib.parse import urlsplit


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def address(value):
    p = urlsplit(value)
    if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password or p.query or p.fragment or p.path not in ('', '/'):
        raise ValueError('Qdrant address must be a canonical origin without credentials')
    # One literal endpoint per deployment; DNS aliases are an operator boundary.
    return f'{p.scheme}://{p.hostname.lower()}:{p.port or (443 if p.scheme == "https" else 80)}'


def validate(manifest):
    if manifest.get('mode') != 'partitioned-single-host':
        raise ValueError('shared collections are unsupported')
    nodes = manifest['instances']
    if len(nodes) != 2:
        raise ValueError('exactly two independent instances required')
    identities, owners, listens, origins = set(), set(), set(), set()
    for node in nodes:
        cfg = node['config']
        l3 = cfg['cache']['l3']
        e = l3['eviction']
        collection = l3['vector_store']['collection']
        origin = address(l3['vector_store']['address'])
        if not collection or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in collection):
            raise ValueError('invalid collection name')
        if l3.get('mode') != 'enforce' or not e.get('enabled') or e.get('exclusive_collection') is not True or not e.get('owner'):
            raise ValueError('enabled lifecycle requires explicit exclusive collection and owner in enforce mode')
        if collection in identities or e['owner'] in owners or cfg['server']['listen'] in listens:
            raise ValueError('instances must use different collections, owners, and listen addresses')
        identities.add(collection)
        owners.add(e['owner'])
        listens.add(cfg['server']['listen'])
        origins.add(origin)
    if len(origins) != 1:
        raise ValueError('use one identical canonical Qdrant endpoint, preventing endpoint aliases bypassing uniqueness')
    return [(next(iter(origins)), n['config']['cache']['l3']['vector_store']['collection']) for n in nodes]


class Registry:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS claims (origin TEXT, collection TEXT, token TEXT NOT NULL, state TEXT NOT NULL, detail TEXT NOT NULL, PRIMARY KEY(origin, collection))')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute('PRAGMA synchronous=FULL')
        try:
            with db:
                yield db
        finally:
            db.close()

    def reserve(self, identities):
        if not identities or len(set(identities)) != len(identities):
            raise ValueError('duplicate or empty claims')
        token = str(uuid.uuid4())
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for origin, collection in identities:
                old = db.execute('SELECT state FROM claims WHERE origin=? AND collection=?', (origin, collection)).fetchone()
                if old and old[0] != 'CLEAN':
                    raise RuntimeError(f'collection is reserved or quarantined: {collection}; use a fresh collection after an unclean run')
            for origin, collection in identities:
                db.execute('INSERT OR REPLACE INTO claims VALUES (?,?,?,?,?)', (origin, collection, token, 'RESERVED', '{}'))
        return token

    def finish(self, identities, token, clean, detail):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for origin, collection in identities:
                row = db.execute('SELECT token,state FROM claims WHERE origin=? AND collection=?', (origin, collection)).fetchone()
                if row != (token, 'RESERVED'):
                    raise RuntimeError('stale maintainer token or already finalized claim')
            for origin, collection in identities:
                db.execute('UPDATE claims SET state=?,detail=? WHERE origin=? AND collection=? AND token=?',
                           ('CLEAN' if clean else 'QUARANTINED', json.dumps(detail), origin, collection, token))


def hidden_console():
    if os.name != 'nt':
        return {'start_new_session': True}
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    return {'creationflags': subprocess.CREATE_NEW_CONSOLE, 'startupinfo': startup}


def interrupt(proc):
    if proc.poll() is not None:
        return
    if os.name != 'nt':
        os.killpg(proc.pid, signal.SIGINT)
        return
    code = '''import ctypes,sys,time
k=ctypes.WinDLL('kernel32',use_last_error=True)
Handler=ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_uint)
h=Handler(lambda event: True)
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])):sys.exit(2)
k.SetConsoleCtrlHandler(h,True)
ok=k.GenerateConsoleCtrlEvent(1,0)
time.sleep(.15)
k.FreeConsole()
sys.exit(0 if ok else 3)
'''
    result = subprocess.run([sys.executable, '-c', code, str(proc.pid)], creationflags=subprocess.CREATE_NO_WINDOW,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    if result.returncode:
        raise RuntimeError('cannot signal owned process')


def drained(path):
    events = []
    if not Path(path).is_file():
        return False
    for line in Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get('msg') == 'semantic_shutdown_drained':
            events.append(event)
    return (len(events) == 1 and events[0].get('worker_joined') is True
            and events[0].get('pending_semantic_tasks') == 0 and events[0].get('active_work_after_join') == 0
            and events[0].get('forced_cancel') is False and 0 <= events[0].get('elapsed_ms', -1) <= 8000)


def run(manifest_path, registry_path, output, stop_file, instance_index=None):
    import httpx
    if not Path(registry_path).is_absolute():
        raise ValueError('registry must be one shared absolute path on this host')
    manifest = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
    identities = validate(manifest)
    nodes = manifest['instances']
    if instance_index is not None:
        identities = [identities[instance_index]]
        nodes = [nodes[instance_index]]
    binary = Path(manifest['binary']).resolve(strict=True)
    if sha(binary) != manifest['binary_sha256']:
        raise ValueError('binary SHA mismatch')
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    stop_file = Path(stop_file).resolve()
    if stop_file.exists():
        raise ValueError('stop file already exists')
    reg = Registry(registry_path)
    token = reg.reserve(identities)
    children = []
    finalized = set()
    receipt = {'token': token, 'identities': identities, 'binary_sha256': sha(binary), 'started': [], 'ready': False, 'clean': False}
    requested = False
    def on_signal(*_):
        nonlocal requested
        requested = True
    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    if hasattr(signal, 'SIGBREAK'):
        signal.signal(signal.SIGBREAK, on_signal)
    try:
        for index, node in enumerate(nodes):
            folder = output / str(index)
            folder.mkdir()
            config = folder / 'config.json'
            config.write_text(json.dumps(node['config'], ensure_ascii=False, indent=2), encoding='utf-8')
            log_path = folder / 'gateway.log'
            log = log_path.open('xb')
            command = [str(binary), '-config', str(config), '-routing', 'round_robin', '-semantic-shutdown-drain', '8s']
            try:
                proc = subprocess.Popen(command, cwd=folder, env=dict(os.environ, GOMAXPROCS='4'),
                                        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **hidden_console())
            except BaseException:
                log.close()
                raise
            children.append((proc, log, log_path))
            receipt['started'].append({'pid': proc.pid, 'command': command, 'config_sha256': sha(config)})
        deadline = time.monotonic() + 90
        with httpx.Client(trust_env=False, timeout=1) as client:
            while time.monotonic() < deadline:
                if any(p.poll() is not None for p, _, _ in children):
                    raise RuntimeError('gateway exited during readiness')
                try:
                    ready = all(client.get('http://' + n['config']['server']['listen'] + '/readyz').status_code == 200 for n in nodes)
                except httpx.HTTPError:
                    ready = False
                if ready:
                    receipt['ready'] = True
                    (output / 'READY.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
                    break
                time.sleep(.1)
            if not receipt['ready']:
                raise TimeoutError('gateway readiness')
            while not requested and not stop_file.exists():
                for index, (proc, _, _) in enumerate(children):
                    if proc.poll() is not None and index not in finalized:
                        reg.finish([identities[index]], token, False, {'pid': proc.pid, 'exit_code': proc.returncode})
                        finalized.add(index)
                        receipt.setdefault('failed_instances', []).append(index)
                        (output / 'FAILED-INSTANCES.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
                if len(finalized) == len(children):
                    raise RuntimeError('all gateways exited; collections quarantined')
                time.sleep(.1)
        receipt['stop_requested'] = True
    except BaseException as error:
        receipt['error'] = repr(error)
        raise
    finally:
        for proc, _, _ in children:
            try:
                interrupt(proc)
            except BaseException as error:
                receipt.setdefault('signal_errors', []).append(repr(error))
        deadline = time.monotonic() + 12
        for proc, log, _ in children:
            try:
                proc.wait(timeout=max(.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                receipt['forced'] = True
            log.close()
        receipt['exits'] = [p.returncode for p, _, _ in children]
        receipt['clean'] = bool(receipt.get('stop_requested') and not receipt.get('error') and not receipt.get('forced')
                                and not receipt.get('signal_errors') and len(children) == len(nodes)
                                and all(p.returncode == 0 and drained(path) for p, _, path in children))
        for index, (proc, _, path) in enumerate(children):
            if index not in finalized:
                clean = bool(receipt.get('stop_requested') and not receipt.get('error') and not receipt.get('forced')
                             and not receipt.get('signal_errors') and proc.returncode == 0 and drained(path))
                reg.finish([identities[index]], token, clean, receipt)
        # A failure before a child starts must not leave a reusable claim.
        for index in range(len(children), len(identities)):
            reg.finish([identities[index]], token, False, receipt)
        (output / 'CLOSED.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    return receipt['clean']


def prepare(base_config, binary, output, qdrant, collection_prefix, ports):
    base = json.loads(Path(base_config).read_text(encoding='utf-8'))
    output = Path(output)
    nodes = []
    for tag, port in zip(('a', 'b'), ports):
        config = copy.deepcopy(base)
        config['server']['listen'] = f'127.0.0.1:{port}'
        l3 = config['cache']['l3']
        l3['vector_store']['address'] = address(qdrant)
        l3['vector_store']['collection'] = collection_prefix + '_' + tag
        l3['eviction'].update(owner=collection_prefix + '_' + tag, exclusive_collection=True)
        nodes.append({'config': config})
    manifest = {'mode': 'partitioned-single-host', 'binary': str(Path(binary).resolve(strict=True)), 'binary_sha256': sha(binary), 'instances': nodes}
    validate(manifest)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    a = sub.add_parser('prepare')
    for name in ('base-config', 'binary', 'output', 'qdrant', 'collection-prefix'):
        a.add_argument('--' + name, required=True)
    a.add_argument('--ports', type=int, nargs=2, default=[28490, 28491])
    a = sub.add_parser('run')
    for name in ('manifest', 'registry', 'output', 'stop-file'):
        a.add_argument('--' + name, required=True)
    a.add_argument('--instance-index', type=int, choices=(0, 1))
    a = sub.add_parser('validate')
    a.add_argument('manifest')
    args = vars(p.parse_args())
    command = args.pop('command')
    if command == 'prepare':
        prepare(**args)
    elif command == 'validate':
        validate(json.loads(Path(args['manifest']).read_text(encoding='utf-8')))
        print('partition configuration accepted; shared collections unsupported')
    else:
        args['manifest_path'] = args.pop('manifest')
        args['registry_path'] = args.pop('registry')
        sys.exit(0 if run(**args) else 1)
