"""Pair the client connection stamp with the gateway Accept return stamp.

Semantics (2026-10-30 correction):

* ``connection_established_unix_ns`` (loadgen) is sampled **after**
  ``net.Dialer.DialContext`` returned successfully. It is therefore
  "the client-side timestamp taken right after Dial returned", not the
  moment the connection entered the kernel accept queue.
* ``gateway_accept_return_unix_ns`` (gateway) is sampled when ``Accept()``
  returned.

The difference between them is the **cross-process wall-clock gap between
the client Dial-return sampling instant and the server Accept-return
sampling instant**. It is an *auxiliary proxy* only:

* it is **not** a direct measurement of kernel accept-queue residency;
* it is **not** guaranteed to be non-negative (the server may accept the
  connection before the client records its stamp);
* two processes sampling a wall clock have none of the guarantees of a
  single process' monotonic clock.

The pairing is **connection level**: the gateway only emits the Accept-side
fields on the first request of a connection, so one pair == one connection.
A paired population therefore must never be described as "all requests".

Sign handling: positive, zero and negative differences are all kept. No
truncation to zero, no dropping of negative samples. Missing samples (the
column is absent/empty) are counted separately from measured zeros.
"""
from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile (the repository-wide convention).

    Same rule as ``analyze_baseline_ledger.percentile``: p is a 0-1 ratio
    (not 0-100) and the rank is ``ceil(p * n) - 1`` over the sorted sample.
    """
    if not values:
        return float("nan")
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, math.ceil(p * len(ordered)) - 1))
    return float(ordered[rank])


def percentile_interpolated(values: list[float], p: float) -> float:
    """Linear-interpolation percentile.

    This is the method used by the 2026-10-30 draft script.  It is kept so
    that old and new numbers can be compared without mixing up a
    *percentile-method* difference with a *data* difference.
    """
    if not values:
        return float("nan")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    pos = p * (len(ordered) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    frac = pos - lo
    return float(ordered[lo] * (1 - frac) + ordered[hi] * frac)


@dataclass
class PairingResult:
    """Outcome of one connection-level pairing pass."""

    client_rows: int = 0
    client_rows_with_establishment: int = 0
    client_rows_missing_establishment: int = 0
    client_rows_measured_zero_establishment: int = 0
    gateway_records: int = 0
    gateway_records_with_accept_stamp: int = 0
    paired: int = 0
    positive: int = 0
    zero: int = 0
    negative: int = 0
    deltas_ms: list[float] = field(default_factory=list)
    accept_wait_ms: list[float] = field(default_factory=list)
    # Identity checks.
    connection_identity_pairs: dict[tuple, int] = field(default_factory=dict)
    client_stamp_pairs: dict[int, int] = field(default_factory=dict)
    duplicate_connection_identities: list[tuple] = field(default_factory=list)
    shared_client_stamps: list[int] = field(default_factory=list)

    @property
    def paired_connections(self) -> int:
        """Number of distinct connections represented by the paired rows."""
        return len(self.connection_identity_pairs)

    def as_dict(self) -> dict:
        return {
            "client_rows": self.client_rows,
            "client_rows_with_establishment": self.client_rows_with_establishment,
            "client_rows_missing_establishment": self.client_rows_missing_establishment,
            "client_rows_measured_zero_establishment": self.client_rows_measured_zero_establishment,
            "gateway_records": self.gateway_records,
            "gateway_records_with_accept_stamp": self.gateway_records_with_accept_stamp,
            "paired": self.paired,
            "paired_connections": self.paired_connections,
            "positive": self.positive,
            "zero": self.zero,
            "negative": self.negative,
            "delta_ms": {
                "p50": percentile(self.deltas_ms, 0.5),
                "p90": percentile(self.deltas_ms, 0.9),
                "p99": percentile(self.deltas_ms, 0.99),
                "min": min(self.deltas_ms) if self.deltas_ms else float("nan"),
                "max": max(self.deltas_ms) if self.deltas_ms else float("nan"),
                "mean": (sum(self.deltas_ms) / len(self.deltas_ms)) if self.deltas_ms else float("nan"),
            },
            "delta_ms_interpolated": {
                "p50": percentile_interpolated(self.deltas_ms, 0.5),
                "p90": percentile_interpolated(self.deltas_ms, 0.9),
                "p99": percentile_interpolated(self.deltas_ms, 0.99),
            },
            "accept_wait_ms": {
                "p50": percentile(self.accept_wait_ms, 0.5),
                "p90": percentile(self.accept_wait_ms, 0.9),
                "p99": percentile(self.accept_wait_ms, 0.99),
                "max": max(self.accept_wait_ms) if self.accept_wait_ms else float("nan"),
            },
            "duplicate_connection_identities": len(self.duplicate_connection_identities),
            "client_stamps_shared_by_multiple_pairs": len(self.shared_client_stamps),
        }


def _as_number(value) -> float | None:
    """Parse a numeric value.

    JSON records carry real numbers; CSV rows carry strings, where an empty
    cell means "not measured" and must stay distinguishable from a measured
    ``0``.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None
    return None


def pair_client_rows_with_gateway(
    client_rows: Iterable[dict], gateway_records: dict[str, dict]
) -> PairingResult:
    """Pair client rows with gateway records by ``request_id``.

    ``client_rows`` are CSV-style dicts; ``gateway_records`` maps
    ``request_id`` to the parsed gateway log record.
    """
    result = PairingResult()
    for row in client_rows:
        result.client_rows += 1
        raw = row.get("connection_established_unix_ns")
        established = _as_number(raw)
        if established is None:
            # Missing sample: the column is absent or empty. This is NOT a
            # measured zero and must never be counted as one.
            result.client_rows_missing_establishment += 1
            established = None
        else:
            result.client_rows_with_establishment += 1
            if established == 0:
                result.client_rows_measured_zero_establishment += 1

        record = gateway_records.get(row.get("request_id") or "")
        if record is None:
            continue
        accept_stamp = _as_number(record.get("gateway_accept_return_unix_ns"))
        if accept_stamp is None:
            continue
        result.gateway_records_with_accept_stamp += 1
        if established is None:
            continue

        delta_ms = (accept_stamp - established) / 1e6
        if delta_ms > 0:
            result.positive += 1
        elif delta_ms < 0:
            result.negative += 1
        else:
            result.zero += 1
        result.deltas_ms.append(delta_ms)
        result.paired += 1

        wait = _as_number(record.get("gateway_accept_wait_ns"))
        if wait is not None:
            result.accept_wait_ms.append(wait / 1e6)

        # Connection identity proxy: the Accept-side fields of one
        # connection are constant (they come from a single Accept() call).
        # The wall-clock stamp alone is NOT an identity: two connections
        # accepted inside the same clock tick share it.
        identity = (
            int(accept_stamp),
            int(wait) if wait is not None else None,
            int(_as_number(record.get("gateway_accept_gap_ns")) or 0),
        )
        result.connection_identity_pairs[identity] = result.connection_identity_pairs.get(identity, 0) + 1
        result.client_stamp_pairs[int(established)] = result.client_stamp_pairs.get(int(established), 0) + 1

    result.duplicate_connection_identities = sorted(
        key for key, count in result.connection_identity_pairs.items() if count > 1
    )
    result.shared_client_stamps = sorted(
        key for key, count in result.client_stamp_pairs.items() if count > 1
    )
    return result


def load_gateway_records(path: Path) -> dict[str, dict]:
    """Load request records from a gateway JSONL access log."""
    records: dict[str, dict] = {}
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(record, dict):
                continue
            request_id = record.get("request_id")
            if request_id and "status" in record:
                records[request_id] = record
    return records


def load_client_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    import sys

    folder = Path(sys.argv[1])
    client_rows = load_client_rows(folder / "measured" / "requests.csv")
    gateway = load_gateway_records(folder / "gateway.log")
    result = pair_client_rows_with_gateway(client_rows, gateway)

    print(f"client_rows={result.client_rows} gateway_records={len(gateway)}")
    print(
        f"client_rows_with_establishment={result.client_rows_with_establishment} "
        f"missing={result.client_rows_missing_establishment} "
        f"measured_zero={result.client_rows_measured_zero_establishment}"
    )
    print(
        f"paired={result.paired} connections={result.paired_connections} "
        f"positive={result.positive} zero={result.zero} negative={result.negative}"
    )
    print(
        "cross_process_wall_gap_ms (client Dial-return sample -> server Accept-return sample): "
        f"p50={percentile(result.deltas_ms, 0.5):.3f} "
        f"p90={percentile(result.deltas_ms, 0.9):.3f} "
        f"p99={percentile(result.deltas_ms, 0.99):.3f} "
        f"min={min(result.deltas_ms) if result.deltas_ms else float('nan'):.3f} "
        f"max={max(result.deltas_ms) if result.deltas_ms else float('nan'):.3f} "
        f"mean={(sum(result.deltas_ms) / len(result.deltas_ms)) if result.deltas_ms else float('nan'):.3f} "
        "[nearest-rank]"
    )
    print(
        "cross_process_wall_gap_ms [interpolated, legacy script method]: "
        f"p50={percentile_interpolated(result.deltas_ms, 0.5):.3f} "
        f"p90={percentile_interpolated(result.deltas_ms, 0.9):.3f} "
        f"p99={percentile_interpolated(result.deltas_ms, 0.99):.3f}"
    )
    if result.accept_wait_ms:
        print(
            "accept_call_duration_ms (server-side Accept() call): "
            f"p50={percentile(result.accept_wait_ms, 0.5):.3f} "
            f"p90={percentile(result.accept_wait_ms, 0.9):.3f} "
            f"p99={percentile(result.accept_wait_ms, 0.99):.3f} "
            f"max={max(result.accept_wait_ms):.3f}"
        )
    print(
        f"connection_identity_duplicates={len(result.duplicate_connection_identities)} "
        f"client_stamps_shared_by_multiple_pairs={len(result.shared_client_stamps)}"
    )


if __name__ == "__main__":
    main()
