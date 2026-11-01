"""Explicit registered-window tests; no business/model/Qdrant process is used."""
import base64
import copy
from email.message import Message
import io
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

import perf_day_sources as S


def limits(**changes):
    return S.CaptureLimits(128, 2097152, 8388608, 64, 4194304, 4, 10, **changes)


def proxy(observe=False, keepalive=False):
    folder = mock.MagicMock()
    folder.__truediv__.side_effect = lambda _: SimpleNamespace(exists=lambda: False)
    with mock.patch.object(S, "_checked_directory", return_value=(Path("owned"), folder)):
        return S.NativeCaptureProxy(root="owned", directory="owned/capture",
            upstream_url="http://127.0.0.1:1", collection="owned",
            limits=limits(upstream_keepalive=keepalive, observe_upstream_phases=observe))


def handler(raw=b'{"query":[1,0,0],"limit":2}'):
    headers = Message()
    for key, value in (("Content-Length", str(len(raw))), ("Content-Type", "application/json"),
                       ("Connection", "keep-alive"), ("X-Preserved", "unchanged")):
        headers[key] = value
    return SimpleNamespace(command="POST", path="/collections/owned/points/query", headers=headers,
        connection=mock.Mock(), rfile=io.BytesIO(raw), wfile=io.BytesIO(), close_connection=False,
        send_response_only=mock.Mock(), send_header=mock.Mock(), end_headers=mock.Mock(), send_error=mock.Mock())


class UpstreamPhaseObservationTests(unittest.TestCase):
    def test_strict_bool_and_default_off(self):
        self.assertIs(limits().observe_upstream_phases, False)
        for value in (0, 1, "false", "true", None, [], {}):
            with self.subTest(value=value), self.assertRaises(S.SourceError):
                limits(observe_upstream_phases=value)
        self.assertTrue(limits(observe_upstream_phases=True, upstream_keepalive=True).upstream_keepalive)

    def test_default_uses_original_connection_without_observation_fields(self):
        calls = []
        raw = b'{"query":[1,0,0], "literal":"original bytes"}'

        class Response:
            status, reason, will_close, length = 200, "OK", False, 2
            def getheaders(self): return [("Content-Type", "application/json")]
            def read(self, _): self.length = 0; return b'{}'

        class Connection:
            def __init__(self, *args, **kwargs):
                calls.append(("init", args, kwargs))
            def request(self, method, path, *, body, headers):
                calls.append(("request", method, path, body, dict(headers)))
            def getresponse(self): return Response()
            def close(self): calls.append(("close",))

        p = proxy()
        h = handler(raw)
        with mock.patch.object(S, "HTTPConnection", Connection), mock.patch.object(S, "_ObservedHTTPConnection", side_effect=AssertionError("default enabled observer")):
            p._handle(h)
        rows = p.poll(128)
        self.assertEqual(len(rows), 3)
        self.assertIsNone(p.first_failure)
        self.assertEqual(calls[0][2]["timeout"], 10)
        self.assertEqual(calls[1][1:4], ("POST", h.path, raw))
        self.assertEqual(calls[1][4]["Connection"], "close")
        self.assertEqual(calls[1][4]["X-Preserved"], "unchanged")
        self.assertEqual(h.headers["Connection"], "keep-alive")
        self.assertEqual(base64.b64decode(rows[0]["body_base64"]), raw)
        for row in rows:
            self.assertFalse(any(k.startswith(("upstream_connect_", "upstream_send_")) for k in row.get("timing", {})))
            attempt = row.get("upstream_attempt", {})
            self.assertFalse(any(k.startswith(("connect_", "send_", "failure_", "phase_observation")) for k in attempt))
        self.assertEqual((p.upstream_attempts, p.upstream_new, p.upstream_closed), (1, 1, 1))

    def test_real_connect_send_and_pool_rpc_reset(self):
        received = []

        class Backend(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *_): pass
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                received.append((self.path, body, self.headers.get("X-Preserved")))
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b'{}')

        server = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        p = proxy(True, True)
        p.upstream = SimpleNamespace(hostname="127.0.0.1", port=server.server_address[1])
        try:
            snapshots = []
            for raw in (b'{"round":1}', b'{"round":2,"different":true}'):
                h = handler(raw)
                p._handle(h)
                rows = p.poll(128)
                self.assertEqual(len(rows), 3)
                self.assertIsNone(p.first_failure)
                self.assertEqual(h.wfile.getvalue(), b'{}')
                timing, attempt = rows[-1]["timing"], rows[-1]["upstream_attempt"]
                self.assertEqual(attempt["send_attempt_calls"], 2)
                self.assertEqual(attempt["send_completed_calls"], 2)
                self.assertEqual(attempt["send_attempted_bytes"], attempt["send_completed_bytes"])
                self.assertGreater(attempt["send_completed_bytes"], len(raw))
                self.assertIsNone(attempt["failure_subphase"])
                snapshots.append((timing, attempt, copy.deepcopy((timing, attempt))))
            first_time, first_attempt, saved = snapshots[0]
            second_time, second_attempt, _ = snapshots[1]
            self.assertEqual((first_time, first_attempt), saved)
            self.assertEqual(first_attempt["connect_attempt_calls"], 1)
            self.assertEqual(first_attempt["connect_completed_calls"], 1)
            self.assertLessEqual(first_time["upstream_connect_start_monotonic_ns"], first_time["upstream_connect_done_monotonic_ns"])
            self.assertEqual(second_attempt["connect_attempt_calls"], 0)
            self.assertEqual(second_attempt["connect_completed_calls"], 0)
            self.assertNotIn("upstream_connect_start_monotonic_ns", second_time)
            self.assertGreaterEqual(second_time["upstream_send_first_start_monotonic_ns"], first_time["upstream_send_last_done_monotonic_ns"])
            self.assertEqual([r[1] for r in received], [b'{"round":1}', b'{"round":2,"different":true}'])
            self.assertTrue(all(r[2] == "unchanged" for r in received))
            self.assertEqual((p.upstream_new, p.upstream_reuse, p.upstream_attempts), (1, 1, 2))
        finally:
            while not p.upstream_pool.empty():
                p._close_upstream(p.upstream_pool.get_nowait()["connection"])
            server.shutdown()
            server.server_close()
            thread.join(2)
        self.assertFalse(thread.is_alive())

    def test_connect_timeout_retains_original_error_and_invalidates_without_retry(self):
        p = proxy(True)
        original = TimeoutError(10060, "synthetic connect timeout")
        original.winerror = 10060
        with mock.patch.object(HTTPConnection, "connect", side_effect=original) as connect, mock.patch.object(HTTPConnection, "getresponse", side_effect=AssertionError("read headers after failed connect")), mock.patch.object(p, "_fail", wraps=p._fail) as fail:
            p._handle(handler())
            refused = handler()
            p._handle(refused)
        rows = p.poll(128)
        self.assertEqual(connect.call_count, 1)
        self.assertIs(fail.call_args_list[0].args[1], original)
        self.assertEqual([r["kind"] for r in rows], ["native_request", "native_transport_closed"])
        closed = rows[-1]
        attempt, timing = closed["upstream_attempt"], closed["timing"]
        self.assertEqual(closed["error"]["phase"], "upstream_connect_write")
        self.assertEqual(attempt["failure_subphase"], "connect")
        self.assertEqual(attempt["failure_errno"], 10060)
        self.assertEqual(attempt["failure_winerror"], 10060)
        self.assertEqual((attempt["connect_attempt_calls"], attempt["connect_completed_calls"]), (1, 0))
        self.assertEqual((attempt["send_attempt_calls"], attempt["send_completed_calls"]), (1, 0))
        self.assertGreater(attempt["send_attempted_bytes"], 0)
        self.assertEqual(attempt["send_completed_bytes"], 0)
        self.assertIn("upstream_connect_error_monotonic_ns", timing)
        self.assertNotIn("upstream_connect_done_monotonic_ns", timing)
        self.assertNotIn("upstream_headers_monotonic_ns", timing)
        self.assertIsNone(closed["response_event_id"])
        self.assertTrue(p.sealed and p.failure_event.is_set())
        self.assertEqual((p.upstream_attempts, p.upstream_new, p.upstream_closed), (1, 1, 1))
        refused.send_error.assert_called_once_with(503, "native capture sealed")

    def test_send_timeout_keeps_partial_progress_unknown_and_invalidates(self):
        p = proxy(True)
        original = TimeoutError(10060, "synthetic send timeout")
        original.winerror = 10060
        sent = []

        class Socket:
            def sendall(self, data):
                sent.append(bytes(data))
                if len(sent) == 2:
                    # Real sendall has no byte-count return on this failure.
                    raise original
            def close(self): pass

        def connect(connection):
            connection.sock = Socket()

        with mock.patch.object(HTTPConnection, "connect", connect), mock.patch.object(HTTPConnection, "getresponse", side_effect=AssertionError("read headers after failed send")), mock.patch.object(p, "_fail", wraps=p._fail) as fail:
            p._handle(handler())
        rows = p.poll(128)
        closed = rows[-1]
        attempt, timing = closed["upstream_attempt"], closed["timing"]
        self.assertIs(fail.call_args_list[0].args[1], original)
        self.assertEqual(closed["error"]["phase"], "upstream_connect_write")
        self.assertEqual(attempt["failure_subphase"], "send")
        self.assertEqual((attempt["connect_attempt_calls"], attempt["connect_completed_calls"]), (1, 1))
        self.assertEqual((attempt["send_attempt_calls"], attempt["send_completed_calls"]), (2, 1))
        self.assertEqual(attempt["send_attempted_bytes"], sum(map(len, sent)))
        self.assertEqual(attempt["send_completed_bytes"], len(sent[0]))
        self.assertIsNone(attempt["failed_send_partial_bytes"])
        self.assertIn("upstream_connect_done_monotonic_ns", timing)
        self.assertIn("upstream_send_error_monotonic_ns", timing)
        self.assertNotIn("upstream_connect_error_monotonic_ns", timing)
        self.assertNotIn("upstream_headers_monotonic_ns", timing)
        self.assertTrue(p.sealed and p.failure_event.is_set())
        self.assertEqual((p.upstream_attempts, p.upstream_new, p.upstream_closed), (1, 1, 1))
        self.assertEqual(len(rows), 2)


if __name__ == "__main__":
    unittest.main()
