"""Compute configured TPOT bounds at the trace's observed origin throughput."""

import argparse
import json
from math import ceil
from pathlib import Path

from mock_joint_ab import HARNESS, load
from replay import sha256


def bound(window, fast, slow_interval, units):
    duration = window["native"]["duration_s"]
    n = window["full"]["n"]
    n_origins = window["full"]["origin_tpot_ms"]["n"]
    if n_origins <= 0 or duration <= 0 or sum(window["full"]["nodes"].values()) != n_origins:
        raise ValueError("Origin throughput denominator does not reconcile")
    parameters = fast[0][2:]
    if any(node[2:] != parameters for node in fast):
        raise ValueError("This bound assumes equal per-origin timing on the two fast nodes")
    prefill, interval = parameters
    service_s = (prefill + (units - 1) * interval) / 1000
    late_slots = n - ceil(.99 * n)
    # An entry at occupancy 21 incurs 200 ms of injected queue. With the
    # 120 ms base prefill it cannot appear in the <300 ms group. Good fast
    # arrivals alone cannot exceed occupancy 20, even if some late ones do.
    max_fast_without_queue = len(fast) * 16 * duration / service_s
    max_fast_with_ttft_target = len(fast) * 20 * duration / service_s + late_slots

    def lower_limit(fast_count):
        minimum_slow = max(0, 1 - fast_count / n_origins)
        return {"minimum_slow_fraction": minimum_slow,
                "configured_tpot_mean_lower_ms": interval + (slow_interval - interval) * minimum_slow,
                "configured_tpot_p99_lower_ms": slow_interval if fast_count < ceil(.99 * n_origins) else interval}

    return {"requests": n, "origin_requests": n_origins, "origin_rps_including_drain": n_origins / duration,
            "observed_origin_tpot_mean_ms": window["full"]["origin_tpot_ms"]["mean"],
            "observed_slow_fraction": 1 - sum(window["full"]["nodes"].get(node[0], 0) for node in fast) / n_origins,
            "fast_service_lower_s": service_s, "allowed_late_under_nearest_rank_300ms": late_slots,
            "without_injected_queue": lower_limit(max_fast_without_queue),
            "with_at_least_99pct_ttft_under_300ms": lower_limit(max_fast_with_ttft_target)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, action="append", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    runner_path = HARNESS / "run.py"
    runner = load("run", runner_path)
    if runner_path.read_text("utf-8").count("delay_ms = min(1500, max(0, active - 16) * 40)") != 1:
        raise ValueError("Archived injected delay passed to the bound changed")
    fast = [node for node in runner.NODES if node[2:] == (120, 8)]
    slow = [node for node in runner.NODES if node[2:] == (260, 14)]
    if len(fast) != 2 or len(slow) != 2 or runner.UNITS != 24:
        raise ValueError("The frozen four-node pacing differs")
    windows, pins = {}, {str(runner_path): sha256(runner_path)}
    for path in args.audit:
        record = json.loads(path.read_bytes())
        pins[str(path.resolve())] = sha256(path)
        for name, window in record["windows"].items():
            windows[f"{path.parent.name}/{name}"] = bound(window, fast, slow[0][3], runner.UNITS)
    result = {"scope": "ideal configured emission schedule, fixed observed origin throughput, same input and fixture",
              "fastest_configured_interval_ms": fast[0][3], "pins": pins, "windows": windows}
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")
    print(args.out)


if __name__ == "__main__":
    main()
