import copy
import json
import multiprocessing as mp
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from partition_deploy import Registry, drained, run, sha, validate


def contender(path, start, queue):
    reg = Registry(path)
    start.wait(10)
    try:
        queue.put(('won', reg.reserve([('http://127.0.0.1:6333', 'same')])) )
    except RuntimeError:
        queue.put(('rejected', None))


def manifest():
    nodes = []
    for tag in ('a', 'b'):
        nodes.append({'config': {'server': {'listen': tag}, 'cache': {'l3': {
            'mode': 'enforce', 'vector_store': {'address': 'http://127.0.0.1:6333', 'collection': tag},
            'eviction': {'enabled': True, 'owner': tag, 'exclusive_collection': True}}}}})
    return {'mode': 'partitioned-single-host', 'instances': nodes}


class PartitionTests(unittest.TestCase):
    def process_fixture(self, crash):
        # Actual Python child lifetime/console/control/HTTP tests; this fixture
        # does not substitute for native gateway/cache evidence.
        import httpx
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m = manifest()
            for node in m['instances']:
                with socket.socket() as sock:
                    sock.bind(('127.0.0.1', 0))
                    port = sock.getsockname()[1]
                node['config']['server']['listen'] = f'127.0.0.1:{port}'
            m.update(binary=sys.executable, binary_sha256=sha(sys.executable))
            path = root / 'manifest.json'
            path.write_text(json.dumps(m), encoding='utf-8')
            out, stop_file, regpath = root / 'run', root / 'stop', root / 'registry.db'
            spawned, errors, peer_ok = [], [], []
            real_popen = subprocess.Popen
            fixture = Path(__file__).with_name('launcher_fixture.py')

            def spawn(command, **kwargs):
                if len(command) > 1 and command[1] == '-config':
                    proc = real_popen([sys.executable, '-B', str(fixture), *command[1:]], **kwargs)
                    spawned.append(proc)
                    return proc
                return real_popen(command, **kwargs)

            def wait_file(file):
                deadline = time.monotonic() + 10
                while not file.exists():
                    if time.monotonic() > deadline:
                        raise TimeoutError(str(file))
                    time.sleep(.02)

            def steer():
                try:
                    wait_file(out / 'READY.json')
                    if crash:
                        spawned[0].kill()
                        wait_file(out / 'FAILED-INSTANCES.json')
                        with httpx.Client(trust_env=False, timeout=1) as client:
                            peer_ok.append(client.get('http://' + m['instances'][1]['config']['server']['listen'] + '/readyz').status_code == 200)
                        with self.assertRaises(RuntimeError):
                            Registry(regpath).reserve([validate(m)[0]])
                except BaseException as error:
                    errors.append(error)
                finally:
                    stop_file.touch()

            thread = threading.Thread(target=steer)
            sigs = [signal.SIGINT, signal.SIGTERM] + ([signal.SIGBREAK] if hasattr(signal, 'SIGBREAK') else [])
            old = {sig: signal.getsignal(sig) for sig in sigs}
            try:
                with patch('partition_deploy.subprocess.Popen', side_effect=spawn):
                    thread.start()
                    clean = run(path, regpath, out, stop_file)
            finally:
                for sig, handler in old.items():
                    signal.signal(sig, handler)
                thread.join(15)
                for proc in spawned:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(clean, not crash)
            closed = json.loads((out / 'CLOSED.json').read_text())
            self.assertEqual(closed['exits'][1], 0)
            self.assertTrue(drained(out / '1/gateway.log'))
            self.assertTrue(all(proc.poll() is not None for proc in spawned))
            if crash:
                self.assertEqual(peer_ok, [True])
                with self.assertRaises(RuntimeError):
                    Registry(regpath).reserve([validate(m)[0]])
            else:
                Registry(regpath).reserve(validate(m))

    def test_real_python_children_clean_shutdown_releases_claims(self):
        self.process_fixture(False)

    def test_real_python_child_crash_preserves_peer_and_quarantines(self):
        self.process_fixture(True)

    def test_shared_mode_and_aliases_rejected(self):
        m = manifest()
        self.assertEqual(len(validate(m)), 2)
        for change in ('collection', 'owner', 'exclusive', 'alias', 'mode'):
            bad = copy.deepcopy(m)
            l3 = bad['instances'][1]['config']['cache']['l3']
            if change == 'collection':
                l3['vector_store']['collection'] = 'a'
            elif change == 'owner':
                l3['eviction']['owner'] = 'a'
            elif change == 'exclusive':
                l3['eviction']['exclusive_collection'] = False
            elif change == 'alias':
                l3['vector_store']['address'] = 'http://localhost:6333'
            else:
                bad['mode'] = 'shared'
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(bad)

    def test_multiprocess_unique_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / 'claims.db')
            Registry(path)
            ctx = mp.get_context('spawn')
            start, queue = ctx.Event(), ctx.Queue()
            children = [ctx.Process(target=contender, args=(path, start, queue)) for _ in range(6)]
            for child in children:
                child.start()
            start.set()
            rows = [queue.get(timeout=20) for _ in children]
            for child in children:
                child.join(10)
                self.assertEqual(child.exitcode, 0)
            queue.close()
            self.assertEqual(sum(r[0] == 'won' for r in rows), 1)
            self.assertEqual(sum(r[0] == 'rejected' for r in rows), 5)

    def test_atomic_pair_reservation_and_stale_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = Registry(Path(tmp) / 'claims.db')
            a, b = ('q', 'a'), ('q', 'b')
            old = reg.reserve([b])
            with self.assertRaises(RuntimeError):
                reg.reserve([a, b])
            token = reg.reserve([a])  # previous failed pair must not leak A
            reg.finish([a], token, True, {'verified_drained': True})
            successor = reg.reserve([a])
            with self.assertRaises(RuntimeError):
                reg.finish([a], token, True, {})
            with self.assertRaises(RuntimeError):
                reg.reserve([a])
            reg.finish([a], successor, False, {'crash': True})
            reg.finish([b], old, True, {})
            with self.assertRaises(RuntimeError):
                reg.reserve([a])
            reg.reserve([('q', 'fresh_generation')])

    def test_unacknowledged_process_death_cannot_steal_same_collection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'claims.db'
            Registry(path).reserve([('q', 'a')])
            # Durable RESERVED survives a completely new connection/controller.
            with self.assertRaises(RuntimeError):
                Registry(path).reserve([('q', 'a')])
            Registry(path).reserve([('q', 'a_new_generation')])

    def test_strict_drain_proof(self):
        good = dict(msg='semantic_shutdown_drained', worker_joined=True, pending_semantic_tasks=0,
                    active_work_after_join=0, forced_cancel=False, elapsed_ms=1)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'gateway.log'
            p.write_text(json.dumps(good))
            self.assertTrue(drained(p))
            for field, value in [('pending_semantic_tasks', 1), ('active_work_after_join', 1),
                                 ('forced_cancel', True), ('worker_joined', False), ('elapsed_ms', 8001)]:
                p.write_text(json.dumps(dict(good, **{field: value})))
                self.assertFalse(drained(p))
            p.write_text(json.dumps(good) + '\n' + json.dumps(good))
            self.assertFalse(drained(p))


if __name__ == '__main__':
    unittest.main()
