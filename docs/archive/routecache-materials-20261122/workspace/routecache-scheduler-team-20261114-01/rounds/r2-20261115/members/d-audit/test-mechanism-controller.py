"""Pure file/parser/fault-injection tests. No real processes, sockets or HTTP."""

import base64
import contextlib
import ctypes
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import mechanism_controller as ctl
import mechanism_windows as win


def packets(events):
    data = "".join("data: " + (event if isinstance(event, str) else json.dumps(event)) + "\r\n\r\n" for event in events)
    return [{"perf_ns": i, "base64": base64.b64encode(line).decode()} for i, line in enumerate(data.encode().splitlines(keepends=True))]


def valid_events():
    return [{"choices": [{"index": 0, "delta": {"content": "针对「固定问题」的回答：示例"}, "finish_reason": "stop"}]},
            {"choices": [], "usage": {"completion_tokens": 128}, "mock_diagnostic": {"contract": "mock_decode_v1", "generation_complete": True, "decode_wall_ms": 1280, "output_work_units": 128, "output_work_unit": "mock_output_work_unit"}}, "[DONE]"]


class ControllerPureTests(unittest.TestCase):
    def test_default_command_has_no_runtime_path(self):
        with patch.object(ctl.sys, "argv", ["mechanism_controller.py"]), patch.object(ctl, "OwnedJob") as job, patch.object(ctl, "port_state") as ports, patch.object(ctl.http.client, "HTTPConnection") as http, contextlib.redirect_stdout(io.StringIO()) as out:
            ctl.main()
        self.assertIn("PLAN_ONLY", out.getvalue())
        job.assert_not_called()
        ports.assert_not_called()
        http.assert_not_called()

    def test_ticket_full_owner_hash_and_window_binding(self):
        now = datetime.now(timezone.utc)
        output = (ctl.HERE / "mechanism-runs" / "not-created-test").resolve()
        bindings = {"script": {"sha256": "test"}}
        ticket = {"controller_thread": ctl.CONTROLLER, "round": "R2-20261115", "status": "ACTIVE", "owner_thread": "owner",
                  "action": "R2_Q_TIMING_FIXTURE", "max_wall_seconds": 180, "exclusive_host_window": True, "valid_from": (now - timedelta(seconds=1)).isoformat(),
                  "valid_until": (now + timedelta(seconds=181)).isoformat(), "output_root": str(output), "bindings": bindings}
        ctl.verify_ticket(ticket, "owner", output, now, bindings)
        for changed in ({"owner_thread": "other"}, {"status": "OLD"}, {"round": "R1"}, {"bindings": {}}, {"valid_until": (now + timedelta(seconds=179)).isoformat()}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                ctl.verify_ticket({**ticket, **changed}, "owner", output, now, bindings)

    def test_frozen_32_payloads_preserve_original_messages(self):
        root = ctl.HERE.parent.parent / "inputs"
        prefix = ctl.get_prefix(root / "inputs.jsonl", root / "labels.jsonl")
        self.assertEqual([row["sequence"] for row in prefix], list(range(32)))
        self.assertTrue(all(row["payload"]["max_tokens"] == 128 for row in prefix))
        self.assertEqual(ctl.sha(root / "inputs.jsonl"), ctl.INPUT_SHA)
        self.assertEqual(ctl.sha(root / "labels.jsonl"), ctl.LABEL_SHA)

    def test_event_count_does_not_replace_N_denominator(self):
        facts = ctl.parse_sse(packets(valid_events()))
        self.assertEqual(facts["content_events"], 1)
        self.assertEqual(facts["units"], 128)
        self.assertFalse(facts["parse_errors"])
        target = ctl.wire_target(facts, True)
        self.assertTrue(target["valid"])
        self.assertEqual(target["DMS"], 10)

    def test_incomplete_or_nonfinite_wire_stays_invalid(self):
        self.assertFalse(ctl.wire_target(ctl.parse_sse(packets(valid_events()[:-1])), True)["valid"])
        for value in (0, -1, True, float("nan"), float("inf"), "1280"):
            events = valid_events()
            events[1]["mock_diagnostic"]["decode_wall_ms"] = value
            self.assertFalse(ctl.wire_target(ctl.parse_sse(packets(events)), True)["valid"])

    def test_conflicts_and_data_after_done_fail_closed(self):
        for event in ('{"usage":{"completion_tokens":128},"Usage":{"completion_tokens":1}}', '{"mock_diagnostic":{"decode_wall_ms":1,"\\u0064ecode_wall_ms":2}}'):
            self.assertTrue(ctl.parse_sse(packets([event]))["parse_errors"])
        self.assertTrue(ctl.parse_sse(packets(valid_events() + [{"usage": {"completion_tokens": 128}}]))["parse_errors"])

    def test_explicit_null_is_presence_not_absence(self):
        events = valid_events()
        events[1]["mock_diagnostic"] = None
        facts = ctl.parse_sse(packets(events))
        self.assertEqual(facts["diagnostic_events"], 1)
        self.assertFalse(ctl.wire_target(facts, True)["valid"])

    def test_timestamped_logs_join_actual_RID_and_keep_unknown(self):
        with tempfile.TemporaryDirectory(prefix="pure-lineage-", dir=ctl.HERE) as name:
            folder = Path(name).resolve()
            self.assertTrue(folder.is_relative_to(ctl.HERE))
            stage = {"event": "mock_request_stages", "request_id": "actual", "status": "completed", "output_unit": "mock_output_work_unit", "output_work_units": 128, "decode_wall_ms": 1280}
            (folder / "mock-1.log").write_text("2026/11/15 00:00:00 " + json.dumps(stage) + "\n", encoding="utf-8")
            (folder / "gateway.log").write_text(json.dumps({"request_id": "actual", "service_curve_tpot_valid": True, "service_curve_tpot_unit": "ms/mock_output_work_unit", "gateway_dispatch_attempts_elapsed_ms": [0.1]}) + "\n", encoding="utf-8")
            records = [{"state": "COMPLETE", "sequence": 0, "headers": {"x-request-id": "actual"}, "Do_calls_client": 1, "wire_target": {"valid": True}}]
            audit = ctl.audit_lineage(folder, records)
            self.assertFalse(audit["issues"])
            self.assertEqual(audit["rows"][0]["gateway_exact_Do_n"], "UNKNOWN_NOT_EXPOSED")
            self.assertIn("UNKNOWN", audit["rows"][0]["accepted_training"])
            with (folder / "mock-1.log").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({**stage, "request_id": "hidden-extra"}) + "\n")
            self.assertIn("unexpected_unplanned_origin_or_stage_count", ctl.audit_lineage(folder, records)["issues"])

    def test_artifact_failure_stops_dispatch_without_retry(self):
        args = SimpleNamespace(output=ctl.HERE / "unused-test-output", key_env="UNUSED")
        runner = ctl.Runner(args, {}, {}, [{"sequence": i, "session_id": str(i)} for i in range(32)], "test-only")
        runner.fixture = Mock(side_effect=OSError("simulated artifact write failure"))
        with self.assertRaises(RuntimeError):
            runner.fixture_group("Q_TIMING_OFF", ctl.HERE)
        self.assertTrue(runner.stop.is_set())
        self.assertLessEqual(runner.fixture.call_count, 8)
        self.assertTrue(runner.errors)

    def test_every_force_path_is_an_overall_cleanup_failure(self):
        clean = {"job_handle_closed": True, "before_close": {"active_processes": 0}, "job_forced": False,
                 "processes": [{"forced": False, "exit_code": 0}], "signals": [],
                 "ports": {str(port): "FREE_AT_CHECK" for port in ctl.PORTS}}
        self.assertFalse(ctl.cleanup_failed(clean))
        for changed in ({"processes": [{"forced": True, "exit_code": 0}]}, {"job_forced": True},
                        {"after_job_force": {"active_processes": 0}}, {"signals": [{"helper_forced": True}]},
                        {"job_handle_closed": False}, {"processes": [{"forced": False, "exit_code": None}]},
                        {"before_close": {"active_processes": 1}}, {"ports": {}}):
            with self.subTest(changed=changed):
                self.assertTrue(ctl.cleanup_failed({**clean, **changed}))

    @unittest.skipUnless(os.name == "nt" and ctypes.sizeof(ctypes.c_void_p) == 8, "Windows64 ABI check only")
    def test_windows_struct_sizes_without_native_calls(self):
        self.assertEqual(ctypes.sizeof(win.STARTUPINFO), 104)
        self.assertEqual(ctypes.sizeof(win.PROCESSINFO), 24)
        self.assertEqual(ctypes.sizeof(win.EXTENDEDLIMIT), 144)
        self.assertEqual(ctypes.sizeof(win.ACCOUNTING), 48)


class FakeFunction:
    def __init__(self, function):
        self.function = function

    def __call__(self, *args):
        return self.function(*args)


class SuspendedOwnershipTests(unittest.TestCase):
    def test_failed_job_assignment_never_resumes_unowned_child(self):
        state = {"live": True, "resume": 0, "terminated": 0}
        functions = {}

        def create(*args):
            info = args[-1]._obj
            info.hProcess, info.hThread, info.dwProcessId = 100, 101, 200
            return 1

        def times(handle, created, *unused):
            created._obj.dwLowDateTime = 123
            return 1

        def terminate(*unused):
            state["live"] = False
            state["terminated"] += 1
            return 1

        functions.update(CreateJobObjectW=lambda *a: 99, SetInformationJobObject=lambda *a: 1,
                         CreateProcessW=create, SetHandleInformation=lambda *a: 1, GetProcessTimes=times,
                         AssignProcessToJobObject=lambda *a: 0, ResumeThread=lambda *a: state.update(resume=state["resume"] + 1) or 1,
                         WaitForSingleObject=lambda *a: 258 if state["live"] else 0, GetExitCodeProcess=lambda *a: 1,
                         TerminateProcess=terminate, CloseHandle=lambda *a: 1)
        fake = SimpleNamespace(**{name: FakeFunction(fn) for name, fn in functions.items()})
        for name in ("QueryInformationJobObject", "IsProcessInJob", "TerminateJobObject"):
            setattr(fake, name, FakeFunction(lambda *a: 1))
        with tempfile.TemporaryDirectory(prefix="pure-owned-", dir=ctl.HERE) as name:
            folder = Path(name).resolve()
            self.assertTrue(folder.is_relative_to(ctl.HERE))
            with patch.object(win.C, "WinDLL", return_value=fake):
                job = win.OwnedJob()
                with self.assertRaises(OSError):
                    job.start("fake", ["not-executed.exe"], folder, {})
            self.assertEqual(state["resume"], 0)
            self.assertEqual(state["terminated"], 1)
            for process in job.processes:
                process.log.close()


if __name__ == "__main__":
    unittest.main()
