#!/usr/bin/env python3
"""Statistical regression for the gateway runtime diagnosis helpers.

These tests do not start any service.  They pin the semantics that the
diagnosis report depends on:

  * the percentile helper takes a **fraction** (0.50 / 0.95 / 0.99), not a
    percentage, and a measured zero is not a missing observation,
  * `status=0` rows are classified by their actual error text, and an
    unrecognised text stays `unknown` instead of being folded into a guess,
  * the tail is the slowest ceil(N*1%) **successful** requests by client TTFT,
  * the client windows add up: conn_wait + write phase + server think is the
    same stretch as "ready -> first byte" that the gateway measures as
    `ingress_ms`.
"""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import diagnose_gateway_runtime as diag


def client_row(**kwargs) -> dict:
    row = {
        "status_code": "200", "request_state": "completed", "warmup": "false",
        "error": "", "in_flight": "false", "response_complete": "true",
        "first_visible_content_ttft_ms": "100", "ttft_ms": "100",
        "request_prep_elapsed_ns": "", "connection_wait_ns": "",
        "connection_wait_observed": "false",
        "request_written_elapsed_ns": "", "request_write_events": "",
        "first_response_byte_elapsed_ns": "", "first_response_byte_events": "",
        "total_elapsed_ns": "", "backend_id": "node-1", "request_id": "r",
    }
    row.update(kwargs)
    return row


class PercentileSemantics(unittest.TestCase):
    def test_fraction_not_percentage(self):
        values = list(range(1, 101))
        q = diag.quantiles(values)
        self.assertEqual(q["p50"], 50)
        self.assertEqual(q["p95"], 95)
        self.assertEqual(q["p99"], 99)
        self.assertEqual(q["max"], 100)
        self.assertEqual(q["n"], 100)

    def test_empty_is_none_not_zero(self):
        q = diag.quantiles([])
        self.assertIsNone(q["p50"])
        self.assertEqual(q["n"], 0)


class TransportClassification(unittest.TestCase):
    def test_refused(self):
        self.assertEqual(diag.classify_transport_error(
            'Post "http://127.0.0.1:1/x": dial tcp 127.0.0.1:1: connectex: '
            "No connection could be made because the target machine actively refused it."),
            "connection_refused")

    def test_reset(self):
        self.assertEqual(diag.classify_transport_error("read tcp: connection reset by peer"),
                         "connection_reset")

    def test_eof(self):
        self.assertEqual(diag.classify_transport_error("unexpected EOF"), "eof")

    def test_dial_timeout(self):
        self.assertEqual(diag.classify_transport_error("dial tcp 1.2.3.4:80: i/o timeout"),
                         "dial_timeout")

    def test_unknown_stays_unknown(self):
        # A missing error detail must not be promoted to a guessed class.
        self.assertEqual(diag.classify_transport_error("some transport failure"), "unknown")
        self.assertEqual(diag.classify_transport_error(""), "empty_error")


class ClientWindows(unittest.TestCase):
    def test_missing_observation_is_not_zero(self):
        windows = diag.client_windows(client_row())
        self.assertIsNone(windows["conn_wait_ms"])
        self.assertIsNone(windows["server_think_ms"])
        self.assertFalse(windows["conn_wait_observed"])

    def test_measured_zero_is_zero(self):
        windows = diag.client_windows(client_row(
            connection_wait_ns="0", connection_wait_observed="true",
            request_written_elapsed_ns="0", first_response_byte_elapsed_ns="0"))
        self.assertEqual(windows["conn_wait_ms"], 0.0)
        self.assertEqual(windows["server_think_ms"], 0.0)

    def test_decomposition_adds_up(self):
        # ready -> wrote = 10 ms, wrote -> first byte = 500 ms.
        windows = diag.client_windows(client_row(
            request_prep_elapsed_ns="1000000",
            connection_wait_ns="2000000", connection_wait_observed="true",
            request_written_elapsed_ns="10000000",
            first_response_byte_elapsed_ns="510000000"))
        self.assertAlmostEqual(windows["write_phase_ms"], 7.0, places=6)
        self.assertAlmostEqual(windows["server_think_ms"], 500.0, places=6)
        self.assertAlmostEqual(windows["conn_wait_ms"], 2.0, places=6)


class TailDefinition(unittest.TestCase):
    def test_tail_is_ceil_one_percent_of_success(self):
        rows = []
        for index in range(1000):
            rows.append(client_row(
                request_id=str(index),
                first_visible_content_ttft_ms=str(index + 1),
                status_code="200" if index < 995 else "503"))
        tail, tail_n = diag.select_tail(rows)
        self.assertEqual(tail_n, 10)
        self.assertEqual(len(tail), 10)
        # The five slowest rows are the 503s; they must not enter the tail.
        self.assertTrue(all(row["status_code"] == "200" for row in tail))
        self.assertEqual(max(int(row["request_id"]) for row in tail), 994)

    def test_tail_of_empty_is_empty(self):
        tail, tail_n = diag.select_tail([])
        self.assertEqual(tail, [])
        self.assertEqual(tail_n, 0)


class Ledger(unittest.TestCase):
    def test_status_zero_is_classified_not_guessed(self):
        rows = [
            client_row(status_code="0", request_state="failed", response_complete="false",
                       error="dial tcp 127.0.0.1:1: connectex: refused"),
            client_row(status_code="0", request_state="failed", response_complete="false",
                       error="read tcp: connection reset by peer"),
            client_row(status_code="0", request_state="failed", response_complete="false",
                       error="mystery"),
        ]
        result = diag.ledger_of(Path("."), rows, {})
        self.assertEqual(result["transport_error_counts"],
                         {"connection_refused": 1, "connection_reset": 1, "unknown": 1})
        self.assertEqual(result["success"], 0)


if __name__ == "__main__":
    unittest.main()
