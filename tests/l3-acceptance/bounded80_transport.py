"""Bounded M16 observations around the unchanged M14 controlled client.

Importing this module starts no process, listener, or request.  Proxy timestamps
belong to this process; the loadgen's elapsed timestamps remain authoritative for
client timing.  HTTP transfer framing is not part of the saved SSE entity bytes.
"""
from __future__ import annotations

import hashlib
import base64
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import threading
import time


class ProbeError(RuntimeError):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def save_new(path, value):
    """Never replace an earlier observation or failed run."""
    with Path(path).open("xb") as handle:
        handle.write(canonical(value))
        handle.flush()


def identity_key(value):
    fields = ("run_id", "arm", "phase", "stage_trace_index",
              "original_trace_i", "intent_id")
    if set(value) != set(fields):
        raise ProbeError("incomplete or extended composite identity")
    for key in ("run_id", "arm", "phase", "intent_id"):
        if not isinstance(value[key], str) or not value[key]:
            raise ProbeError("invalid identity text")
    if type(value["stage_trace_index"]) is not int or value["stage_trace_index"] < 1:
        raise ProbeError("invalid identity index")
    original = value["original_trace_i"]
    if not (original is None and value["phase"] == "source"):
        if type(original) is not int or original < 1:
            raise ProbeError("invalid original identity index")
    return tuple(value[key] for key in fields)


class EventJournal:
    def __init__(self, path):
        self.path = Path(path)
        self.handle = self.path.open("xb")
        self.lock = threading.RLock()
        self.sequence = 0
        self.closed = False

    def event(self, event, **data):
        with self.lock:
            if self.closed:
                raise ProbeError("event after journal close")
            self.sequence += 1
            row = dict(sequence_id=self.sequence, event=event, pid=os.getpid(),
                       clock="bounded80 runner process", unix_ns=time.time_ns(),
                       monotonic_ns=time.monotonic_ns(), **data)
            self.handle.write(canonical(row) + b"\n")
            self.handle.flush()
            return row

    def close(self):
        with self.lock:
            if not self.closed:
                self.handle.flush()
                self.handle.close()
                self.closed = True


class AdmissionGate:
    """One immutable sequence, one in-flight upstream, permanent first stop.

    An M14 worker can already hold qualification when this gate rejects its
    HTTP request.  That remains granted in M14's ledger and is separately
    recorded as never forwarded to the Gateway.
    """
    ORDER = (("A", "warmup", 6), ("A", "formal", 32),
             ("C", "source", 4), ("C", "warmup", 6),
             ("C", "formal", 32))

    def __init__(self, identities, *, abort, check, event):
        self.identities = tuple(dict(row) for row in identities)
        expected = [(arm, phase, i) for arm, phase, count in self.ORDER
                    for i in range(1, count + 1)]
        keys = [identity_key(row) for row in self.identities]
        if len(keys) != 80 or len(set(keys)) != 80:
            raise ProbeError("the whole immutable plan must contain 80 unique identities")
        actual = [(row["arm"], row["phase"], row["stage_trace_index"])
                  for row in self.identities]
        if actual != expected or len({row["run_id"] for row in self.identities}) != 1:
            raise ProbeError("unexpected phase order or run identity")
        self.abort, self.check, self.event = abort, check, event
        self.lock = threading.RLock()
        self.cursor = 0
        self.inflight = None
        self.first_failure = None
        self.records = {}

    def seal(self, reason, detail=None, *, test_event=False):
        with self.lock:
            if self.first_failure is None:
                self.first_failure = dict(reason=reason, detail=detail,
                                          discovered_monotonic_ns=time.monotonic_ns())
                # Seal is durable in memory before any fallible event write.
                self.abort.request(reason, self.first_failure, test_event=test_event)
                self.event("ADMISSION_SEALED", failure=self.first_failure,
                           next_ordinal=self.cursor + 1)
            return self.first_failure

    def begin(self, identity):
        with self.lock:
            key = identity_key(identity)
            if self.first_failure is not None or self.abort.event.is_set():
                raise ProbeError("admission permanently sealed")
            if self.inflight is not None:
                self.seal("concurrent_upstream", identity)
                raise ProbeError("more than one in-flight Gateway request")
            if self.cursor >= 80 or key != identity_key(self.identities[self.cursor]):
                self.seal("identity_out_of_order", identity)
                raise ProbeError("unexpected or repeated request identity")
            try:
                self.check()
            except BaseException as exc:
                self.seal("budget_gate_failed", dict(type=type(exc).__name__, error=str(exc)))
                raise
            if self.abort.event.is_set():
                raise ProbeError("abort while awaiting budget qualification")
            self.inflight = key
            self.cursor += 1
            row = dict(identity=dict(identity), ordinal=self.cursor,
                       gateway_forward_started_monotonic_ns=None,
                       upstream_complete=False, validation_complete=False)
            self.records[key] = row
            self.event("PROXY_ADMITTED", identity=identity, ordinal=self.cursor)
            return row

    def forwarded(self, identity):
        with self.lock:
            key = identity_key(identity)
            if self.inflight != key or self.first_failure is not None or self.abort.event.is_set():
                raise ProbeError("request lost upstream admission")
            self.check()
            self.records[key]["gateway_forward_started_monotonic_ns"] = time.monotonic_ns()
            self.event("GATEWAY_FORWARD_STARTED", identity=identity)

    def finish(self, identity, *, valid, upstream_complete=True):
        with self.lock:
            key = identity_key(identity)
            if self.inflight != key:
                raise ProbeError("duplicate or unqualified proxy terminal")
            self.records[key]["upstream_complete"] = bool(upstream_complete)
            self.records[key]["validation_complete"] = bool(valid)
            self.inflight = None
            if not valid:
                self.seal("response_validation_failed", identity)
            self.event("PROXY_TERMINAL", identity=identity, valid=bool(valid))

    def remaining(self):
        with self.lock:
            return [dict(identity=row, proxy_state="not_forwarded")
                    for row in self.identities[self.cursor:]]


def public_headers(headers):
    secret = {"authorization", "proxy-authorization", "cookie", "set-cookie",
              "x-api-key", "api-key"}
    return [[key, "<redacted>" if key.lower() in secret else value]
            for key, value in headers]


def materialize_request(raw, row, *, model, temperature_policy):
    """The sole possible body adjustment is a predeclared temperature=0.

    Both original and forwarded entity bytes are retained.  This is not an
    attempt to change a completed request's interpretation.
    """
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    try:
        body = json.loads(raw.decode("utf-8"),
                          object_pairs_hook=unique_pairs,
                          parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    except (UnicodeError, ValueError) as exc:
        raise ProbeError("invalid client JSON body") from exc
    if not isinstance(body, dict) or body.get("stream") is not True:
        raise ProbeError("stream must be true")
    if type(body.get("max_tokens")) is not int or body["max_tokens"] != 64:
        raise ProbeError("max_tokens must be exactly 64")
    if body.get("model") != model:
        raise ProbeError("unexpected request model")
    messages = body.get("messages")
    if messages != [{"role": "user", "content": row["prompt"]}]:
        raise ProbeError("request prompt or messages differ from frozen identity")
    allowed = {"model", "messages", "stream", "max_tokens", "temperature", "stream_options"}
    if set(body) - allowed:
        raise ProbeError("undeclared request parameter")
    if body.get("stream_options") != {"include_usage": True}:
        raise ProbeError("terminal usage must be requested")
    changed = False
    if "temperature" not in body:
        if temperature_policy != "insert_zero_if_absent":
            raise ProbeError("temperature=0 was not materialized by client")
        body["temperature"] = 0
        changed = True
    elif type(body["temperature"]) not in (int, float) or body["temperature"] != 0:
        raise ProbeError("temperature must be exactly zero")
    if temperature_policy not in ("require_explicit_zero", "insert_zero_if_absent"):
        raise ProbeError("unknown frozen temperature policy")
    return (canonical(body) if changed else raw), dict(
        policy=temperature_policy, changed=changed,
        original_sha256=sha256(raw), forwarded_sha256=sha256(canonical(body) if changed else raw),
        only_declared_change="insert temperature=0" if changed else None)


class TerminalFrameBuffer:
    """Forward complete nonterminal frames; retain DONE and any trailing data."""
    def __init__(self):
        self.pending = b""
        self.terminal_seen = False
        self.held = bytearray()

    def feed(self, data):
        if self.terminal_seen:
            self.held.extend(data)
            return []
        self.pending += data
        frames = []
        while True:
            positions = [(self.pending.find(separator), separator)
                         for separator in (b"\n\n", b"\r\n\r\n")]
            positions = [(position, separator) for position, separator in positions if position >= 0]
            if not positions:
                break
            position, separator = min(positions, key=lambda item: item[0])
            frame, self.pending = self.pending[:position + len(separator)], self.pending[position + len(separator):]
            if any(line.strip() == b"data: [DONE]" for line in frame.splitlines()):
                self.terminal_seen = True
                self.held.extend(frame)
                self.held.extend(self.pending)
                self.pending = b""
                break
            frames.append(frame)
        return frames

    def tail(self):
        return bytes(self.held) + self.pending


class _ObserverServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False


class StreamObserver:
    """Symmetric fixed-loopback hop; callbacks implement the public source API.

    ``before`` runs after the existing budget qualification and before the
    actual upstream call. ``validate`` runs while the terminal frame is held.
    Neither callback may perform an evidence-tree scan.  No callback is invoked
    by importing this module.
    """
    def __init__(self, *, arm, port, upstream_port, folder, rows, gate, parse,
                 before, on_forward, validate, model, temperature_policy,
                 timeout_seconds=15.0):
        if arm not in ("A", "C") or type(port) is not int or type(upstream_port) is not int:
            raise ProbeError("invalid fixed loopback endpoint")
        if not (0 <= port <= 65535 and 1 <= upstream_port <= 65535) or (port and port == upstream_port):
            raise ProbeError("invalid observer/upstream port")
        if not (0 < timeout_seconds <= 30):
            raise ProbeError("invalid observer timeout")
        self.arm, self.port, self.upstream_port = arm, port, upstream_port
        self.folder, self.gate = Path(folder), gate
        self.rows = {identity_key(row["identity"]): row for row in rows}
        self.stage_rows = {(row["identity"]["arm"], row["identity"]["phase"], row["i"]): row for row in rows}
        self.ordinals = {identity_key(value): index for index, value in enumerate(gate.identities, 1)} if hasattr(gate, "identities") else {}
        self.parse, self.before, self.validate = parse, before, validate
        self.on_forward = on_forward
        self.model, self.temperature_policy = model, temperature_policy
        self.timeout_seconds = timeout_seconds
        self.phase = None
        self.phase_anchor_ns = self.last_forward_ns = None
        self.server = self.thread = None
        self.lock = threading.RLock()
        self.connections, self.handlers, self.observations = set(), set(), []
        self.first_failure = None
        self.rejection_sequence = 0
        self.closed = False

    def set_phase(self, phase, *, anchor_monotonic_ns):
        with self.gate.lock:
            if self.gate.inflight is not None or phase not in ("source", "warmup", "formal"):
                raise ProbeError("cannot change an active phase")
            if type(anchor_monotonic_ns) is not int or anchor_monotonic_ns <= 0:
                raise ProbeError("missing runner phase launch anchor")
            self.phase = phase
            self.phase_anchor_ns = anchor_monotonic_ns
            self.last_forward_ns = None

    def _schedule(self, row, observation):
        observation["schedule_gate_start_monotonic_ns"] = time.monotonic_ns()
        offset = row.get("at_ms", (row["identity"]["stage_trace_index"] - 1) * 1000)
        if type(offset) is not int or offset != (row["identity"]["stage_trace_index"] - 1) * 1000:
            raise ProbeError("phase schedule differs from frozen 1000ms offsets")
        target = self.phase_anchor_ns + offset * 1000000
        if self.last_forward_ns is not None:
            target = max(target, self.last_forward_ns + 1000000000)
        while time.monotonic_ns() < target:
            if self.gate.abort.event.wait((target - time.monotonic_ns()) / 1000000000):
                raise ProbeError("abort during fixed schedule wait")
        observation["schedule_gate_end_monotonic_ns"] = time.monotonic_ns()
        observation["minimum_forward_monotonic_ns"] = target
        observation["runner_phase_anchor_monotonic_ns"] = self.phase_anchor_ns
        observation["runner_planned_offset_ns"] = offset * 1000000

    def _failure(self, reason, exc):
        detail = dict(type=type(exc).__name__, error=str(exc))
        with self.lock:
            if self.first_failure is None:
                self.first_failure = dict(reason=reason, **detail)
        self.gate.seal(reason, detail)

    def start(self):
        if self.server is not None or self.closed:
            raise ProbeError("observer already started or closed")
        observer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_args):
                pass

            def handle(self):
                try:
                    super().handle()
                except (ConnectionResetError, TimeoutError):
                    # No active POST reaches here: _handle records every such
                    # exception. An idle keep-alive peer can close after exit.
                    pass

            def setup(self):
                super().setup()
                self.connection.settimeout(observer.timeout_seconds)
                with observer.lock:
                    observer.connections.add(self.connection)
                    observer.handlers.add(threading.current_thread())

            def finish(self):
                try:
                    super().finish()
                finally:
                    with observer.lock:
                        observer.connections.discard(self.connection)
                        observer.handlers.discard(threading.current_thread())

            def do_POST(self):
                observer._handle(self)

            def do_GET(self):
                observer._reject(self, ProbeError("observer accepts only the frozen business POST"))

            do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = do_GET

        self.server = _ObserverServer(("127.0.0.1", self.port), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": .05}, name=f"bm80-observer-{self.arm}")
        self.thread.start()
        self.gate.event("STREAM_OBSERVER_STARTED", arm=self.arm, host="127.0.0.1", port=self.port,
                        upstream_port=self.upstream_port)
        return self

    def _reject(self, handler, exc):
        self._failure("observer_request_rejected", exc)
        try:
            handler.send_response(503)
            handler.send_header("Content-Length", "0")
            handler.send_header("Connection", "close")
            handler.end_headers()
        finally:
            handler.close_connection = True

    def _handle(self, handler):
        identity = row = admission = folder = raw_handle = upstream = body = None
        observation = dict(clock="bounded80 runner process", pid=os.getpid(), arm=self.arm,
                           proxy_accept_monotonic_ns=time.monotonic_ns(),
                           upstream_status=None, upstream_complete=False, validation_complete=False,
                           client_delivery_complete=False, error=None, failure_operation=None,
                           upstream_entity_read_events=[], downstream_entity_write_events=[])
        for name in ("budget_gate_start", "budget_gate_end", "source_gate_start", "source_gate_end",
                     "schedule_gate_start", "schedule_gate_end", "minimum_forward", "runner_phase_anchor",
                     "upstream_started", "upstream_request_written", "upstream_headers", "upstream_complete",
                     "upstream_http_call_started",
                     "terminal_hold_start", "terminal_hold_end"):
            observation.setdefault(name + "_monotonic_ns", None)
        operation = "read_request"
        headers_sent = False
        raw = bytearray()
        try:
            if handler.path != "/v1/chat/completions" or handler.client_address[0] != "127.0.0.1":
                raise ProbeError("unexpected path or peer")
            lengths = handler.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
                raise ProbeError("one bounded Content-Length is required")
            length = int(lengths[0])
            if not (0 < length <= 65536) or handler.headers.get("Transfer-Encoding"):
                raise ProbeError("unbounded/chunked client request")
            body = handler.rfile.read(length)
            if len(body) != length:
                raise ProbeError("incomplete client request")
            with self.gate.lock:
                index = handler.headers.get("X-Trace-Index", "")
                if not index.isascii() or not index.isdigit() or str(int(index)) != index:
                    raise ProbeError("client trace index differs from active composite identity")
                row = self.stage_rows.get((self.arm, self.phase, int(index)))
                if row is None:
                    raise ProbeError("request outside frozen arm/phase identities")
                identity = row["identity"]
                observation.update(identity=identity, ordinal=self.ordinals[identity_key(identity)])
                forwarded, policy = materialize_request(body, row, model=self.model,
                                                       temperature_policy=self.temperature_policy)
                observation["budget_gate_start_monotonic_ns"] = time.monotonic_ns()
                admission = self.gate.begin(identity)
                observation["budget_gate_end_monotonic_ns"] = time.monotonic_ns()
            folder = self.folder / f"{admission['ordinal']:03d}"
            folder.mkdir(exist_ok=False)
            observation.update(identity=identity, ordinal=admission["ordinal"], request_policy=policy)
            save_new(folder / "request.json", dict(identity=identity, method="POST", path=handler.path,
                headers=public_headers(list(handler.headers.items())), client_body_utf8=body.decode("utf-8"),
                forwarded_body_utf8=forwarded.decode("utf-8") if policy["changed"] else None, **policy))
            raw_handle = (folder / "response.sse").open("xb")
            operation = "before_forward"
            self._schedule(row, observation)
            observation["source_gate_start_monotonic_ns"] = time.monotonic_ns()
            self.before(row, observation)
            observation["source_gate_end_monotonic_ns"] = time.monotonic_ns()
            self.gate.forwarded(identity)
            operation = "write_upstream_request"
            upstream = http.client.HTTPConnection("127.0.0.1", self.upstream_port,
                                                  timeout=self.timeout_seconds)
            excluded = {"connection", "proxy-connection", "keep-alive", "transfer-encoding", "te",
                        "trailer", "upgrade", "host", "content-length", "expect"}
            headers = {key: value for key, value in handler.headers.items() if key.lower() not in excluded}
            headers["Content-Length"] = str(len(forwarded))
            observation["upstream_started_monotonic_ns"] = time.monotonic_ns()
            self.on_forward(row, observation)
            observation["upstream_http_call_started_monotonic_ns"] = time.monotonic_ns()
            self.last_forward_ns = observation["upstream_http_call_started_monotonic_ns"]
            upstream.request("POST", handler.path, body=forwarded, headers=headers)
            observation["upstream_request_written_monotonic_ns"] = time.monotonic_ns()
            operation = "read_upstream_headers"
            response = upstream.getresponse()
            observation["upstream_headers_monotonic_ns"] = time.monotonic_ns()
            response_headers = response.getheaders()
            observation.update(upstream_status=response.status, response_headers=public_headers(response_headers))
            handler.send_response_only(response.status)
            for key, value in response_headers:
                if key.lower() not in excluded:
                    handler.send_header(key, value)
            handler.send_header("Transfer-Encoding", "chunked")
            handler.end_headers()
            headers_sent = True
            buffer = TerminalFrameBuffer()

            def write_entity(data):
                nonlocal operation
                if not data:
                    return
                operation = "write_downstream_entity"
                start = time.monotonic_ns()
                handler.wfile.write(f"{len(data):x}\r\n".encode("ascii") + data + b"\r\n")
                handler.wfile.flush()
                observation["downstream_entity_write_events"].append(dict(start_ns=start,
                    end_ns=time.monotonic_ns(), bytes=len(data), sha256=sha256(data)))

            while True:
                operation = "read_upstream_entity"
                chunk = response.read1(65536)
                if not chunk:
                    break
                if len(raw) + len(chunk) > 1048576:
                    raise ProbeError("response entity exceeds 1 MiB")
                read_ns = time.monotonic_ns()
                raw.extend(chunk)
                raw_handle.write(chunk)
                raw_handle.flush()
                observation["upstream_entity_read_events"].append(dict(monotonic_ns=read_ns, bytes=len(chunk)))
                for frame in buffer.feed(chunk):
                    write_entity(frame)
                if buffer.terminal_seen and observation["terminal_hold_start_monotonic_ns"] is None:
                    observation["terminal_hold_start_monotonic_ns"] = time.monotonic_ns()
            observation["upstream_complete"] = True
            observation["upstream_complete_monotonic_ns"] = time.monotonic_ns()
            operation = "validate_complete_response"
            if response.status != 200:
                raise ProbeError(f"upstream HTTP {response.status}")
            encoding = response.getheader("Content-Encoding", "identity").strip().lower()
            if encoding not in ("", "identity"):
                raise ProbeError("SSE entity Content-Encoding must be identity")
            parsed = self.parse(bytes(raw))
            observation["validation"] = self.validate(row, parsed, dict(response_headers), observation)
            observation["validation_complete"] = True
            # Upstream has finished.  Release its slot before exposing DONE:
            # a fast client may begin its next HTTP call as soon as it sees it.
            # That call still has to confirm the previous client terminal in
            # ``before`` before it can reach the Gateway.
            self.gate.finish(identity, valid=True)
            admission = None
            write_entity(buffer.tail())
            observation["terminal_hold_end_monotonic_ns"] = time.monotonic_ns()
            operation = "close_downstream_entity"
            handler.wfile.write(b"0\r\n\r\n")
            handler.wfile.flush()
            observation["client_delivery_complete"] = True
        except BaseException as exc:
            observation["error"] = dict(type=type(exc).__name__, error=str(exc))
            observation["failure_operation"] = operation
            self._failure("stream_observer_failed", exc)
            if admission is not None:
                self.gate.finish(identity, valid=False,
                                 upstream_complete=observation["upstream_complete"])
                admission = None
            if not headers_sent:
                try:
                    handler.send_response(503)
                    handler.send_header("Content-Length", "0")
                    handler.send_header("Connection", "close")
                    handler.end_headers()
                except OSError:
                    pass
            handler.close_connection = True
        finally:
            observation["proxy_closed_monotonic_ns"] = time.monotonic_ns()
            observation.update(raw_sse_sha256=sha256(raw), raw_sse_bytes=len(raw))
            try:
                if upstream:
                    upstream.close()
                if raw_handle:
                    raw_handle.flush()
                    raw_handle.close()
                if folder:
                    observation["evidence_path"] = str(folder / "observation.json")
                    save_new(folder / "observation.json", observation)
                elif observation["error"] is not None:
                    with self.lock:
                        self.rejection_sequence += 1
                        rejected = self.folder / "rejected-requests.jsonl"
                        observation.update(evidence_path=str(rejected), rejection_sequence_id=self.rejection_sequence)
                        with rejected.open("ab") as handle:
                            handle.write(canonical(dict(observation=observation,
                                method=handler.command, path=handler.path,
                                headers=public_headers(list(handler.headers.items())),
                                raw_request_base64=None if body is None else base64.b64encode(body).decode("ascii"),
                                raw_request_sha256=None if body is None else sha256(body))) + b"\n")
                            handle.flush()
                with self.lock:
                    self.observations.append(observation)
            except BaseException as exc:
                self._failure("observer_evidence_write_failed", exc)

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.server:
            self.server.shutdown()
            self.thread.join(timeout=2)
            with self.lock:
                connections, handlers = list(self.connections), list(self.handlers)
            for connection in connections:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                connection.close()
            deadline = time.monotonic() + self.timeout_seconds + 1
            for thread in handlers:
                thread.join(timeout=max(0, deadline - time.monotonic()))
            self.server.server_close()
            if self.thread.is_alive() or any(thread.is_alive() for thread in handlers):
                self._failure("observer_threads_unconfirmed", ProbeError("observer thread did not exit"))
        try:
            self.gate.event("STREAM_OBSERVER_CLOSED", arm=self.arm, port=self.port,
                            failure=self.first_failure, handlers_remaining=len(self.handlers))
        except BaseException as exc:
            self.first_failure = self.first_failure or dict(reason="observer_close_event_failed",
                type=type(exc).__name__, error=str(exc))
            if hasattr(self.gate, "seal"):
                try:
                    self.gate.seal("observer_close_event_failed", self.first_failure)
                except Exception:
                    pass
            raise
        finally:
            save_new(self.folder / "observer-close.json", dict(arm=self.arm, port=self.port,
                failure=self.first_failure, listener_closed=True, port_rebind_verified=None,
                thread_exited=self.thread is None or not self.thread.is_alive(),
                handlers_exited=not self.handlers))
