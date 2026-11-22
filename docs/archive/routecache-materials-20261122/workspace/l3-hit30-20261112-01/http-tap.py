"""Loopback-only transparent diagnostic taps; never change JSON payloads."""
import copy
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time

import httpx


def redacted_vectors(value):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key in {'vector', 'vectors', 'embedding', 'embeddings', 'query'} and isinstance(item, list) and item and all(isinstance(x, (int, float)) for x in item):
                result[key] = dict(dimensions=len(item), json_sha256=hashlib.sha256(json.dumps(item, separators=(',', ':')).encode()).hexdigest())
            else:
                result[key] = redacted_vectors(item)
        return result
    if isinstance(value, list):
        return [redacted_vectors(item) for item in value]
    return value


class Tap(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, role, port, upstream, folder):
        self.role, self.upstream = role, upstream
        self.lock = threading.Lock()
        self.marker = None
        self.sequence = 0
        self.active = 0
        self.events = []
        self.log = (folder / (role + '-tap.jsonl')).open('x', encoding='utf-8')
        self.client = httpx.Client(trust_env=False, timeout=5, limits=httpx.Limits(max_connections=16, max_keepalive_connections=16))
        super().__init__(('127.0.0.1', port), Handler)
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)

    def start(self):
        self.thread.start()

    def mark(self, marker):
        with self.lock:
            self.marker = copy.deepcopy(marker)

    def begin(self, method, path):
        with self.lock:
            self.sequence += 1
            self.active += 1
            return dict(sequence=self.sequence, role=self.role, query=copy.deepcopy(self.marker),
                        method=method, path=path, started_monotonic_ns=time.monotonic_ns())

    def finish(self, event):
        event['finished_monotonic_ns'] = time.monotonic_ns()
        with self.lock:
            self.events.append(event)
            self.log.write(json.dumps(event, ensure_ascii=False, separators=(',', ':')) + '\n')
            self.log.flush()
            self.active -= 1

    def close(self):
        self.shutdown()
        self.server_close()
        self.thread.join(timeout=3)
        deadline = time.monotonic() + 7
        while time.monotonic() < deadline:
            with self.lock:
                if self.active == 0:
                    break
            time.sleep(.05)
        self.client.close()
        self.log.close()
        assert not self.thread.is_alive() and self.active == 0


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.forward()

    def do_POST(self):
        self.forward()

    def do_PUT(self):
        self.forward()

    def do_DELETE(self):
        self.forward()

    def forward(self):
        event = self.server.begin(self.command, self.path)
        self.close_connection = True
        try:
            length = int(self.headers.get('Content-Length', '0'))
            assert 0 <= length <= 8 << 20
            body = self.rfile.read(length) if length else b''
            request = json.loads(body) if body else None
            event['request'] = redacted_vectors(request)
            headers = {k: v for k, v in self.headers.items() if k.lower() not in {'host', 'connection', 'content-length', 'accept-encoding'}}
            response = self.server.client.request(self.command, self.server.upstream + self.path, content=body, headers=headers)
            raw = response.content
            assert len(raw) <= 64 << 20
            event.update(status=response.status_code, response_bytes=len(raw), response_sha256=hashlib.sha256(raw).hexdigest())
            if self.server.role != 'qdrant' or '/points/search' in self.path or '/points/query' in self.path:
                event['response'] = redacted_vectors(response.json())
            self.send_response(response.status_code)
            self.send_header('Content-Type', response.headers.get('content-type', 'application/json'))
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(raw)
            self.wfile.flush()
            event['sent_success'] = True
        except Exception as error:
            event.update(error_class=type(error).__name__, sent_success=False)
            try:
                self.send_response(502)
                self.send_header('Content-Length', '0')
                self.send_header('Connection', 'close')
                self.end_headers()
            except OSError:
                pass
        finally:
            self.server.finish(event)
