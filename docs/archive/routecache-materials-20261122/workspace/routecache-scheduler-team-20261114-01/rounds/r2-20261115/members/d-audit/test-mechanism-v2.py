"""Only pure/mocked v2 helper checks; no processes, sockets, consoles or HTTP."""

import contextlib
import hashlib
import io
import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import mechanism_controller_v2 as ctl
import mechanism_windows_v2 as win


class Function:
    def __init__(self, call):
        self.call = call

    def __call__(self, *args):
        return self.call(*args)


def simulate(fail=None, error=5, created=123, wait=258):
    state = {"error": 0, "calls": [], "attached": True}

    def invoke(name, *args):
        state["calls"].append(name)
        if name == fail:
            state["error"] = error
            return 0
        if name == "GetProcessTimes":
            args[1]._obj.dwLowDateTime = created
        elif name == "WaitForSingleObject":
            return wait
        elif name == "GetProcessId":
            return 200
        elif name == "FreeConsole":
            state["attached"] = False
        elif name == "AttachConsole":
            if state["attached"]:
                state["error"] = 5
                return 0
            state["attached"] = True
        return 1

    names = ("GetProcessId", "GetProcessTimes", "WaitForSingleObject", "FreeConsole", "AttachConsole", "SetConsoleCtrlHandler", "GenerateConsoleCtrlEvent")
    kernel = SimpleNamespace(**{name: Function(lambda *args, name=name: invoke(name, *args)) for name in names})
    namespace = {"__name__": "pure_signal_test"}
    exec(compile(win.SIGNAL_HELPER, "<sealed-v2-helper>", "exec"), namespace)
    with patch.object(win.C, "WinDLL", return_value=kernel), patch.object(win.C, "set_last_error", side_effect=lambda value: state.update(error=value)), patch.object(win.C, "get_last_error", side_effect=lambda: state["error"]), patch.object(sys, "argv", ["owned-helper", "100", "123"]), patch("time.sleep"), contextlib.redirect_stdout(io.StringIO()) as out:
        code = namespace["main"]()
    return code, [json.loads(line) for line in out.getvalue().splitlines()], state, kernel


class HelperV2PureTests(unittest.TestCase):
    def test_already_attached_helper_is_detached_before_attach(self):
        code, rows, state, kernel = simulate()
        self.assertEqual(code, 0)
        self.assertLess(state["calls"].index("FreeConsole"), state["calls"].index("AttachConsole"))
        self.assertEqual(state["calls"].count("AttachConsole"), 1)
        self.assertEqual(state["calls"].count("GenerateConsoleCtrlEvent"), 1)
        self.assertEqual(state["calls"].count("FreeConsole"), 2)
        self.assertTrue(all(row["winerror"] == 0 for row in rows))
        self.assertEqual(rows[0]["original_handle"], 100)
        self.assertEqual(rows[0]["actual_creation"], 123)
        for name in vars(kernel):
            self.assertIsNotNone(getattr(kernel, name).restype)
            self.assertIsInstance(getattr(kernel, name).argtypes, list)

    def test_attach_failure_records_actual_error_without_guessing(self):
        for error in (5, 6, 87):
            with self.subTest(error=error):
                code, rows, state, _ = simulate("AttachConsole", error)
                self.assertEqual(code, 4)
                self.assertEqual(rows[-1]["stage"], "AttachConsole")
                self.assertEqual(rows[-1]["winerror"], error)
                self.assertNotIn("GenerateConsoleCtrlEvent", state["calls"])

    def test_free_before_failure_is_not_retried(self):
        code, rows, state, _ = simulate("FreeConsole", 87)
        self.assertEqual(code, 7)
        self.assertEqual(rows[-1]["stage"], "FreeConsole_before_attach")
        self.assertEqual(rows[-1]["winerror"], 87)
        self.assertNotIn("AttachConsole", state["calls"])

    def test_foreign_or_exited_original_handle_never_signals(self):
        for options in ({"created": 124}, {"wait": 0}):
            with self.subTest(options=options):
                code, rows, state, _ = simulate(**options)
                self.assertEqual(code, 3)
                self.assertFalse(rows[-1]["ok"])
                self.assertNotIn("FreeConsole", state["calls"])
                self.assertNotIn("AttachConsole", state["calls"])

    def test_times_and_process_id_errors_are_distinct_logged_branches(self):
        for name, code in (("GetProcessTimes", 2), ("GetProcessId", 4)):
            with self.subTest(name=name):
                actual, rows, state, _ = simulate(name, 6)
                self.assertEqual(actual, code)
                self.assertEqual(rows[-1]["stage"], name)
                self.assertEqual(rows[-1]["winerror"], 6)
                self.assertNotIn("AttachConsole", state["calls"])

    def test_handler_and_signal_failure_still_detach_self(self):
        for name, code in (("SetConsoleCtrlHandler", 5), ("GenerateConsoleCtrlEvent", 6)):
            with self.subTest(name=name):
                actual, rows, state, _ = simulate(name, 87)
                self.assertEqual(actual, code)
                self.assertEqual(rows[-1]["stage"], "FreeConsole_after_signal")
                failed = [row for row in rows if not row["ok"]]
                self.assertEqual(failed[0]["stage"], name)
                self.assertEqual(failed[0]["winerror"], 87)

    def test_sealed_v1_and_business_controller_are_unchanged(self):
        root = ctl.HERE
        self.assertEqual(hashlib.sha256((root / "mechanism_controller.py").read_bytes()).hexdigest(), "f5cda95050edf9c682af8bc3a09be1363e44ec07bdfb09714df32e5991369d6e")
        self.assertEqual(hashlib.sha256((root / "mechanism_windows.py").read_bytes()).hexdigest(), "7a71cc2756316d7f9bc3432996c3c1ec879bc90f6669ec625e232ba57315e927")
        expected = (root / "mechanism_controller.py").read_text(encoding="utf-8").replace("from mechanism_windows import OwnedJob, SIGNAL_HELPER", "from mechanism_windows_v2 import OwnedJob, SIGNAL_HELPER").replace('HERE / "mechanism_windows.py"', 'HERE / "mechanism_windows_v2.py"')
        self.assertEqual((root / "mechanism_controller_v2.py").read_text(encoding="utf-8"), expected)

    def test_default_v2_still_does_not_execute(self):
        with patch.object(sys, "argv", ["mechanism_controller_v2.py"]), patch.object(ctl, "OwnedJob") as job, patch.object(ctl.http.client, "HTTPConnection") as http, patch.object(ctl, "port_state") as ports, contextlib.redirect_stdout(io.StringIO()):
            ctl.main()
        job.assert_not_called()
        http.assert_not_called()
        ports.assert_not_called()


if __name__ == "__main__":
    unittest.main()
