"""Behavioural tests for the standalone, read-only resource sampler."""

import importlib.util
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock


MODULE_PATH = Path(__file__).with_name("monitor.py")
SPEC = importlib.util.spec_from_file_location("routecache_resource_monitor", MODULE_PATH)
monitor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(monitor)


class ResourceMonitorTests(unittest.TestCase):
    def test_network_rates_detect_counter_reset_and_interface_change(self):
        previous = {1: (100, 200)}
        self.assertEqual(monitor.network_rates(previous, {1: (300, 500)}, 2), {"received_bytes_per_second": 100.0, "sent_bytes_per_second": 150.0})
        self.assertIsNone(monitor.network_rates(previous, {1: (5, 500)}, 2))
        self.assertIsNone(monitor.network_rates(previous, {2: (300, 500)}, 2))
        self.assertIsNone(monitor.network_rates(previous, {1: (300, 500)}, 0))

    def test_linux_network_parser_includes_loopback_and_rejects_invalid(self):
        text = "Inter-| Receive | Transmit\n face |bytes packets errs drop fifo frame compressed multicast|bytes packets errs drop fifo colls carrier compressed\n lo: 100 1 0 0 0 0 0 0 200 2 0 0 0 0 0 0\n eth0: 300 1 0 0 0 0 0 0 400 2 0 0 0 0 0 0\n"
        self.assertEqual(monitor.parse_linux_network(text), {"lo": (100, 200), "eth0": (300, 400)})
        with self.assertRaises(ValueError):
            monitor.parse_linux_network("lo: broken")
    def test_gpu_unavailable_values_are_not_zero(self):
        rows = monitor.parse_gpu_csv("0, Example GPU, 610.88, 17, [N/A], 1024, 8192, N/A, 45\n")
        self.assertEqual(rows[0]["name"], "Example GPU")
        self.assertEqual(rows[0]["driver_version"], "610.88")
        self.assertEqual(rows[0]["utilization_percent"], 17.0)
        self.assertIsNone(rows[0]["memory_utilization_percent"])
        self.assertIsNone(rows[0]["power_watts"])
        self.assertEqual(rows[0]["memory_used_mib"], 1024.0)

    def test_cpu_rate_requires_valid_monotonic_counter(self):
        self.assertEqual(monitor.cpu_rate(10_000_000, 30_000_000, 2.0), 100.0)
        self.assertIsNone(monitor.cpu_rate(30_000_000, 10_000_000, 2.0))
        self.assertIsNone(monitor.cpu_rate(0, 10, 0))

    def test_pid_reuse_and_missing_initial_identity_are_not_sampled(self):
        identities = {}
        self.assertEqual(monitor.identity_status(identities, "worker", {"identity": "a"}), "ok")
        self.assertEqual(monitor.identity_status(identities, "worker", None), "process_unavailable")
        self.assertEqual(monitor.identity_status(identities, "worker", {"identity": "b"}), "process_identity_changed")
        self.assertEqual(monitor.identity_status(identities, "missing", None), "initial_identity_unavailable")
        self.assertEqual(monitor.identity_status(identities, "missing", {"identity": "later"}), "initial_identity_unavailable")

    def test_linux_stat_parser_handles_parentheses_in_process_name(self):
        stat = "123 (name (worker)) S " + " ".join(str(i) for i in range(4, 25))
        parsed = monitor.parse_linux_stat(stat)
        self.assertEqual(parsed, {"cpu_ticks": 29, "identity": "22", "rss_pages": 24})

    def test_linux_process_reuse_during_sample_is_discarded(self):
        first = "123 (worker) S " + " ".join(str(i) for i in range(4, 25))
        second_values = [str(i) for i in range(4, 25)]
        second_values[18] = "999"  # /proc field 22: start time
        second = "123 (other) S " + " ".join(second_values)
        reads = iter((first, second))

        def read_text(path, **_kwargs):
            return next(reads) if path.name == "stat" else "read_bytes: 10\nwrite_bytes: 20\n"

        with mock.patch.object(monitor.Path, "read_text", autospec=True, side_effect=read_text), \
             mock.patch.object(monitor.os, "sysconf", create=True, side_effect=lambda key: 4096 if key == "SC_PAGE_SIZE" else 100):
            self.assertIsNone(monitor._linux_process(123))

    def test_invalid_gpu_row_is_not_interpreted_as_zero(self):
        with self.assertRaises(ValueError):
            monitor.parse_gpu_csv("0, 20, bad-shape")

    def test_new_output_requires_absolute_path_and_preserves_existing_file(self):
        with self.assertRaises(ValueError):
            monitor.open_new_output(Path("relative.jsonl"))
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "telemetry.jsonl"
            path.write_text("existing", encoding="utf8")
            with self.assertRaises(FileExistsError):
                monitor.open_new_output(path)
            self.assertEqual(path.read_text(encoding="utf8"), "existing")

    def test_out_of_range_pid_is_rejected_before_opening_process(self):
        with self.assertRaises(argparse.ArgumentTypeError):
            monitor._process_arg("worker=4294967296")
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "worker.pid"
            path.write_text("4294967296", encoding="ascii")
            pid, reason = monitor.read_pid_file(path)
            self.assertIsNone(pid)
            self.assertEqual(reason, "pid_file_invalid")

    def test_cli_collects_own_process_without_overwriting(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "samples.jsonl"
            command = [sys.executable, str(MODULE_PATH), "--output", str(path),
                       "--duration", "0.3", "--interval", "0.1", "--gpu", "off",
                       "--process", f"test-parent={os.getpid()}"]
            result = subprocess.run(command, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
            self.assertGreaterEqual(len(rows), 2)
            self.assertFalse(rows[0]["completed"])
            self.assertTrue(rows[-1]["completed"])
            self.assertGreaterEqual(rows[-1]["sampling_end_elapsed_ns"], rows[-1]["target_duration_ns"])
            self.assertEqual(rows[0]["gpu"]["status"], "disabled")
            self.assertIn(rows[0]["network"]["status"], ("ok", "unavailable"))
            self.assertIn("interfaces", rows[0]["network"])
            self.assertTrue(any(row["processes"]["test-parent"]["available"] for row in rows))
            original = path.read_bytes()
            second = subprocess.run(command, capture_output=True, timeout=15)
            self.assertNotEqual(second.returncode, 0)
            self.assertEqual(path.read_bytes(), original)

    def test_cli_binds_pid_file_after_sampling_begins(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "samples.jsonl"
            pidfile = Path(td) / "worker.pid"
            command = [sys.executable, str(MODULE_PATH), "--output", str(out),
                       "--duration", "1", "--interval", "0.1", "--gpu", "off",
                       "--process-file", f"worker={pidfile}"]
            child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 5
                while (not out.exists() or out.stat().st_size == 0) and time.monotonic() < deadline:
                    if child.poll() is not None:
                        break
                    time.sleep(0.02)
                self.assertTrue(out.exists() and out.stat().st_size > 0, "monitor did not become ready")
                pidfile.write_text(str(os.getpid()), encoding="ascii")
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    try:
                        rows = [json.loads(line) for line in out.read_text(encoding="utf8").splitlines() if line]
                    except json.JSONDecodeError:
                        rows = []
                    if any(row["processes"]["worker"].get("available") for row in rows):
                        break
                    if child.poll() is not None:
                        break
                    time.sleep(0.02)
                self.assertTrue(any(row["processes"]["worker"].get("available") for row in rows), "PID was not bound")
                pidfile.write_text("1", encoding="ascii")
                changed_at = time.time_ns()
                _, stderr = child.communicate(timeout=10)
                self.assertEqual(child.returncode, 0, stderr)
                rows = [json.loads(line) for line in out.read_text(encoding="utf8").splitlines()]
                self.assertEqual(rows[0]["processes"]["worker"]["reason"], "pid_file_pending")
                self.assertTrue(any(row["processes"]["worker"].get("available") for row in rows))
                after_change = [row["processes"]["worker"] for row in rows if row["wall_unix_ns"] > changed_at]
                self.assertTrue(after_change)
                self.assertTrue(all(row.get("pid") == os.getpid() for row in after_change))
                self.assertTrue(rows[-1]["completed"])
            finally:
                if child.poll() is None:
                    child.kill()
                child.communicate(timeout=5)


if __name__ == "__main__":
    unittest.main()
