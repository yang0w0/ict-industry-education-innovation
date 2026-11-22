"""Recalculate diagnostic budgets from the six archived high-concurrency pairs."""

import hashlib
import json
import math
from pathlib import Path
from statistics import mean


ROOT = Path(__file__).resolve().parents[2]
RUNS = {"mtp2-fd-20261118-a": (1, 2), "mtp2-kv41-20261118-a": (1,)}
INPUT_SHA = "991f2c4dc5905900577ef7e7e4ef491a3923e4f8c97f16b6b711650a464229f9"


def read_json(path):
    return json.loads(path.read_bytes())


def arm(folder, name, level):
    transfer = read_json(folder / "transfer.json")
    extra = read_json(folder / "transfer-extra.json")

    def checked(filename, index):
        key = f"{name}/{filename}"
        data = (folder / key).read_bytes()
        assert hashlib.sha256(data).hexdigest() == index[key], key
        return data

    manifest = json.loads(checked("manifest.json", transfer))
    command = json.loads(checked("native/command.json", transfer))
    metadata = json.loads(checked("safe-export.json", extra))
    filename = "requests-audited.safe.jsonl"
    data = checked(filename, extra)
    assert hashlib.sha256(data).hexdigest() == metadata["files"][filename]["output_sha256"]
    rows = [json.loads(line) for line in data.splitlines()]
    assert len(rows) == metadata["files"][filename]["rows"]
    assert command["input_sha256"] == manifest["input_sha256"] == INPUT_SHA
    assert manifest["concurrency"] == level and manifest["issue_seconds"] == 60
    assert command["resolved"] == {
        "concurrency": level, "duration": 60, "requests": 20000,
        "grace": 240, "format": "raw_payload", "sampling": "sequential",
    }
    assert "--streaming" in command["argv"]
    assert all(row["start_ns"] < row["end_ns"] for row in rows)
    success = [row for row in rows if row["ok"]]
    origin = [row for row in success if row["cache_status"] not in {"HIT", "MERGED"}]
    reuse = [row for row in success if row["cache_status"] in {"HIT", "MERGED"}]
    assert all(row["ttft_ms"] is not None for row in success)
    assert all(row["delivery_tpot_ms"] is not None for row in origin)
    events = [(row["start_ns"], 1) for row in rows] + [(row["end_ns"], -1) for row in rows]
    active = peak = 0
    for _, delta in sorted(events):
        active += delta
        peak = max(peak, active)
    assert peak == level and active == 0
    start = min(row["start_ns"] for row in rows)
    stop = max(row["end_ns"] for row in rows)
    return success, origin, {
        "total": len(rows), "success": len(success), "origin": len(origin),
        "correct_reuse": sum(row["oracle_ok"] is True for row in reuse), "reuse": len(reuse),
        "new_reused": sum(row["kind"] == "new" for row in reuse), "client_peak": peak,
        "drain_rps": len(success) * 1e9 / (stop - start),
        "first_origin_start_ns": min(row["start_ns"] for row in origin),
    }


def p99(values):
    values = sorted(values)
    position = (len(values) - 1) * 0.99
    low, high = math.floor(position), math.ceil(position)
    return values[low] + (position - low) * (values[high] - values[low])


def pair(folder, level, repeat):
    prefix = f"C{level}-{folder.name}-r{repeat}"
    ds, do, direct = arm(folder, prefix + "-D", level)
    gs, go, gateway = arm(folder, prefix + "-G", level)
    for success, origin, counts in [(ds, do, direct), (gs, go, gateway)]:
        counts["ttft_p99_ms"] = p99(row["ttft_ms"] for row in success)
        counts["origin_tpot_mean_ms"] = mean(row["delivery_tpot_ms"] for row in origin)
        counts["origin_tpot_p99_ms"] = p99(row["delivery_tpot_ms"] for row in origin)
    ttft_target = direct["ttft_p99_ms"] * 0.60
    tpot_target = direct["origin_tpot_mean_ms"] * 0.70
    above = [row for row in gs if row["ttft_ms"] > ttft_target]
    origin_above = [row for row in above if row["cache_status"] not in {"HIT", "MERGED"}]
    first_ns = gateway.pop("first_origin_start_ns")
    direct.pop("first_origin_start_ns")
    # An unchanged frozen distribution needs at least this many existing
    # violations moved to or below target, regardless of the interpolated value.
    max_possible_above = len(gs) - 1 - math.floor((len(gs) - 1) * 0.99)
    return {
        "pair": prefix, "D": direct, "G": gateway,
        "ttft_target_ms": ttft_target, "ttft_over_target": len(above),
        "ttft_over_target_origin": len(origin_above),
        "ttft_over_target_origin_first_second": sum(row["start_ns"] < first_ns + 10**9 for row in origin_above),
        "frozen_ttft_samples_to_improve_at_least": max(0, len(above) - max_possible_above),
        "origin_tpot_target_ms": tpot_target,
        "origin_tpot_mean_gap_ms": gateway["origin_tpot_mean_ms"] - tpot_target,
    }


if __name__ == "__main__":
    print(json.dumps([pair(ROOT / "results" / run, level, repeat)
                      for run, repeats in RUNS.items()
                      for repeat in repeats for level in (128, 256)], indent=2))
