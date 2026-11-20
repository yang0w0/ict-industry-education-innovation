#!/usr/bin/env python3
"""Statistical regression for the connection-level Accept pairing.

These tests do not start any service.  They pin the semantics that the
Accept-window analysis depends on:

  * a negative cross-process wall-clock gap is a **kept sample**: it is
    counted as negative and still enters the signed quantiles.  It is
    never truncated to zero and never dropped,
  * a missing client stamp (empty column) is counted as *missing* and is
    kept apart from a *measured* zero,
  * the pairing is **connection level**: one connection contributes exactly
    one pair, and a reused connection's later requests must not be paired
    again,
  * the Accept wall-clock stamp alone is **not** a connection identity:
    two connections accepted inside the same clock tick share it, so the
    identity also uses the per-connection Accept-side fields.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pair_accept_window as pair


def gateway_record(request_id: str, accept_stamp: int, wait: int = 0, gap: int = 0) -> dict:
    return {
        "request_id": request_id,
        "status": 200,
        "gateway_accept_return_unix_ns": accept_stamp,
        "gateway_accept_wait_ns": wait,
        "gateway_accept_gap_ns": gap,
    }


def client_row(request_id: str, established: str) -> dict:
    return {"request_id": request_id, "connection_established_unix_ns": established}


class SignedGapDistribution(unittest.TestCase):
    def test_epoch_nanoseconds_keep_small_gaps_and_distinct_identities(self):
        epoch_ns = 1795000000000000000
        rows = [
            client_row("a", str(epoch_ns)),
            client_row("b", str(epoch_ns + 202)),
            client_row("c", str(epoch_ns + 1001)),
        ]
        gateway = {
            "a": gateway_record("a", epoch_ns + 101),
            "b": gateway_record("b", epoch_ns + 100),
            "c": gateway_record("c", epoch_ns + 1001),
        }
        result = pair.pair_client_rows_with_gateway(rows, gateway)
        self.assertEqual(result.deltas_ms, [0.000101, -0.000102, 0.0])
        self.assertEqual((result.positive, result.negative, result.zero), (1, 1, 1))
        self.assertEqual(result.paired_connections, 3)
        self.assertEqual(result.shared_client_stamps, [])

    def test_negative_samples_are_kept_and_counted(self):
        rows = [
            client_row("r1", "1000000000"),   # +1 ms
            client_row("r2", "1000000000"),   #  0 ms
            client_row("r3", "1002000000"),   # -2 ms
        ]
        gateway = {
            "r1": gateway_record("r1", 1001000000),
            "r2": gateway_record("r2", 1000000000),
            "r3": gateway_record("r3", 1000000000),
        }
        result = pair.pair_client_rows_with_gateway(rows, gateway)
        self.assertEqual(result.paired, 3)
        self.assertEqual(result.positive, 1)
        self.assertEqual(result.zero, 1)
        self.assertEqual(result.negative, 1)
        # The negative sample must still be inside the signed population.
        self.assertEqual(min(result.deltas_ms), -2.0)
        self.assertEqual(max(result.deltas_ms), 1.0)
        self.assertAlmostEqual(pair.percentile(result.deltas_ms, 0.5), 0.0)

    def test_negative_only_population_is_not_flattened(self):
        rows = [client_row("r1", "1002000000")]
        gateway = {"r1": gateway_record("r1", 1000000000)}
        result = pair.pair_client_rows_with_gateway(rows, gateway)
        self.assertEqual(result.negative, 1)
        self.assertEqual(result.zero, 0)
        self.assertEqual(result.positive, 0)
        self.assertEqual(result.deltas_ms, [-2.0])


class MissingVersusMeasuredZero(unittest.TestCase):
    def test_fractional_or_nonfinite_stamps_are_never_measured(self):
        rows = [client_row("a", "1.5"), client_row("b", "NaN")]
        gateway = {key: gateway_record(key, 0) for key in ("a", "b")}
        result = pair.pair_client_rows_with_gateway(rows, gateway)
        self.assertEqual(result.client_rows_missing_establishment, 2)
        self.assertEqual(result.paired, 0)

    def test_missing_client_stamp_is_not_a_measured_zero(self):
        rows = [
            client_row("r1", ""),            # missing
            client_row("r2", "1000000000"),   # measured zero gap
        ]
        gateway = {
            "r1": gateway_record("r1", 1000000000),
            "r2": gateway_record("r2", 1000000000),
        }
        result = pair.pair_client_rows_with_gateway(rows, gateway)
        self.assertEqual(result.client_rows, 2)
        self.assertEqual(result.client_rows_missing_establishment, 1)
        self.assertEqual(result.client_rows_with_establishment, 1)
        # A missing stamp must not silently become a 0 ms sample.
        self.assertEqual(result.paired, 1)
        self.assertEqual(result.zero, 1)
        self.assertEqual(result.negative, 0)

    def test_measured_zero_stamp_is_distinguished_from_missing(self):
        rows = [client_row("r1", "0")]
        gateway = {"r1": gateway_record("r1", 0)}
        result = pair.pair_client_rows_with_gateway(rows, gateway)
        self.assertEqual(result.client_rows_measured_zero_establishment, 1)
        self.assertEqual(result.client_rows_missing_establishment, 0)
        self.assertEqual(result.paired, 1)
        self.assertEqual(result.zero, 1)


class ConnectionLevelPairing(unittest.TestCase):
    def test_reused_connection_contributes_exactly_one_pair(self):
        # The gateway only emits the Accept-side fields on the connection's
        # first request, so the later requests of the same connection carry
        # no accept stamp and must not be paired again.
        rows = [
            client_row("first", "1000000000"),
            client_row("second", "1000000000"),
            client_row("third", "1000000000"),
        ]
        gateway = {"first": gateway_record("first", 1000500000, wait=500000, gap=500000)}
        result = pair.pair_client_rows_with_gateway(rows, gateway)
        self.assertEqual(result.paired, 1)
        self.assertEqual(result.paired_connections, 1)
        self.assertEqual(result.duplicate_connection_identities, [])

    def test_two_connections_sharing_a_clock_tick_stay_separate(self):
        # Same wall-clock stamp, different per-connection Accept fields:
        # two connections, not one connection counted twice.
        rows = [client_row("a", "1000000000"), client_row("b", "1000000000")]
        gateway = {
            "a": gateway_record("a", 1001000000, wait=0, gap=0),
            "b": gateway_record("b", 1001000000, wait=500000, gap=500000),
        }
        result = pair.pair_client_rows_with_gateway(rows, gateway)
        self.assertEqual(result.paired, 2)
        self.assertEqual(result.paired_connections, 2)
        self.assertEqual(result.duplicate_connection_identities, [])

    def test_one_connection_paired_twice_is_reported(self):
        rows = [client_row("a", "1000000000"), client_row("b", "1000000000")]
        gateway = {
            "a": gateway_record("a", 1001000000, wait=0, gap=0),
            "b": gateway_record("b", 1001000000, wait=0, gap=0),
        }
        result = pair.pair_client_rows_with_gateway(rows, gateway)
        self.assertEqual(result.paired, 2)
        self.assertEqual(len(result.duplicate_connection_identities), 1)

    def test_rows_without_gateway_record_are_not_paired(self):
        rows = [client_row("a", "1000000000")]
        result = pair.pair_client_rows_with_gateway(rows, {})
        self.assertEqual(result.paired, 0)
        self.assertEqual(result.client_rows_with_establishment, 1)


class GatewayAccessRecords(unittest.TestCase):
    def test_only_duplicate_access_records_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gateway.log"
            initial = [
                {"request_id": "r1", "msg": "not an access record"},
                gateway_record("r1", 1001000000),
            ]
            path.write_text("".join(json.dumps(row) + "\n" for row in initial), encoding="utf-8")
            self.assertEqual(pair.load_gateway_records(path), {"r1": initial[1]})
            with path.open("a", encoding="utf-8") as log:
                log.write(json.dumps(gateway_record("r1", 1002000000)) + "\n")
            with self.assertRaisesRegex(ValueError, r"line 3: duplicate access request_id"):
                pair.load_gateway_records(path)


class PercentileHelper(unittest.TestCase):
    def test_fraction_not_percentage(self):
        values = [float(v) for v in range(1, 101)]
        self.assertAlmostEqual(pair.percentile(values, 0.5), 50.0)
        self.assertAlmostEqual(pair.percentile(values, 0.99), 99.0)
        self.assertAlmostEqual(pair.percentile(values, 1.0), 100.0)

    def test_nearest_rank_matches_repository_convention(self):
        # analyze_baseline_ledger.percentile: rank = ceil(p*n) - 1.
        values = [1.0, 2.0, 3.0, 4.0]
        self.assertAlmostEqual(pair.percentile(values, 0.5), 2.0)
        self.assertAlmostEqual(pair.percentile(values, 0.75), 3.0)

    def test_interpolated_helper_is_available_for_legacy_comparison(self):
        values = [1.0, 2.0, 3.0, 4.0]
        self.assertAlmostEqual(pair.percentile_interpolated(values, 0.5), 2.5)


if __name__ == "__main__":
    unittest.main()
