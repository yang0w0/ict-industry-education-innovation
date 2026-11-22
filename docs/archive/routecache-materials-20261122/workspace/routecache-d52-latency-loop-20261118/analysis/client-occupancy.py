"""Account for client occupancy in a completed 60-second G window using its audited request times."""
import argparse
import hashlib
import json
from pathlib import Path


def measure(evidence, rung, direct_ttft, direct_tpot, repeat=1, role="G"):
    window = evidence / f"C{rung}-{evidence.name}-r{repeat}-{role}"
    source = window / "requests-audited.safe.jsonl"
    data = source.read_bytes()
    receipt = json.loads((window / "safe-export.json").read_bytes())
    assert hashlib.sha256(data).hexdigest() == receipt["files"][source.name]["output_sha256"]
    rows = [json.loads(line) for line in data.splitlines()]
    assert all(r["ok"] and r["done"] and not r["measurement_errors"] for r in rows)
    start = min(r["start_ns"] for r in rows)
    end = start + 60_000_000_000
    origin_pre = reuse_pre = origin_post = reuse_post = 0
    origins = []
    for r in rows:
        issued, terminal = r["start_ns"], r["end_ns"]
        first = issued + round(r["ttft_ms"] * 1e6)
        assert issued <= first <= terminal
        pre = max(0, min(end, first) - issued)
        post = max(0, min(end, terminal) - first)
        if r["cache_status"] in ("HIT", "MERGED"):
            reuse_pre += pre
            reuse_post += post
        else:
            origin_pre += pre
            origin_post += post
            origins.append(r["delivery_tpot_ms"])
    scale = 1 / (end - start)
    measured = sum(origins) / len(origins)
    target_ttft, target_tpot = direct_ttft * .6, direct_tpot * .7
    # This steady-state scenario leaves the observed request mix and tail distribution fixed.
    # It clips TTFT only below the slowest 1%, and scales origin post-first time uniformly.
    ordered = sorted(rows, key=lambda r: r["ttft_ms"])
    clipped = len(rows) - (len(rows) - 1) // 100
    modeled = []
    for index, r in enumerate(ordered):
        ttft = r["ttft_ms"]
        post = (r["end_ns"] - r["start_ns"]) / 1e6 - ttft
        if r["cache_status"] not in ("HIT", "MERGED"):
            post *= target_tpot / measured
        modeled.append(post + (min(ttft, target_ttft) if index < clipped else ttft))
    total = origin_pre + reuse_pre + origin_post + reuse_post
    avg_active = total * scale
    return {"concurrency": rung, "role": role, "repeat": repeat, "successful": len(rows), "origins": len(origins),
            "mean_active_clients_during_issue": avg_active,
            "mean_clients_before_first_token": (origin_pre + reuse_pre) * scale,
            "mean_clients_before_first_origin": origin_pre * scale,
            "mean_clients_before_first_reuse": reuse_pre * scale,
            "mean_clients_after_first_origin": origin_post * scale,
            "mean_clients_after_first_reuse": reuse_post * scale,
            "origin_fraction_of_occupied_client_time": (origin_pre + origin_post) / total,
            "target_ttft_p99_ms": target_ttft, "target_mean_origin_tpot_ms": target_tpot,
            "observed_admissions_per_s": sum(r["start_ns"] < end for r in rows) / 60,
            "observed_completions_per_s": sum(r["end_ns"] <= end for r in rows) / 60,
            "scenario_steady_completions_per_s": avg_active * 1000 * len(rows) / sum(modeled)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("summary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--paired", action="store_true")
    args = parser.parse_args()
    pairs = json.loads(args.summary.read_bytes())["pairs"]
    rows = []
    for p in pairs:
        expected = f"C{p['concurrency']}-{args.evidence.name}-r{args.repeat}"
        if set(p["windows"]) != {f"{expected}-D", f"{expected}-G"}:
            raise ValueError("Summary belongs to a different job or repetition")
        for role in (("D", "G") if args.paired else ("G",)):
            rows.append(measure(args.evidence, p["concurrency"], p["arms"]["D"]["ttft_p99_ms"],
                                p["arms"]["D"]["origin_tpot_mean_ms"], args.repeat, role))
    out = {"issue_seconds": 60, "windows": rows, "scenario_scope":
           "Steady-state estimate at observed average concurrency and fixed mix. Preserve slowest 1% TTFT, "
           "cap all other TTFT at target, and scale origin post-first durations in proportion to target mean "
           "TPOT. This estimate is not a measured RPS, formal admission bound or prediction of a scheduler."}
    args.output.write_text(json.dumps(out, indent=2, allow_nan=False), encoding="utf-8")
