import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from browser_lifecycle import BrowserSessions
import server


class BrowserSessionsTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.closed = threading.Event()
        self.sessions = BrowserSessions(self.closed, timeout=120, grace=5, clock=lambda: self.now)

    def test_last_page_waits_for_grace_and_rejects_late_heartbeat(self):
        self.sessions.heartbeat('a')
        self.sessions.leave('a')
        self.assertFalse(self.sessions.heartbeat('a'))
        self.now = 4.9
        self.assertFalse(self.sessions.close_if_idle())
        self.now = 5
        self.assertTrue(self.sessions.close_if_idle())
        self.assertTrue(self.closed.is_set())
        self.assertFalse(self.sessions.heartbeat('new'))

    def test_reload_and_other_tab_keep_services_alive(self):
        self.sessions.heartbeat('a')
        self.sessions.heartbeat('b')
        self.sessions.leave('a')
        self.now = 6
        self.assertFalse(self.sessions.close_if_idle())
        self.sessions.leave('b')
        self.now = 7
        self.sessions.heartbeat('reload')
        self.now = 13
        self.assertFalse(self.sessions.close_if_idle())
        self.sessions.leave('reload')
        self.now = 18
        self.assertTrue(self.sessions.close_if_idle())

    def test_crash_expires_but_headless_does_not(self):
        self.now = 1000
        self.assertFalse(self.sessions.close_if_idle())
        self.sessions.heartbeat('a')
        self.now = 1119
        self.assertFalse(self.sessions.close_if_idle())
        self.now = 1120
        self.assertFalse(self.sessions.close_if_idle())
        self.now = 1125
        self.assertTrue(self.sessions.close_if_idle())

    def test_close_before_first_heartbeat(self):
        self.sessions.leave('a')
        self.assertFalse(self.sessions.heartbeat('a'))
        self.now = 5
        self.assertTrue(self.sessions.close_if_idle())

    def test_invalid_ids(self):
        for value in [None, [], '', 'a b', '汉字', 'x' * 129]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.sessions.heartbeat(value)


class BrowserCleanupTests(unittest.TestCase):
    def test_http_last_close_stops_only_owned_processes(self):
        port_args = SimpleNamespace(port=36880, nodes=16)
        with server.bind_server(port_args):
            port = port_args.port
        prepared, holder, errors = threading.Event(), [], []

        def prepare(demo):
            holder.append(demo)
            demo.spawn([sys.executable, '-c', 'import time; time.sleep(60)'], 'test-child')
            prepared.set()

        def run():
            try:
                server.main()
            except BaseException as error:
                errors.append(error)
                prepared.set()

        def post(path, value):
            return server.request(f'http://127.0.0.1:{port}{path}', value)

        unrelated = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], creationflags=server.FLAGS)
        try:
            with tempfile.TemporaryDirectory() as folder, patch.object(server, 'REPO', Path(folder)), \
                    patch.object(server.Demo, 'prepare', prepare), patch.object(sys, 'argv', [
                        'server.py', '--port', str(port), '--no-browser', '--no-auto-run',
                        '--browser-close-grace', '.1', '--browser-timeout', '2', '--vector-search-concurrency', '8']):
                thread = threading.Thread(target=run, daemon=True)
                thread.start()
                try:
                    self.assertTrue(prepared.wait(5))
                    self.assertEqual(errors, [])
                    demo = holder[0]
                    self.assertEqual(demo.args.vector_search_concurrency, 8)
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/browser.js') as response:
                        self.assertIn(b'pagehide', response.read())
                    with self.assertRaises(urllib.error.HTTPError) as invalid:
                        post('/api/browser/heartbeat', {'client_id': []})
                    self.assertEqual(invalid.exception.code, 400)
                    invalid.exception.close()
                    self.assertTrue(post('/api/browser/heartbeat', {'client_id': 'one'})['accepted'])
                    post('/api/browser/heartbeat', {'client_id': 'two'})
                    post('/api/browser/close', {'client_id': 'one'})
                    self.assertFalse(demo.closed.wait(.7))
                    post('/api/browser/heartbeat', {'client_id': 'two'})
                    post('/api/browser/close', {'client_id': 'two'})
                    thread.join(10)
                    self.assertFalse(thread.is_alive())
                    self.assertEqual(errors, [])
                    self.assertIsNotNone(demo.procs[0].poll())
                    self.assertIsNone(unrelated.poll())
                    cleanup = json.loads((demo.root / 'cleanup.json').read_text(encoding='utf-8'))
                    self.assertEqual(cleanup['owned_processes'][0]['pid'], demo.procs[0].pid)
                    self.assertIsNotNone(cleanup['owned_processes'][0]['exit_code'])
                finally:
                    if holder:
                        holder[0].closed.set()
                    thread.join(10)
        finally:
            unrelated.terminate()
            unrelated.wait(timeout=5)

    def test_closing_during_preparation_stops_tracked_command(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(server, 'REPO', Path(folder)):
            demo = server.Demo(SimpleNamespace(rps=200, seconds=30))
            started = threading.Event()
            original_spawn = demo.spawn
            errors = []

            def spawn(*args, **kwargs):
                child = original_spawn(*args, **kwargs)
                started.set()
                return child

            def run():
                try:
                    demo.run_checked([sys.executable, '-c', 'import time; time.sleep(60)'], 'preparation')
                except RuntimeError:
                    pass
                except BaseException as error:
                    errors.append(error)

            with patch.object(demo, 'spawn', spawn):
                thread = threading.Thread(target=run, daemon=True)
                thread.start()
                try:
                    self.assertTrue(started.wait(5))
                finally:
                    demo.cleanup()
                    thread.join(5)
                self.assertFalse(thread.is_alive())
                self.assertEqual(errors, [])
                self.assertIsNotNone(demo.procs[0].poll())

    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable')
    def test_browser_events(self):
        subprocess.run([shutil.which('node'), str(Path(__file__).with_name('test_browser.js'))], check=True)


if __name__ == '__main__':
    unittest.main()
