"""Owned loopback judge simulator; decisions never depend on request text.

POST /judge is numbered at handler entry (including invalid requests). Sequence
1/2/3 cycles equivalent/different/unknown with 20/35/50 ms simulated work.
Decision counts include valid responses generated; sent counts are separate.
GET/HEAD /health and /status never consume a sequence number.
"""
import argparse
import datetime as dt
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import signal
import threading
import time

ROOT = Path(__file__).resolve().parent
MAX_BODY = 1 << 20
DECISIONS = ('equivalent', 'different', 'unknown')
DELAYS_MS = (20, 35, 50)
TEXT_FIELDS = {'current_question', 'cached_question', 'cached_answer'}


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def parse_json(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


class State:
    def __init__(self, folder):
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.started_utc = utc()
        self.started_ns = time.monotonic_ns()
        self.stream = (folder / 'requests.jsonl').open('x', encoding='utf-8')
        self.counts = dict(received=0, completed=0, inflight=0, invalid=0,
                           write_errors=0, audit_errors=0)
        self.decisions = dict.fromkeys(DECISIONS, 0)
        self.sent = dict.fromkeys(DECISIONS, 0)
        self.handler_failed = False

    def begin(self):
        with self.lock:
            self.counts['received'] += 1
            self.counts['inflight'] += 1
            sequence = self.counts['received']
        offset = (sequence - 1) % len(DECISIONS)
        return dict(sequence=sequence, decision=DECISIONS[offset], delay_ms=DELAYS_MS[offset],
                    started_utc=utc(), started_monotonic_ns=time.monotonic_ns(), text_meta={},
                    valid=False, sent_success=False, invalid_reason=None)

    def finish(self, record):
        record['finished_utc'] = utc()
        record['finished_monotonic_ns'] = time.monotonic_ns()
        record['elapsed_ms'] = (record['finished_monotonic_ns'] - record['started_monotonic_ns']) / 1e6
        with self.lock:
            self.counts['completed'] += 1
            self.counts['inflight'] -= 1
            if not record['valid']:
                self.counts['invalid'] += 1
            else:
                self.decisions[record['decision']] += 1
                if record['sent_success']:
                    self.sent[record['decision']] += 1
            if not record['sent_success']:
                self.counts['write_errors'] += 1
            try:
                self.stream.write(json.dumps(record, ensure_ascii=True, separators=(',', ':')) + '\n')
                self.stream.flush()
            except (OSError, ValueError):
                self.counts['audit_errors'] += 1
                self.stop.set()

    def snapshot(self):
        with self.lock:
            return dict(**self.counts, decision_counts=dict(self.decisions),
                        sent_decision_counts=dict(self.sent), stopping=self.stop.is_set(),
                        decision_basis='actual POST /judge arrival sequence; includes invalid arrivals',
                        decision_count_basis='valid completed requests, regardless of response write success')


class Server(ThreadingHTTPServer):
    daemon_threads = False
    block_on_close = True
    request_queue_size = 128

    def __init__(self, address, state):
        self.state = state
        super().__init__(address, Handler)

    def handle_error(self, request, client_address):
        # Never let a framework traceback interpolate request data or headers.
        with self.state.lock:
            self.state.handler_failed = True
        self.state.stop.set()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def setup(self):
        super().setup()
        self.connection.settimeout(2)

    def log_message(self, *args):
        pass

    def respond(self, status, body, head=False):
        encoded = json.dumps(body, ensure_ascii=True, separators=(',', ':')).encode('utf-8')
        self.close_connection = True
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(encoded)))
            self.send_header('Connection', 'close')
            self.end_headers()
            if not head:
                self.wfile.write(encoded)
                self.wfile.flush()
            return True
        except (OSError, ValueError):
            return False

    def status(self, head=False):
        if self.path not in ('/health', '/status'):
            self.respond(404, dict(error='not_found'), head)
            return
        self.respond(200, dict(status='ok', **self.server.state.snapshot()), head)

    def do_GET(self):
        self.status()

    def do_HEAD(self):
        self.status(head=True)

    def do_POST(self):
        if self.path != '/judge':
            self.respond(404, dict(error='not_found'))
            return
        state = self.server.state
        record = state.begin()
        try:
            lengths = self.headers.get_all('Content-Length', [])
            if len(lengths) != 1 or self.headers.get('Transfer-Encoding') is not None:
                record['invalid_reason'] = 'body_framing'
                record['sent_success'] = self.respond(400, dict(error='invalid_request'))
                return
            try:
                length = int(lengths[0])
            except ValueError:
                length = -1
            if length <= 0 or length > MAX_BODY:
                record['invalid_reason'] = 'body_size'
                record['sent_success'] = self.respond(413 if length > MAX_BODY else 400, dict(error='invalid_request'))
                return
            raw = bytearray()
            deadline = time.monotonic() + 2
            while len(raw) < length:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError('body deadline')
                self.connection.settimeout(remaining)
                chunk = self.rfile.read1(min(65536, length - len(raw)))
                if not chunk:
                    raise ValueError('incomplete body')
                raw.extend(chunk)
            self.connection.settimeout(2)
            payload = parse_json(raw)
            if not isinstance(payload, dict) or payload.get('stream') is not False or type(payload.get('n')) is not int or payload.get('n') != 1:
                raise ValueError('completion flags')
            if not isinstance(payload.get('model'), str) or not payload['model'].strip():
                raise ValueError('model')
            messages = payload.get('messages')
            if not isinstance(messages, list) or len(messages) != 2 or not all(isinstance(m, dict) for m in messages):
                raise ValueError('messages')
            if [m.get('role') for m in messages] != ['system', 'user']:
                raise ValueError('roles')
            if not isinstance(messages[0].get('content'), str) or not messages[0]['content'].strip():
                raise ValueError('system instruction')
            if not isinstance(messages[1].get('content'), str):
                raise ValueError('user data')
            texts = parse_json(messages[1]['content'])
            if not isinstance(texts, dict) or set(texts) != TEXT_FIELDS:
                raise ValueError('data keys')
            for key in sorted(TEXT_FIELDS):
                value = texts[key]
                if not isinstance(value, str) or not value:
                    raise ValueError('text type')
                encoded = value.encode('utf-8')
                record['text_meta'][key] = dict(chars=len(value), utf8_bytes=len(encoded), sha256=hashlib.sha256(encoded).hexdigest())
            record['valid'] = True
            time.sleep(record['delay_ms'] / 1000)
            inner = json.dumps(dict(decision=record['decision']), separators=(',', ':'))
            response = dict(id='mock-judge-' + str(record['sequence']), object='chat.completion',
                            created=int(time.time()), model=payload['model'],
                            choices=[dict(index=0, finish_reason='stop',
                                          message=dict(role='assistant', content=inner))])
            record['sent_success'] = self.respond(200, response)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            record['invalid_reason'] = 'protocol'
            record['sent_success'] = self.respond(400, dict(error='invalid_request'))
        except (OSError, TimeoutError):
            record['invalid_reason'] = 'transport_read'
            record['sent_success'] = self.respond(400, dict(error='invalid_request'))
        finally:
            state.finish(record)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', choices=['127.0.0.1'], default='127.0.0.1')
    parser.add_argument('--port', type=int, default=29115)
    parser.add_argument('--output', type=Path, default=ROOT / 'judge')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('port must be within 1..65535')
    folder = (args.output if args.output.is_absolute() else ROOT / args.output).resolve()
    if not folder.is_relative_to(ROOT) or folder == ROOT:
        parser.error('output must be a child directory of this experiment')
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / 'closed.json').exists():
        parser.error('closed receipt already exists; retain it and use a new output directory')
    state = State(folder)
    for name in ('SIGINT', 'SIGBREAK', 'SIGTERM'):
        event = getattr(signal, name, None)
        if event is not None:
            signal.signal(event, lambda signum, frame: state.stop.set())
    server = None
    thread = None
    failure = None
    try:
        server = Server((args.host, args.port), state)
        thread = threading.Thread(target=server.serve_forever, kwargs=dict(poll_interval=.1), daemon=True)
        thread.start()
        print(json.dumps(dict(state='READY', pid=os.getpid(), port=args.port, output=str(folder))), flush=True)
        while not state.stop.wait(.1):
            if not thread.is_alive():
                raise RuntimeError('server thread stopped')
    except BaseException as error:
        failure = type(error).__name__
    finally:
        state.stop.set()
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=3)
        snapshot = state.snapshot()
        with state.lock:
            try:
                state.stream.flush()
            except OSError:
                state.counts['audit_errors'] += 1
            state.stream.close()
        snapshot = state.snapshot()
        log = folder / 'requests.jsonl'
        with log.open('rb') as stream:
            log_sha = hashlib.file_digest(stream, 'sha256').hexdigest()
        passed = failure is None and not state.handler_failed and snapshot['inflight'] == 0 and snapshot['received'] == snapshot['completed'] and snapshot['audit_errors'] == 0 and not (thread and thread.is_alive())
        receipt = dict(state='CLOSED' if passed else 'FAIL', all_checks_pass=passed,
                       pid=os.getpid(), started_utc=state.started_utc, finished_utc=utc(),
                       elapsed_seconds=(time.monotonic_ns() - state.started_ns) / 1e9,
                       failure_class=failure, request_log_sha256=log_sha,
                       handler_failed=state.handler_failed,
                       request_log_bytes=log.stat().st_size, counters=snapshot,
                       boundary='Scripted simulation only; decision is independent of input meaning or ground truth')
        with (folder / 'closed.json').open('x', encoding='utf-8') as stream:
            json.dump(receipt, stream, ensure_ascii=True, indent=2)
        print(json.dumps(receipt, ensure_ascii=True), flush=True)
    raise SystemExit(0 if passed else 1)


if __name__ == '__main__':
    main()
