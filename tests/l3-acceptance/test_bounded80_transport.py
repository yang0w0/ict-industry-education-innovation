import copy
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import bounded80_transport as T
from client_control import BudgetAbort


def identities():
    return [dict(run_id="unit", arm=arm, phase=phase, stage_trace_index=i,
                 original_trace_i=None if phase == "source" else i,
                 intent_id=f"{phase}-{i}")
            for arm, phase, count in T.AdmissionGate.ORDER for i in range(1, count + 1)]


class GateTests(unittest.TestCase):
    def setUp(self):
        self.rows = identities()
        self.abort = BudgetAbort()
        self.events = []
        self.gate = T.AdmissionGate(self.rows, abort=self.abort, check=lambda: None,
                                   event=lambda event, **data: self.events.append((event, data)))

    def test_whole_plan_and_different_phase_identity(self):
        for row in self.rows:
            self.gate.begin(row)
            self.gate.forwarded(row)
            self.gate.finish(row, valid=True)
        self.assertEqual(80, len(self.gate.records))
        self.assertEqual([], self.gate.remaining())
        with self.assertRaises(T.ProbeError):
            self.gate.begin(self.rows[0])

    def test_duplicate_and_wrong_phase_rejected(self):
        self.gate.begin(self.rows[0])
        with self.assertRaises(T.ProbeError):
            self.gate.begin(self.rows[1])
        self.assertTrue(self.abort.event.is_set())
        first = copy.deepcopy(self.gate.first_failure)
        self.gate.seal("later")
        self.assertEqual(first, self.gate.first_failure)
        self.assertEqual(79, len(self.gate.remaining()))

    def test_no_other_arm_after_failure(self):
        self.gate.seal("first_error")
        for row in (self.rows[0], self.rows[38], self.rows[-1]):
            with self.assertRaises(T.ProbeError):
                self.gate.begin(row)
        self.assertEqual(0, self.gate.cursor)

    def test_bad_whole_plan_rejected_before_any_io(self):
        for rows in (self.rows[:-1], self.rows + self.rows[:1],
                     [self.rows[1], self.rows[0]] + self.rows[2:]):
            with self.assertRaises(T.ProbeError):
                T.AdmissionGate(rows, abort=self.abort, check=lambda: None, event=lambda *a, **k: None)
        rows = copy.deepcopy(self.rows)
        rows[2]["run_id"] = "another"
        with self.assertRaises(T.ProbeError):
            T.AdmissionGate(rows, abort=self.abort, check=lambda: None, event=lambda *a, **k: None)

    def test_budget_failure_seals_and_preserves_first_cause(self):
        def fail():
            raise OSError("incomplete inventory")
        self.gate.check = fail
        with self.assertRaises(OSError):
            self.gate.begin(self.rows[0])
        self.assertEqual("budget_gate_failed", self.gate.first_failure["reason"])
        self.assertEqual(0, self.gate.cursor)
        self.gate.seal("second")
        self.assertEqual("budget_gate_failed", self.abort.trigger["reason"])

    def test_stop_between_qualification_and_http_prevents_forward(self):
        self.gate.begin(self.rows[0])
        self.abort.request("storage", {})
        with self.assertRaises(T.ProbeError):
            self.gate.forwarded(self.rows[0])
        self.assertIsNone(self.gate.records[T.identity_key(self.rows[0])]["gateway_forward_started_monotonic_ns"])

    def test_journal_failure_still_seals_before_throw(self):
        def fail(*args, **kwargs):
            raise OSError("write failed")
        self.gate.event = fail
        with self.assertRaises(OSError):
            self.gate.seal("first")
        self.assertTrue(self.abort.event.is_set())
        self.assertEqual("first", self.gate.first_failure["reason"])


class EntityTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(prompt="frozen input")
        self.body = dict(model="mock", messages=[dict(role="user", content=self.row["prompt"])], stream=True, max_tokens=64,
                         stream_options=dict(include_usage=True))

    def materialize(self, body, policy="insert_zero_if_absent"):
        return T.materialize_request(T.canonical(body), self.row, model="mock", temperature_policy=policy)

    def test_declared_temperature_only_and_original_identity_preserved(self):
        raw, evidence = self.materialize(self.body)
        actual = json.loads(raw)
        self.assertEqual(0, actual.pop("temperature"))
        self.assertEqual(self.body, actual)
        self.assertTrue(evidence["changed"])
        self.assertNotEqual(evidence["original_sha256"], evidence["forwarded_sha256"])
        with self.assertRaises(T.ProbeError):
            self.materialize(self.body, "require_explicit_zero")

    def test_wrong_parameters_never_forwarded(self):
        for key, value in (("max_tokens", 65), ("max_tokens", True), ("stream", False),
                           ("temperature", True), ("temperature", .1), ("model", "other"),
                           ("stream_options", {}), ("top_p", .5)):
            body = copy.deepcopy(self.body)
            body[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(T.ProbeError):
                self.materialize(body)
        body = copy.deepcopy(self.body)
        body["messages"][-1]["content"] = "different"
        with self.assertRaises(T.ProbeError):
            self.materialize(body)

    def test_unfrozen_system_message_is_rejected(self):
        body = copy.deepcopy(self.body)
        body["messages"].insert(0, dict(role="system", content="unfrozen"))
        with self.assertRaises(T.ProbeError):
            self.materialize(body)

    def test_present_zero_bytes_are_preserved(self):
        self.body["temperature"] = 0.0
        raw = json.dumps(self.body, indent=2).encode()
        actual, evidence = T.materialize_request(raw, self.row, model="mock",
                                               temperature_policy="require_explicit_zero")
        self.assertEqual(raw, actual)
        self.assertFalse(evidence["changed"])

    def test_terminal_is_held_across_arbitrary_chunks(self):
        data = b'data: {"value":1}\r\n\r\ndata: [DONE]\r\n\r\n'
        for width in (1, 2, 7, 64):
            buffer = T.TerminalFrameBuffer()
            sent = b"".join(frame for i in range(0, len(data), width) for frame in buffer.feed(data[i:i+width]))
            self.assertNotIn(b"[DONE]", sent)
            self.assertEqual(data, sent + buffer.tail())
            self.assertTrue(buffer.terminal_seen)

    def test_trailing_frames_remain_held_for_strict_parser(self):
        buffer = T.TerminalFrameBuffer()
        prefix = b"data: x\n\n"
        trailing = b"data: [DONE]\n\ndata: illegal\n\n"
        self.assertEqual([prefix], buffer.feed(prefix + trailing))
        self.assertEqual(trailing, buffer.tail())

    def test_credentials_redacted_only_in_evidence(self):
        headers = [("Authorization", "secret"), ("Cookie", "session"), ("X-Cache-Layer", "L3")]
        self.assertEqual([["Authorization", "<redacted>"], ["Cookie", "<redacted>"],
                          ["X-Cache-Layer", "L3"]], T.public_headers(headers))
        self.assertEqual("secret", headers[0][1])


class IsolatedBackend:
    """Control test only: it is not the real Gateway, Mock or native source."""
    def __init__(self, mode):
        self.mode, self.seen, self.active = mode, [], 0
        self.started, self.release = threading.Event(), threading.Event()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                index = int(self.headers["X-Trace-Index"])
                owner.seen.append(dict(index=index, body=json.loads(raw),
                                       started_monotonic_ns=time.monotonic_ns()))
                owner.active += 1
                owner.started.set()
                if owner.mode == "noresponse":
                    try:
                        owner.release.wait(timeout=20)
                    finally:
                        owner.active -= 1
                        self.close_connection = True
                    return
                metadata = dict(id=f"control-fixture-{index}", object="chat.completion.chunk",
                                created=1700000000, model="mock")
                def frame(**extra):
                    return b"data: " + T.canonical(dict(metadata, **extra)) + b"\n\n"
                parts = [frame(choices=[dict(index=0, delta=dict(role="assistant", content="A"), finish_reason=None)]),
                         frame(choices=[dict(index=0, delta=dict(content="B"), finish_reason=None)]),
                         frame(choices=[dict(index=0, delta={}, finish_reason="stop")]),
                         frame(choices=[], usage=dict(prompt_tokens=1, completion_tokens=2, total_tokens=3)),
                         b"data: [DONE]\n\n"]
                if owner.mode == "invalid":
                    parts.pop()
                body = b"".join(parts)
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("X-Cache-Status", "DISABLED")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    if owner.mode == "slow" and index == 1:
                        time.sleep(1.3)
                    self.wfile.write(parts[0]); self.wfile.flush()
                    if owner.mode == "block":
                        owner.release.wait(timeout=14)
                    for part in parts[1:]:
                        self.wfile.write(part); self.wfile.flush()
                except OSError:
                    pass
                finally:
                    owner.active -= 1

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs=dict(poll_interval=.02))
        self.thread.start()
        self.port = self.server.server_address[1]

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()


@unittest.skipUnless(os.environ.get("BOUNDED80_CONTROL_BIN"), "explicit isolated backend window required")
class ControlledTransportTests(unittest.TestCase):
    def setUp(self):
        self.paths = {}
        for name, directory in (("BOUNDED80_ROOT", True), ("BOUNDED80_INPUTS", False),
                                ("BOUNDED80_TEST_EVIDENCE", True), ("BOUNDED80_CONTROL_BIN", False)):
            value = os.environ.get(name)
            if not value:
                self.skipTest(name + " is not configured; isolated transport not tested")
            path = Path(value)
            if not path.is_absolute() or not (path.is_dir() if directory else path.is_file()):
                raise ValueError(name + " must name an existing absolute " + ("directory" if directory else "file"))
            self.paths[name] = path.resolve()

    def exercise(self, mode):
        import bounded80 as B
        import bounded80_sources as A
        import semantic_perf as P
        import storage_diagnostic as D
        root = self.paths["BOUNDED80_ROOT"]
        D.owned_target(root, self.paths["BOUNDED80_TEST_EVIDENCE"])
        frozen = A.load_frozen_inputs(self.paths["BOUNDED80_INPUTS"], B.INPUT_SHA, run_id="bm80-control")
        self.tmp = tempfile.TemporaryDirectory(prefix=f"bm80-{mode}-", dir=root)
        scratch = Path(self.tmp.name)
        T.save_new(scratch / "fixture-owner.json", dict(mode=mode, fixture="isolated-control-backend"))
        folder = self.paths["BOUNDED80_TEST_EVIDENCE"] / mode
        folder.mkdir(exist_ok=False)
        out = folder / "diagnostic"
        out.mkdir()
        diag = D.Diagnostic(P, root, out,
                            dict(run_id="bm80-control", group=mode, compact_inventory=True,
                                 inventory_deltas=True, sample_interval_seconds=.25))
        gate = T.AdmissionGate([row["identity"] for row in frozen["rows"]],
                               abort=diag.abort, check=diag.check, event=diag.event)
        coordinator = B.PhaseCoordinator(frozen["rows"], diag=diag, gate=gate,
                                        read_native=lambda: (_ for _ in ()).throw(AssertionError("no native fixture")))
        backend = IsolatedBackend(mode)
        observations = folder / "requests"
        observations.mkdir()
        observer = T.StreamObserver(arm="A", port=0, upstream_port=backend.port,
            folder=observations, rows=frozen["rows"], gate=gate, parse=A.parse_complete_sse,
            before=coordinator.before, on_forward=coordinator.on_forward, validate=coordinator.validate,
            model="mock", temperature_policy="insert_zero_if_absent").start()
        phase = folder / "phase"
        phase.mkdir()
        rows = frozen["arms"]["A"]["warmup"]
        derived = A.derive_client_trace(rows)
        trace = folder / "trace.jsonl"
        trace.write_bytes(b"".join(T.canonical(row) + b"\n" for row in derived["rows"]))
        T.save_new(folder / "audit-mapping.json", derived["audit_mapping"])
        trigger = None
        if mode == "block":
            def stop():
                if backend.started.wait(timeout=5):
                    gate.seal("synthetic_budget_stop", dict(control_test=True), test_event=True)
            trigger = threading.Thread(target=stop)
            trigger.start()
        result, error = None, None
        diag.sample("initial", full=True)
        diag.start_monitor()
        try:
            result, _ = B.controlled_phase(diag=diag, gate=gate, coordinator=coordinator,
                observer=observer, rows=rows, folder=phase, trace=trace,
                binary=self.paths["BOUNDED80_CONTROL_BIN"], model="mock", key="isolated-fixture-only",
                env={key: os.environ[key] for key in ("TMPDIR", "TEMP", "TMP")})
        except T.ProbeError as exc:
            error = str(exc)
        finally:
            if trigger:
                trigger.join(timeout=2)
            backend.release.set()
            observer.close()
            backend.close()
            diag.finished.set()
            diag.monitor.join(timeout=10)
            diag.sample("final", full=True)
        raw_result = B.read_json(phase / "runner-result.json")
        evidence = dict(mode=mode, result=raw_result, raised=error,
            backend_requests=backend.seen, backend_active_after_close=backend.active,
            observer_failures=observer.first_failure, admitted=gate.cursor,
            first_failure=gate.first_failure, monitor_failure=diag.first_failure,
            observations=observer.observations,
            processes=[dict(label=label, pid=proc.pid, exited=proc.poll() is not None,
                            returncode=proc.returncode) for label, proc in diag.procs])
        # Raw control/inventory files stay at their original permanent paths.
        # Delete only the separately audited scratch after the monitor stops.
        D.owned_target(root, scratch)
        self.tmp.cleanup()
        T.save_new(folder / "case-result.json", evidence)
        self.assertIsNone(diag.first_failure)
        self.assertTrue(raw_result["control_accepted"], raw_result)
        self.assertFalse(raw_result["forced"])
        self.assertTrue(all(row["exited"] for row in evidence["processes"]))
        self.assertEqual(0, backend.active)
        self.assertTrue(all(row["body"]["temperature"] == 0 for row in backend.seen))
        return raw_result, backend, observer, error

    def test_current_client_normal_no_catchup(self):
        result, backend, observer, error = self.exercise("slow")
        self.assertIsNone(error)
        self.assertEqual("completed", result["outcome"])
        self.assertEqual(6, len(backend.seen))
        starts = [row["upstream_started_monotonic_ns"] for row in observer.observations]
        self.assertTrue(all(b - a >= 1000000000 for a, b in zip(starts, starts[1:])), starts)
        self.assertTrue(all(row["validation_complete"] and row["client_delivery_complete"] for row in observer.observations))
        self.assertTrue(all(row["terminal_hold_start_monotonic_ns"] is not None
                            and row["terminal_hold_end_monotonic_ns"] >= row["terminal_hold_start_monotonic_ns"]
                            for row in observer.observations))

    def test_current_client_invalid_sse_stops_all_later_upstream(self):
        result, backend, observer, error = self.exercise("invalid")
        self.assertIsNotNone(error)
        self.assertEqual(1, len(backend.seen))
        self.assertFalse(result["performance_valid"])
        self.assertFalse(observer.observations[0]["validation_complete"])

    def test_current_client_stop_and_real_drain10(self):
        result, backend, observer, error = self.exercise("block")
        self.assertIsNotNone(error)
        self.assertEqual(1, len(backend.seen))
        self.assertFalse(result["performance_valid"])
        self.assertTrue(result["client"]["drain_timed_out"])
        self.assertTrue(result["journal"][0]["trigger"]["test_event"])

    def test_current_client_noresponse_is_bounded_and_seals_forwarding(self):
        result, backend, observer, error = self.exercise("noresponse")
        self.assertIsNotNone(error)
        self.assertEqual(1, len(backend.seen))
        self.assertFalse(result["performance_valid"])
        self.assertTrue(any(row.get("failure_operation") == "read_upstream_headers" for row in observer.observations))

    def test_current_client_repeated_stop_preserves_boundary(self):
        import bounded80 as B
        original = B.ControlledClient
        calls = []
        class RepeatedStopClient(original):
            def __init__(self, *args, **kwargs):
                def repeat(ack):
                    calls.append(ack["control"]["granted_at_stop"])
                    self.send("stop", "later_duplicate_reason")
                super().__init__(*args, on_ack=repeat, **kwargs)
        with patch.object(B, "ControlledClient", RepeatedStopClient):
            result, backend, observer, error = self.exercise("block")
        self.assertEqual([1], calls)
        self.assertEqual(1, len(backend.seen))
        self.assertEqual(0, result["client"]["granted_after_stop"])
        self.assertTrue(result["client"]["drain_timed_out"])


if __name__ == "__main__":
    unittest.main()
