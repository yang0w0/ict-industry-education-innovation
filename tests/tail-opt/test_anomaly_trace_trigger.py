"""Trigger, capture and coverage regressions; no gateway or Mock service is started."""
import http.server
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

import anomaly_trace_trigger as trigger
import analyze_runtime_trace as analysis


class TriggerClassification(unittest.TestCase):
    def test_only_explicit_refusal_is_a_refusal(self):
        refused = {"event": "transport_error", "class": "connection_refused"}
        other = {"event": "transport_error", "class": "connection_reset"}
        unknown = {"event": "transport_error", "class": "unknown"}
        self.assertEqual(trigger.classify_trigger(refused)[0], trigger.TRIGGER_REFUSED)
        for event in (other, unknown):
            kind, _ = trigger.classify_trigger(event)
            self.assertEqual(kind, trigger.TRIGGER_TRANSPORT)
            self.assertNotEqual(kind, trigger.TRIGGER_REFUSED)

    def test_long_wait_candidate_and_unrelated_events(self):
        kind, _ = trigger.classify_trigger({"event": "long_wait_candidate"})
        self.assertEqual(kind, trigger.TRIGGER_LONG_WAIT)
        self.assertEqual(trigger.classify_trigger({"event": "something_else"})[0], "")
        self.assertEqual(trigger.classify_trigger({})[0], "")

    def test_non_refusal_classes_are_not_folded_into_refusal(self):
        for name in trigger.NON_REFUSAL_TRANSPORT_CLASSES:
            self.assertNotEqual(name, "connection_refused")
        self.assertIn("connection_reset", trigger.NON_REFUSAL_TRANSPORT_CLASSES)


class CaptureHardCap(unittest.TestCase):
    def test_truncated_capture_is_not_a_valid_trace(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            served = root / "payload.bin"
            served.write_bytes(b"x" * 4096)

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_GET(self):  # noqa: N802 - stdlib naming
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.end_headers()
                    self.wfile.write(served.read_bytes())

                def log_message(self, *args):
                    pass

            server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
            try:
                result = trigger.capture_trace_streaming(
                    server.server_address[1], "key", 1.0, root / "trace.bin", 1024)
            finally:
                server.shutdown()
        self.assertEqual(result["status"], 200)
        self.assertTrue(result["truncated"])
        self.assertFalse(result["valid"])
        self.assertIn("cap", result["error"])
        self.assertEqual(result["bytes"], 1024)

    def test_capture_of_a_dead_port_is_recorded_as_a_failure(self):
        with tempfile.TemporaryDirectory() as name:
            result = trigger.capture_trace_streaming(1, "key", 1.0, Path(name) / "t.bin", 1024)
        self.assertFalse(result.get("valid"))
        self.assertTrue(result.get("error"))


class TriggerBudget(unittest.TestCase):
    def test_one_capture_per_round_and_events_still_recorded(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            events = root / "events.jsonl"
            watcher = trigger.EventTrigger(events, 1, "key", 1.0, root, max_traces=1)
            for index in range(5):
                watcher._handle({"event": "transport_error", "class": "connection_refused",
                                 "run_id": "r", "index": index, "trace_index": index,
                                 "event_unix_ns": time.time_ns()})
            report = watcher.report()
        self.assertEqual(len(watcher.captures), 1, "the per-round trace budget was exceeded")
        self.assertEqual(report["refused_events"], 5)
        self.assertEqual(report["capture_count"], 1)


class CoverageClassification(unittest.TestCase):
    def interval(self, start, end):
        return {"ok": True, "start_unix": start, "end_unix_estimated": end}

    def test_no_anomaly(self):
        result = analysis.assess_coverage([], [], {}, 10000)
        self.assertEqual(result["coverage_class"], "no_anomaly")

    def test_invalid_trace(self):
        traces = [{"capture": {"valid": False, "error": "boom"}, "interval": {}}]
        events = [{"event": "transport_error", "class": "connection_refused",
                   "event_unix_ns": int(1e9), "trace_index": 1}]
        result = analysis.assess_coverage(traces, events, {}, 10000)
        self.assertEqual(result["coverage_class"], "invalid_trace")

    def test_after_the_fact_is_not_called_contemporaneous(self):
        traces = [{"capture": {"valid": True}, "interval": self.interval(100.0, 103.0)}]
        events = [{"event": "transport_error", "class": "connection_refused",
                   "event_unix_ns": int(99e9), "trace_index": 1}]
        result = analysis.assess_coverage(traces, events, {}, 10000)
        self.assertEqual(result["coverage_class"], "after_the_fact")
        self.assertEqual(result["findings"][0]["covered_events"], [])

    def test_event_inside_the_recorded_interval_is_contemporaneous(self):
        traces = [{"capture": {"valid": True}, "interval": self.interval(100.0, 103.0)}]
        events = [{"event": "transport_error", "class": "connection_refused",
                   "event_unix_ns": int(101e9), "trace_index": 1}]
        result = analysis.assess_coverage(traces, events, {}, 10000)
        self.assertEqual(result["coverage_class"], "contemporaneous")
        self.assertEqual(len(result["findings"][0]["covered_events"]), 1)

    def test_confirmed_stall_overlap_is_contemporaneous(self):
        traces = [{"capture": {"valid": True}, "interval": self.interval(100.0, 103.0)}]
        stalls = {7: {"trace_index": 7, "wait_ms": 12000.0, "start_unix": 101.0, "end_unix": 113.0,
                      "confirmed": True, "cache_status": "MISS",
                      "client_minus_handler_ttft_ms": 1500.0}}
        result = analysis.assess_coverage(traces, [], stalls, 10000)
        self.assertEqual(result["coverage_class"], "contemporaneous")
        self.assertEqual(result["findings"][0]["overlapped_stalls"][0]["trace_index"], 7)

    def test_benign_long_wait_is_not_an_anomaly(self):
        """A long client-side wait without the handler-side gap is not an anomaly."""
        traces = [{"capture": {"valid": True}, "interval": self.interval(100.0, 103.0)}]
        stalls = {7: {"trace_index": 7, "wait_ms": 12000.0, "start_unix": 101.0, "end_unix": 113.0,
                      "confirmed": False, "cache_status": "MERGED",
                      "handler_ttft_ms": None,
                      "client_minus_handler_ttft_ms": None}}
        result = analysis.assess_coverage(traces, [], stalls, 10000)
        self.assertEqual(result["coverage_class"], "no_anomaly")
        self.assertEqual(result["benign_long_wait_count"], 1)
        self.assertEqual(result["findings"][0]["overlapped_stalls"], [])

    def test_unconfirmed_candidate_inside_the_window_is_not_contemporaneous(self):
        traces = [{"capture": {"valid": True}, "interval": self.interval(100.0, 103.0)}]
        events = [{"event": "long_wait_candidate", "trace_index": 7,
                   "event_unix_ns": int(101e9), "_line": 1}]
        stalls = {7: {"trace_index": 7, "wait_ms": 12000.0, "start_unix": 101.0, "end_unix": 113.0,
                      "confirmed": False, "cache_status": "MERGED",
                      "handler_ttft_ms": None,
                      "client_minus_handler_ttft_ms": None}}
        result = analysis.assess_coverage(traces, events, stalls, 10000)
        self.assertEqual(result["coverage_class"], "candidate_only")
        self.assertEqual(result["unconfirmed_candidate_count"], 1)
        self.assertEqual(result["findings"][0]["covered_events"], [])
        self.assertEqual(len(result["findings"][0]["unconfirmed_candidates_in_window"]), 1)


class ClassCrossCheck(unittest.TestCase):
    def test_mismatch_is_reported(self):
        events = [{"event": "transport_error", "class": "connection_refused",
                   "error": "dial tcp: i/o timeout", "_line": 1}]
        result = analysis.cross_check_event_classes(events)
        self.assertFalse(result["ok"])
        self.assertEqual(len(result["mismatches"]), 1)

    def test_agreement(self):
        events = [{"event": "transport_error", "class": "connection_refused",
                   "error": "connectex: No connection could be made because the target machine actively refused it.",
                   "_line": 1}]
        result = analysis.cross_check_event_classes(events)
        self.assertTrue(result["ok"])
        self.assertEqual(result["classes"], {"connection_refused": 1})

    def test_episodes_group_close_events(self):
        events = [{"event": "transport_error", "event_unix_ns": int(1e9)},
                  {"event": "transport_error", "event_unix_ns": int(1.5e9)},
                  {"event": "transport_error", "event_unix_ns": int(60e9)}]
        episodes = analysis.build_episodes(events, 10000)
        self.assertEqual(len(episodes), 2)
        self.assertEqual(episodes[0]["event_count"], 2)
        self.assertTrue(episodes[0]["sustained"])
        self.assertFalse(episodes[1]["sustained"])


if __name__ == "__main__":
    unittest.main()
