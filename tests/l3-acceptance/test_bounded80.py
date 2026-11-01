import copy
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, create_autospec, patch

import bounded80 as B
import bounded80_sources as A
import bounded80_transport as T
from client_control import BudgetAbort
import storage_diagnostic as D


def inputs():
    """Synthetic identities for pure lifecycle tests, never frozen-run evidence."""
    arms = {arm: {phase: [] for phase in ("source", "warmup", "formal")} for arm in ("A", "C")}
    rows = []
    for arm, phase, count in T.AdmissionGate.ORDER:
        for i in range(1, count + 1):
            kind = "source_capture" if phase == "source" else ("novel" if i % 2 else "semantic_rewrite")
            intent = f"unit-{phase}-{i}"
            original = None if phase == "source" else i + (6 if phase == "formal" else 0)
            row = dict(i=i, at_ms=(i - 1) * 1000, phase=phase, original_trace_i=original,
                original_max_tokens=None if phase == "source" else 512, prompt=intent, intent_id=intent,
                kind=kind, label="native_source" if phase == "source" else
                    ("reuse_allowed" if kind == "semantic_rewrite" else "reuse_forbidden"),
                expected_answer_id="ans-" + intent, expected_l3_hit=kind == "semantic_rewrite",
                warmup=phase == "warmup", max_tokens=64, stream=True, request_parameters=dict(A.PARAMETERS),
                identity=dict(run_id="unit-bm80", arm=arm, phase=phase, stage_trace_index=i,
                              original_trace_i=original, intent_id=intent))
            arms[arm][phase].append(row)
            rows.append(row)
    return dict(schema="synthetic_bounded80_unit_fixture", arms=arms, rows=rows)


def external_path(name, *, directory=False):
    value = os.environ.get(name)
    if not value:
        raise unittest.SkipTest(name + " is not configured; external evidence not tested")
    path = Path(value)
    if not path.is_absolute() or not (path.is_dir() if directory else path.is_file()):
        raise ValueError(name + " must name an existing absolute " + ("directory" if directory else "file"))
    return path.resolve()


def parsed_output():
    metadata = dict(id="unit-output", object="chat.completion.chunk", created=1700000000, model="mock")
    frames = [dict(choices=[dict(index=0, delta=dict(role="assistant", content="AB"), finish_reason=None)]),
              dict(choices=[dict(index=0, delta={}, finish_reason="stop")]),
              dict(choices=[], usage=dict(prompt_tokens=1, completion_tokens=2, total_tokens=3))]
    raw = b"".join(b"data: " + T.canonical(dict(metadata, **frame)) + b"\n\n" for frame in frames) + b"data: [DONE]\n\n"
    return A.parse_complete_sse(raw)


class TemporaryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="bm80-pure-")
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)


class CoordinatorTests(TemporaryTest):
    def setUp(self):
        super().setUp()
        self.frozen = inputs()
        self.events = []
        self.diag = SimpleNamespace(event=lambda event, **data: self.events.append((event, data)),
                                    check=lambda: None, abort=BudgetAbort())
        self.coordinator = B.PhaseCoordinator(self.frozen["rows"], diag=self.diag, gate=None,
            read_native=lambda: (_ for _ in ()).throw(AssertionError("no native fixture")))

    def validate_one(self, phase):
        rows = self.frozen["arms"]["A"][phase]
        path = self.folder / (phase + ".jsonl")
        self.coordinator.begin_phase(rows, path)
        self.coordinator.ready.set()
        row = rows[0]
        start = time.monotonic_ns()
        observation = dict(upstream_started_monotonic_ns=start,
                           upstream_complete_monotonic_ns=time.monotonic_ns())
        self.coordinator.on_forward(row, observation)
        decision = self.coordinator.validate(row, parsed_output(), {"X-Cache-Status": "DISABLED"}, observation)
        self.assertTrue(decision["valid"])
        self.assertFalse(decision["reused"])
        return row, path

    def terminal(self, row):
        return dict(run_id="same-overall-client-run", trace_index=row["i"], dispatch_granted=True,
                    terminal_class="success", complete=True, output_valid=True, failed=False, status=200)

    def test_done_validation_does_not_commit_before_client_live(self):
        row, path = self.validate_one("warmup")
        self.assertEqual({}, self.coordinator.ledger.completed)
        with self.assertRaises(T.ProbeError):
            self.coordinator.sync(timeout=0)
        self.assertEqual({}, self.coordinator.ledger.completed)
        path.write_bytes(T.canonical(self.terminal(row)) + b"\n")
        self.coordinator.sync(timeout=0)
        self.assertEqual(1, len(self.coordinator.ledger.completed))

    def test_two_phase_same_local_i_and_client_run_stay_distinct(self):
        for phase in ("warmup", "formal"):
            row, path = self.validate_one(phase)
            path.write_bytes(T.canonical(self.terminal(row)) + b"\n")
            self.coordinator.sync(timeout=0)
        self.assertEqual(2, len(self.coordinator.committed))
        self.assertEqual(2, len(self.coordinator.ledger.completed))

    def test_failed_or_partial_live_never_becomes_source_producer(self):
        row, path = self.validate_one("warmup")
        terminal = self.terminal(row)
        terminal["output_valid"] = False
        path.write_bytes(T.canonical(terminal) + b"\n")
        with self.assertRaises(T.ProbeError):
            self.coordinator.sync(timeout=0)
        self.assertEqual({}, self.coordinator.ledger.completed)
        path.write_bytes(T.canonical(self.terminal(row)))
        with self.assertRaises(T.ProbeError):
            self.coordinator.sync(timeout=0)
        self.assertEqual({}, self.coordinator.ledger.completed)


class LifecycleTests(TemporaryTest):
    def test_qdrant_ready_and_failed_start_disarm_exact_original_handle(self):
        proc = object()
        for failed in (False, True):
            diag = create_autospec(D.Diagnostic, instance=True)
            diag.lock = threading.RLock()
            def start():
                if failed:
                    raise OSError("ready failed")
            stack = SimpleNamespace(_start_qdrant=start, group=SimpleNamespace(_procs=[("qdrant", proc)]))
            if failed:
                with self.assertRaises(OSError):
                    B.start_qdrant_owned(diag, stack)
                diag.event.assert_not_called()
            else:
                B.start_qdrant_owned(diag, stack)
                diag.event.assert_called_once()
            diag.disarm_qdrant_startup.assert_called_once_with(proc)

    def diag(self, *, sample_error=False):
        order = []
        diag = SimpleNamespace(out=self.folder, procs=[], owner={}, lock=threading.RLock(),
            first_failure=None, abort=BudgetAbort(), maximum=None, maximum_allocated=None,
            sample_times=[], process_instances={}, finished=threading.Event())
        def fail(reason, detail):
            if diag.first_failure is None:
                diag.first_failure = dict(reason=reason, detail=detail)
                diag.abort.request(reason, detail)
        diag.fail = fail
        diag.event = lambda event, **data: order.append(event)
        def sample(stage, **kwargs):
            order.append(stage)
            if sample_error:
                raise OSError("scan failed")
        diag.sample = sample
        diag.assert_cleanup_safe = lambda: order.append("exit_proof")
        diag.save = lambda path, value: Path(path).write_bytes(T.canonical(value))
        diag.monitor = SimpleNamespace(join=lambda **kwargs: order.append("monitor_join"), is_alive=lambda: False)
        return diag, order

    def test_cleanup_after_critical_evidence_monitor_join_and_exit(self):
        diag, order = self.diag()
        group = SimpleNamespace(stop=lambda: order.append("service_stop"))
        observer = SimpleNamespace(close=lambda: order.append("observer_close"))
        def persist():
            order.append("ledger_readback")
            return dict(complete=True)
        with patch.object(B.D, "cleanup_owned", side_effect=lambda *args: order.append("cleanup") or {}) as cleanup:
            B.close_owned(diag, group, [observer], success=True, persist=persist)
        self.assertEqual(["service_stop", "observer_close", "exit_proof", "ledger_readback",
                          "all_instances_exited_precleanup", "monitor_join", "cleanup"], order)
        cleanup.assert_called_once()

    def test_critical_write_failure_retains_database(self):
        diag, order = self.diag()
        with patch.object(B.D, "cleanup_owned") as cleanup:
            result = B.close_owned(diag, SimpleNamespace(stop=lambda: None), [], success=True,
                                   persist=lambda: dict(complete=False))
        self.assertIsNone(result)
        cleanup.assert_not_called()
        self.assertTrue(diag.finished.is_set())

    def test_precleanup_scan_failure_still_joins_monitor_and_refuses_cleanup(self):
        diag, order = self.diag(sample_error=True)
        with patch.object(B.D, "cleanup_owned") as cleanup, self.assertRaises(OSError):
            B.close_owned(diag, SimpleNamespace(stop=lambda: None), [], success=True,
                          persist=lambda: dict(complete=True))
        cleanup.assert_not_called()
        self.assertEqual("monitor_join", order[-1])

    def test_one_stop_failure_does_not_skip_other_owned_instances(self):
        diag, order = self.diag()
        processes = [(str(i), SimpleNamespace(poll=lambda: None)) for i in range(3)]
        def stop(proc, label):
            order.append(label)
            if label == "2":
                raise OSError("stop failed")
        diag.stop = stop
        group = object.__new__(B.RegisteredGroup)
        group.diag, group._procs = diag, processes
        with self.assertRaises(T.ProbeError):
            group.stop()
        self.assertEqual(["2", "1", "0"], order)

    def test_final_scan_failure_does_not_skip_source_or_all80_ledger(self):
        diag, order = self.diag(sample_error=True)
        coordinator = SimpleNamespace(ledger=SimpleNamespace(export=lambda: {"versions": {}}), committed=set())
        gate = SimpleNamespace(first_failure=None, cursor=0)
        result = B.final_evidence(diag, gate, coordinator, inputs(), [],
            dict(admitted=False), error={"cause": "first"}, completed=[], cleanup=None)
        self.assertFalse(result["admitted"])
        self.assertTrue((self.folder / "source-ledger.json").exists())
        self.assertEqual(80, len(B.read_json(self.folder / "terminal-ledger.json")["items"]))

    def test_source_write_failure_still_attempts_all80_and_preserves_first_cause(self):
        diag, order = self.diag()
        diag.fail("original", {})
        coordinator = SimpleNamespace(ledger=SimpleNamespace(export=lambda: {"versions": {}}))
        original = B.save_new
        def fail_source(path, value):
            if Path(path).name == "source-ledger.json":
                raise OSError("source write failed")
            return original(path, value)
        with patch.object(B, "save_new", side_effect=fail_source):
            result = B.persist_ledgers(diag, coordinator, inputs(), [])
        self.assertFalse(result["complete"])
        self.assertEqual("original", diag.first_failure["reason"])
        self.assertEqual(80, len(B.read_json(self.folder / "terminal-ledger.json")["items"]))

    def test_observer_close_manifest_survives_event_writer_failure(self):
        gate = SimpleNamespace(event=Mock(side_effect=OSError("journal close failed")))
        observer = T.StreamObserver(arm="A", port=0, upstream_port=12345, folder=self.folder,
            rows=[], gate=gate, parse=lambda x: None, before=lambda *a: None,
            on_forward=lambda *a: None, validate=lambda *a: None, model="mock", temperature_policy="require_explicit_zero")
        with self.assertRaises(OSError):
            observer.close()
        self.assertTrue((self.folder / "observer-close.json").exists())


class ProtocolTests(TemporaryTest):
    def test_control_cli_exact_limits_and_no_unpublished_temperature_flag(self):
        cmd = B.client_command(Path("loadgen.exe"), "http://127.0.0.1:1234", Path("trace"), Path("out"),
                               label="phase", model="mock", key="secret")
        self.assertEqual("1", cmd[cmd.index("-concurrency") + 1])
        self.assertEqual("10s", cmd[cmd.index("-drain") + 1])
        self.assertNotIn("-temperature", cmd)
        self.assertIn("-control-stdin", cmd)

    def test_fixed_overbudget_wrong_cap_fixture_or_parameters_rejected_before_assets(self):
        proposal = dict(schema="bounded80_plan_v1", run_id="bm80", **B.FIXED,
                        sample_interval_seconds=.25, hard_limit_bytes=D.HARD_LIMIT,
                        early_stop_bytes=D.EARLY_STOP, finish_reserve_bytes=67108864,
                        ordinary_performance_enabled=False, temperature_policy="require_explicit_zero")
        plan = self.folder / "plan.json"
        plan.write_text(json.dumps(proposal), encoding="utf-8")
        for key, value in (("business_chat_cap", 81), ("native_fixture_cap", 1), ("max_inflight", 2),
                           ("temperature", 1), ("temperature", False), ("stream", False),
                           ("interval_ms", 999), ("max_tokens", 512), ("hard_limit_bytes", 1073741825)):
            modified = copy.deepcopy(proposal); modified[key] = value
            with patch.object(B, "ROOT", self.folder), patch.object(B, "read_json", return_value=modified), \
                    patch.object(B, "checked_reference") as assets:
                message = "budget" if key == "hard_limit_bytes" else "frozen parameter changed"
                with self.assertRaisesRegex(T.ProbeError, message):
                    B.validate_plan(plan)
                assets.assert_not_called()

    def test_undeclared_health_chat_is_rejected_without_http(self):
        original = SimpleNamespace(get=Mock(), post=Mock())
        diag = SimpleNamespace(check=lambda: None, event=Mock())
        observer = B.PreparationHTTP(original, diag, {"owned": 1234})
        for url in ("http://example.com/health", "http://127.0.0.1:1234/v1/chat/completions"):
            with self.assertRaises(T.ProbeError):
                observer.get(url)
        original.get.assert_not_called()
        original.post.assert_not_called()


class PathTests(TemporaryTest):
    def test_root_missing_relative_file_and_missing_directory_are_rejected(self):
        with patch.object(B, "ROOT", None), patch.dict(os.environ, {}, clear=True):
            for value in (None, "relative-root", self.folder / "missing"):
                with self.assertRaises(T.ProbeError):
                    B.configure_root(value)
            path = self.folder / "file"
            path.touch()
            with self.assertRaises(T.ProbeError):
                B.configure_root(path)

    def test_explicit_root_precedes_environment_and_environment_is_lazy(self):
        other = self.folder / "other"
        other.mkdir()
        with patch.object(B, "ROOT", None), patch.dict(os.environ, BOUNDED80_ROOT=str(other)):
            self.assertIsNone(B.ROOT)
            self.assertEqual(self.folder.resolve(), B.configure_root(self.folder))
            self.assertEqual(other.resolve(), B.configure_root())

    def test_plan_requires_absolute_existing_file(self):
        with patch.object(B, "ROOT", self.folder):
            for path in ("relative-plan.json", self.folder / "missing.json", self.folder):
                with self.assertRaisesRegex(T.ProbeError, "existing absolute file"):
                    B.validate_plan(path)


class ExternalEvidenceTests(unittest.TestCase):
    def test_original_frozen_input_identity(self):
        frozen = A.load_frozen_inputs(external_path("BOUNDED80_INPUTS"), B.INPUT_SHA, run_id="unit-bm80")
        self.assertEqual(80, len(frozen["rows"]))
        self.assertEqual(B.INPUT_SHA, frozen["input_sha256"])

    def test_external_plan_rejects_changed_cap_before_assets(self):
        root = external_path("BOUNDED80_ROOT", directory=True)
        plan = external_path("BOUNDED80_PLAN")
        proposal = B.read_json(plan)
        proposal["business_chat_cap"] = 81
        with patch.object(B, "ROOT", root), patch.object(B, "read_json", return_value=proposal), \
                patch.object(B, "checked_reference") as assets:
            with self.assertRaisesRegex(T.ProbeError, "frozen parameter changed"):
                B.validate_plan(plan)
            assets.assert_not_called()


class CallerFailureTests(TemporaryTest):
    def test_missing_closed_csv_seals_before_a_later_phase(self):
        self.exercise(dict(outcome="completed", control_accepted=True, forced=False), FileNotFoundError)

    def test_rejected_output_close_report_seals_before_a_later_phase(self):
        self.exercise(dict(outcome="control_failed", control_accepted=False, forced=False,
                           errors=["outputs_flushed=false"]), T.ProbeError)

    def exercise(self, result, error):
        rows = inputs()["arms"]["A"]["warmup"]
        full = inputs()["rows"]
        abort = BudgetAbort()
        gate = T.AdmissionGate([row["identity"] for row in full], abort=abort, check=lambda: None,
                               event=lambda *a, **k: None)
        diag = SimpleNamespace(abort=abort, event=lambda *a, **k: None,
                               register_process=lambda *a: dict(creation_filetime=111))
        coordinator = SimpleNamespace(begin_phase=lambda *a: None, ready=threading.Event(), sync=lambda: None)
        observer = SimpleNamespace(port=12345, set_phase=lambda *a, **k: None)
        client = SimpleNamespace(proc=SimpleNamespace(poll=lambda: 4), wait=lambda *a, **k: result)
        with patch.object(B, "ControlledClient", return_value=client), self.assertRaises(error):
            B.controlled_phase(diag=diag, gate=gate, coordinator=coordinator, observer=observer,
                rows=rows, folder=self.folder, trace=self.folder / "trace.jsonl", binary=Path("loadgen.exe"),
                model="mock", key="unit-only", env={})
        self.assertTrue(abort.event.is_set())
        with self.assertRaises(T.ProbeError):
            gate.begin(full[38]["identity"])


if __name__ == "__main__":
    unittest.main()
