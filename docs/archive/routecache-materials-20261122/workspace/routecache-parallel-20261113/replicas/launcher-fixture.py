"""Tiny Python process fixture. No gateway, Qdrant, embedding or model work."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import signal

p = argparse.ArgumentParser()
p.add_argument('-config', required=True)
p.add_argument('-routing')
p.add_argument('-semantic-shutdown-drain')
args = p.parse_args()
with open(args.config, encoding='utf-8') as stream:
    cfg = json.load(stream)
host, port = cfg['server']['listen'].rsplit(':', 1)
stopped = False


def stop(*_):
    global stopped
    stopped = True


for sig in [signal.SIGINT, signal.SIGTERM] + ([signal.SIGBREAK] if hasattr(signal, 'SIGBREAK') else []):
    signal.signal(sig, stop)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'{}')


server = HTTPServer((host, int(port)), Handler)
server.timeout = .05
while not stopped:
    server.handle_request()
server.server_close()
print(json.dumps(dict(msg='semantic_shutdown_drained', worker_joined=True,
    pending_semantic_tasks=0, active_work_after_join=0, forced_cancel=False, elapsed_ms=1)), flush=True)
