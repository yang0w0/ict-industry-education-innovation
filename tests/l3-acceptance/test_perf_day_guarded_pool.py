"""Registered-window tests only: at most one HTTP server and two real RPCs."""
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

import perf_day_sources as S
from test_perf_day_upstream_phases import handler


def limits(**changes):
    options = dict(upstream_keepalive=True, observe_upstream_phases=True,
                   upstream_pool_policy="guarded_idle", upstream_pool_max_idle_ms=250)
    options.update(changes)
    return S.CaptureLimits(128, 2097152, 8388608, 64, 4194304, 4, 10, **options)


def proxy(**changes):
    folder = mock.MagicMock()
    folder.__truediv__.side_effect = lambda _: SimpleNamespace(exists=lambda: False)
    with mock.patch.object(S, "_checked_directory", return_value=(Path("owned"), folder)):
        return S.NativeCaptureProxy(root="owned", directory="owned/capture", upstream_url="http://127.0.0.1:1",
                                    collection="owned", limits=limits(**changes))


class Socket:
    def fileno(self): return 123


class Connection:
    def __init__(self, *args, **kwargs):
        self.sock = Socket()
        self.calls, self.closes = [], 0
    def begin_rpc(self, timing, attempt):
        self.timing, self.attempt = timing, attempt
    def request(self, method, path, *, body, headers):
        self.calls.append((method, path, body, dict(headers)))
    def getresponse(self):
        return SimpleNamespace(status=200, reason="OK", will_close=False, length=0,
                               getheaders=lambda: [("Content-Length", "2")], read=lambda _: b"{}")
    def close(self): self.closes += 1


def pool_entry(p, connection, name="idle", idle_ns=0):
    p.upstream_pool.put_nowait(dict(connection=connection, connection_id=name,
        idle_since_monotonic_ns=time.monotonic_ns()-idle_ns))
    p.upstream_new += 1  # Represents one earlier-created connection, not an RPC.


class GuardedPoolTests(unittest.TestCase):
    def test_strict_policy_types_and_no_half_enabled_configuration(self):
        default = S.CaptureLimits(128, 2097152, 8388608, 64, 4194304, 4, 10)
        self.assertEqual((default.upstream_pool_policy, default.upstream_pool_max_idle_ms), ("legacy", 0))
        self.assertEqual(limits().upstream_pool_max_idle_ms, 250)
        bad = [dict(upstream_pool_policy=v) for v in (None, False, 1, [], "guarded", "")]
        bad += [dict(upstream_pool_max_idle_ms=v) for v in (True, False, "250", 1.5, None, 0, -1)]
        bad += [dict(upstream_keepalive=False), dict(observe_upstream_phases=False),
                dict(upstream_pool_policy="legacy", upstream_pool_max_idle_ms=250)]
        for options in bad:
            with self.subTest(options=options), self.assertRaises(S.SourceError):
                limits(**options)

    def test_legacy_fresh_and_pool_skip_guard_without_new_fields(self):
        for keepalive in (False, True):
            with self.subTest(keepalive=keepalive):
                p = proxy(upstream_pool_policy="legacy", upstream_pool_max_idle_ms=0,
                          observe_upstream_phases=False, upstream_keepalive=keepalive)
                old = Connection()
                if keepalive: pool_entry(p, old)
                with mock.patch.object(S, "HTTPConnection", Connection), mock.patch.object(S.select, "select", side_effect=AssertionError("legacy inspected socket")), mock.patch.object(p, "_checkout_guarded_upstream", side_effect=AssertionError("legacy entered guard")):
                    p._handle(handler())
                self.assertIsNone(p.first_failure)
                for event in p.poll(128):
                    self.assertFalse(any(k.startswith("pool_") for k in (event.get("upstream_attempt") or {})))
                if keepalive:
                    self.assertEqual(len(old.calls), 1)
                    p._close_upstream(p.upstream_pool.get_nowait()["connection"])

    def test_real_healthy_reuse_preserves_original_bytes_and_phase_reset(self):
        received = []
        class Backend(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *_): pass
            def do_POST(self):
                received.append((self.rfile.read(int(self.headers["Content-Length"])), self.headers.get("X-Preserved")))
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")
        server = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        p = proxy()
        p.upstream = SimpleNamespace(hostname="127.0.0.1", port=server.server_address[1])
        try:
            bodies = [b'{"first": 1}', b'{"second": 2}']
            p._handle(handler(bodies[0]))
            first = p.poll(128)
            self.assertIsNone(p.first_failure)
            # Freeze only the measured idle age for determinism; no delay/sleep.
            entry = p.upstream_pool.get_nowait()
            entry["idle_since_monotonic_ns"] = time.monotonic_ns()
            p.upstream_pool.put_nowait(entry)
            p._handle(handler(bodies[1]))
            second = p.poll(128)
            self.assertIsNone(p.first_failure)
            self.assertEqual([x[0] for x in received], bodies)
            self.assertTrue(all(x[1] == "unchanged" for x in received))
            self.assertEqual(len(first), 3)
            self.assertEqual(len(second), 3)
            a, b = first[-1]["upstream_attempt"], second[-1]["upstream_attempt"]
            self.assertEqual((a["attempt"], b["attempt"]), (1, 1))
            self.assertEqual((a["connect_attempt_calls"], b["connect_attempt_calls"]), (1, 0))
            self.assertEqual(b["pool_checks"][0]["reason"], "eligible")
            self.assertEqual(b["pool_retired"], 0)
            self.assertEqual(a["connection_id"], b["connection_id"])
            self.assertNotIn("upstream_connect_start_monotonic_ns", second[-1]["timing"])
            self.assertEqual((p.upstream_new, p.upstream_reuse, p.upstream_attempts), (1, 1, 2))
        finally:
            while not p.upstream_pool.empty():
                p._close_upstream(p.upstream_pool.get_nowait()["connection"])
            server.shutdown()
            server.server_close()
            thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(p.upstream_closed, p.upstream_new)

    def test_retire_idle_entries_before_the_only_first_request(self):
        for reason in ("expired", "local_closed", "readable", "exceptional"):
            with self.subTest(reason=reason):
                p, old, fresh = proxy(), Connection(), Connection()
                if reason == "local_closed": old.sock = None
                pool_entry(p, old, idle_ns=1000000000 if reason == "expired" else 0)
                ready = ([old.sock], [], []) if reason == "readable" else ([], [], [old.sock]) if reason == "exceptional" else ([], [], [])
                with mock.patch.object(S.select, "select", return_value=ready) as inspect, mock.patch.object(S, "_ObservedHTTPConnection", return_value=fresh) as create:
                    p._handle(handler(b'{"unchanged": true}'))
                rows = p.poll(128)
                self.assertIsNone(p.first_failure)
                self.assertEqual(len(rows), 3)
                self.assertEqual(old.calls, [])
                self.assertEqual(old.closes, 1)
                self.assertEqual(len(fresh.calls), 1)
                self.assertEqual(fresh.calls[0][2], b'{"unchanged": true}')
                self.assertNotIn("Connection", fresh.calls[0][3])
                create.assert_called_once_with("127.0.0.1", 1, timeout=10)
                attempt = rows[-1]["upstream_attempt"]
                self.assertEqual((attempt["attempt"], attempt["pool_inspected"], attempt["pool_retired"]), (1, 1, 1))
                self.assertEqual(attempt["pool_checks"][0]["reason"], reason)
                self.assertTrue(attempt["pool_checks"][0]["retire_close_succeeded"])
                if inspect.called: self.assertEqual(inspect.call_args.args[-1], 0)
                self.assertEqual(p.upstream_pool_stats["retirement_reasons"], {reason: 1})
                p.paths["summary"] = mock.MagicMock()
                summary = p.close()
                self.assertEqual((p.upstream_new, p.upstream_reuse, p.upstream_closed, p.upstream_attempts), (2, 0, 2, 1))
                self.assertEqual(summary["upstream_pool_guard"]["retired_closed"], 1)
                self.assertEqual(summary["upstream_pool_guard"]["retire_close_errors"], 0)
                self.assertEqual(summary["upstream_retry_count"], 0)

    def test_inspection_or_retire_close_error_invalidates_without_request(self):
        for mode in ("inspect", "close", "both"):
            with self.subTest(mode=mode):
                p, old = proxy(), Connection()
                inspect_error = OSError("synthetic inspection failure")
                close_error = OSError("synthetic close failure")
                old.close = mock.Mock(side_effect=close_error if mode in ("close", "both") else None)
                pool_entry(p, old)
                with mock.patch.object(S.select, "select", side_effect=inspect_error if mode in ("inspect", "both") else None,
                                       return_value=([old.sock], [], [])), mock.patch.object(S, "_ObservedHTTPConnection", side_effect=AssertionError("replacement after failure")):
                    p._handle(handler())
                rows = p.poll(128)
                self.assertTrue(p.sealed and p.failure_event.is_set())
                self.assertEqual(old.calls, [])
                old.close.assert_called_once()
                self.assertEqual([r["kind"] for r in rows], ["native_request", "native_transport_closed"])
                self.assertEqual(rows[-1]["upstream_attempt"]["attempt"], 0)
                self.assertEqual(p.upstream_attempts, 0)
                self.assertIsNone(rows[-1]["response_event_id"])
                self.assertEqual(p.first_failure["phase"], "upstream_close" if mode == "close" else "upstream_pool_inspection")
                if mode == "both":
                    check = rows[-1]["upstream_attempt"]["pool_checks"][0]
                    self.assertEqual(check["error_type"], "OSError")
                    self.assertEqual(check["retire_close_error"]["detail"], str(close_error))

    def test_checkout_scan_is_bounded_even_if_pool_keeps_returning_entries(self):
        p = proxy()
        connection = Connection()
        entry = dict(connection=connection, connection_id="synthetic", idle_since_monotonic_ns=0)
        with mock.patch.object(p.upstream_pool, "get_nowait", return_value=entry) as get:
            attempt = {}
            self.assertIsNone(p._checkout_guarded_upstream(attempt))
        self.assertEqual(get.call_count, p.limits.max_inflight)
        self.assertEqual(len(attempt["pool_checks"]), p.limits.max_inflight)
        self.assertEqual(attempt["pool_retired"], p.limits.max_inflight)

    def test_concurrent_checkouts_exclusively_lease_different_connections(self):
        p = proxy()
        barrier = threading.Barrier(2, timeout=2)
        entries = [Connection(), Connection()]
        for i, connection in enumerate(entries):
            request = connection.request
            def held_request(*args, original=request, **kwargs):
                barrier.wait()
                original(*args, **kwargs)
            connection.request = held_request
            pool_entry(p, connection, name="owned-"+str(i))
        threads = [threading.Thread(target=p._handle, args=(handler(),), daemon=True) for _ in entries]
        with mock.patch.object(S.select, "select", return_value=([], [], [])), mock.patch.object(S, "_ObservedHTTPConnection", side_effect=AssertionError("healthy exclusive leases should not reconnect")):
            for thread in threads: thread.start()
            for thread in threads: thread.join(3)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertIsNone(p.first_failure)
        self.assertEqual([len(connection.calls) for connection in entries], [1, 1])
        self.assertEqual((p.upstream_new, p.upstream_reuse, p.upstream_attempts), (2, 2, 2))
        closed = [row for row in p.poll(128) if row["kind"] == "native_transport_closed"]
        self.assertEqual({row["upstream_attempt"]["connection_id"] for row in closed}, {"owned-0", "owned-1"})
        while not p.upstream_pool.empty(): p._close_upstream(p.upstream_pool.get_nowait()["connection"])
        self.assertEqual(p.upstream_closed, 2)

    def test_dispatched_connect_write_read_errors_still_invalidate_no_retry(self):
        for phase in ("connect", "write", "read"):
            with self.subTest(phase=phase):
                p = proxy()
                original = TimeoutError("synthetic " + phase)
                sock = mock.Mock()
                sock.sendall.side_effect = original if phase == "write" else None
                sock.makefile.side_effect = AssertionError("unexpected socket read")
                def connect(c):
                    if phase == "connect": raise original
                    c.sock = sock
                with mock.patch.object(HTTPConnection, "connect", connect), mock.patch.object(HTTPConnection, "getresponse", side_effect=original if phase == "read" else AssertionError("getresponse after connect/write error")) as response, mock.patch.object(p, "_fail", wraps=p._fail) as fail:
                    p._handle(handler())
                rows = p.poll(128)
                self.assertIs(fail.call_args_list[0].args[1], original)
                self.assertTrue(p.sealed and p.failure_event.is_set())
                self.assertEqual(p.upstream_attempts, 1)
                self.assertEqual((p.upstream_new, p.upstream_closed), (1, 1))
                self.assertEqual(rows[-1]["upstream_attempt"]["attempt"], 1)
                self.assertIsNone(rows[-1]["response_event_id"])
                self.assertEqual(len(rows), 2)
                self.assertEqual(response.call_count, 1 if phase == "read" else 0)
                refused = handler()
                p._handle(refused)
                refused.send_error.assert_called_once_with(503, "native capture sealed")
                self.assertEqual(p.upstream_attempts, 1)


if __name__ == "__main__":
    unittest.main()
