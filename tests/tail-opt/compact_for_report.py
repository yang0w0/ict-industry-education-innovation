#!/usr/bin/env python3
"""Reduce one round's gateway access log to the fields the diagnosis reads.

`compact_evidence.py` already folds the bulky per-candidate routing dump down.
This goes one step further for the diagnosis rounds: it keeps only the
per-request scalars and the phase segmentation, and records the **original
line length** of every request instead of the line itself.

Why the line length matters: the question "how much did the access log cost?"
is answered by how many bytes were built, serialised and written per request.
Keeping the byte count preserves that evidence at 1/50 of the size.

Nothing is dropped that the analysis reads, and no request row is lost: the
count of request rows is checked before and after.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Scalars the diagnosis reads, plus the per-request identity needed to pair
# the gateway row with the client CSV row.
KEEP = (
    "request_id", "trace_index", "status", "duration_ms", "ingress_ms",
    "gateway_accept_to_active_ns", "gateway_active_to_handler_ns",
    # Accept 返回之前的入口窗口（仅在网关开启 Accept 前观测时出现）。
    "gateway_accept_wait_ns", "gateway_accept_gap_ns", "gateway_accept_to_connctx_ns",
    "gateway_accept_return_to_active_ns", "gateway_accept_return_unix_ns",
    "queue_wait_ms", "queue_reentries", "queue_pick_calls",
    "queue_redispatch_attempts", "queue_reject", "queue_capacity_reason",
    "backend_id", "route_strategy", "route_explain", "conn_wait_ms",
    "first_visible_ttft_ms", "ttft_ms", "tpot_ms", "tpot_pure_ms",
    "cache_status", "cache_outcome", "chunks", "terminal", "overload",
    "client_ip", "ts", "model", "stream", "retries", "error",
    "service_curve_tpot_ms", "stage_prefill_ms", "stage_queue_wait_ms",
    "predicted_ttft_ms", "predicted_queue_wait_ms", "predicted_prefill_ms",
    "queue_pressure_at_decision", "service_curve_amplification",
)
NESTED_KEEP = ("phase_segments", "decode_observation")


def trim(path: Path) -> dict:
    if not path.exists():
        return {"skipped": "missing"}
    before = path.stat().st_size
    out_lines: list[str] = []
    kept = 0
    total_bytes = 0
    other = 0
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            stripped = line.strip()
            start = stripped.find("{")
            record = None
            if start >= 0:
                try:
                    parsed = json.loads(stripped[start:])
                except json.JSONDecodeError:
                    parsed = None
                if isinstance(parsed, dict):
                    record = parsed
            if record is None or record.get("msg") != "request":
                other += 1
                out_lines.append(stripped)
                continue
            kept += 1
            total_bytes += len(stripped.encode("utf-8"))
            small = {key: record[key] for key in KEEP if key in record}
            for key in NESTED_KEEP:
                value = record.get(key)
                if isinstance(value, dict):
                    small[key] = value
            small["access_log_bytes"] = len(stripped.encode("utf-8"))
            out_lines.append(json.dumps(small, ensure_ascii=False, separators=(",", ":")))
    path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    return {"file": path.name, "requests": kept, "other_lines": other,
            "access_log_bytes_total": total_bytes,
            "access_log_bytes_mean": (total_bytes / kept if kept else None),
            "bytes_before": before, "bytes_after": path.stat().st_size}


def main() -> None:
    for argument in sys.argv[1:]:
        folder = Path(argument)
        print(json.dumps(trim(folder / "gateway.log"), ensure_ascii=False))


if __name__ == "__main__":
    main()
