"""Measure how many requests must improve under optimistic trace-replay assumptions."""

import argparse
from itertools import accumulate
import json
from math import ceil
from pathlib import Path
from statistics import mean

from replay import ARCHIVE, LONG, distribution, load_trace, sha256, stage


def p99(values):
    return distribution(values)["p99"]


def tpot_budget(direct, gateway, ratio):
    ordered = sorted(gateway, reverse=True)
    reference, observed = mean(direct), mean(gateway)
    target = reference * ratio
    needed = max(0., (observed - target) * len(ordered))
    smallest_nonzero = ordered[-1]
    top = {}
    for pct in (1, 5, 10, 20):
        tail = ceil(pct * len(ordered) / 100)
        top[str(pct)] = dict(requests=tail, mean_if_zero=sum(ordered[tail:]) / len(ordered),
                             mean_if_equal_to_observed_min=(sum(ordered[tail:]) + tail * smallest_nonzero) / len(ordered))

    def optimally_changed(floor):
        if needed == 0:
            return 0
        return next((i for i, total in enumerate(accumulate(v - floor for v in ordered), 1) if total >= needed), None)

    lo, hi = 0., ordered[0]
    for _ in range(40):
        mid = (lo + hi) / 2
        if mean(min(v, mid) for v in ordered) <= target:
            lo = mid
        else:
            hi = mid
    return dict(samples=len(ordered), direct_mean=reference, gateway_mean=observed, target=target,
                aggregate_per_request_tpot_reduction_needed=needed, fastest_gateway_tpot=smallest_nonzero,
                min_requests_if_zero=optimally_changed(0), min_requests_if_equal_to_observed_min=optimally_changed(smallest_nonzero),
                largest_uniform_tpot_ceiling=lo, top_tail_scenarios=top)


def c64_decode(archive):
    root = archive / "results" / LONG
    hashes = {name: digest for digest, name in (line.split(maxsplit=1) for line in
              (root / "SHA256SUMS.txt").read_text(encoding="utf-8-sig").splitlines())}
    inputs = set()
    for role in "DG":
        command = root / f"{role}-native-command.safe.json"
        if sha256(command) != hashes[command.name]:
            raise ValueError(f"Command hash changed: {command.name}")
        inputs.add(json.loads(command.read_bytes())["input_sha256"])
    if len(inputs) != 1:
        raise ValueError("Direct and gateway did not use the same fixed inputs")
    direct, *_ = load_trace(root, "D", hashes, 20_000)
    gateway, *_ = load_trace(root, "G", hashes, 20_000)
    indexed = {r["session_number"]: r for r in gateway}
    paired = [(a, indexed[a["session_number"]]) for a in direct if a["group"] == "origin"
              and indexed[a["session_number"]]["group"] == "origin"]
    if any(a["input_kind"] != b["input_kind"] or stage(a, "tpot") is None or stage(b, "tpot") is None for a, b in paired):
        raise ValueError("Missing or mismatched origin TPOT sample")
    d, g = ([stage(row[role], "tpot") for row in paired] for role in (0, 1))
    return dict(input_sha256=next(iter(inputs)), D_trace_sha256=hashes["D-requests.safe.jsonl.gz"],
                G_trace_sha256=hashes["G-requests.safe.jsonl.gz"],
                budgets={"30pct": tpot_budget(d, g, .70), "20pct": tpot_budget(d, g, .80)})


def opening_budget(archive, concurrency):
    job = "mtp3-kv45-ka-20261118-a"
    receipt_path = archive / "acceptance" / f"{job}-diagnostic.json"
    receipt = json.loads(receipt_path.read_bytes())
    pair = receipt["tiers"][f"C{concurrency}"]["pairs"][1]
    arm = f"{pair['pair']}-G"
    name = f"{arm}/requests-audited.safe.jsonl"
    file = archive / "results" / job / name
    digest = sha256(file)
    if digest != receipt["sha256"][name]:
        raise ValueError(f"Original request export hash changed: {name}")
    with file.open(encoding="utf-8") as source:
        all_rows = [json.loads(line) for line in source]
    rows = sorted((r for r in all_rows if r["ok"] is True), key=lambda r: r["start_ns"])
    ttft = [r["ttft_ms"] for r in rows]
    if abs(p99(ttft) - pair["arms"]["G"]["flat"]["ttft_p99_ms"]) > 1e-6:
        raise ValueError("Per-request TTFT does not reconcile with the pair receipt")
    first_start = min(r["start_ns"] for r in all_rows)
    first_end = min(r["end_ns"] for r in rows)
    initial = [r for r in rows if r["start_ns"] < first_end]
    post_first_second = [r["ttft_ms"] for r in rows if r["start_ns"] - first_start >= 1_000_000_000]
    opening_origins = sum(r.get("cache_status") != "HIT" for r in initial)
    native_slots = pair["native_slots"]
    thresholds = {"40pct": .60 * pair["arms"]["D"]["flat"]["ttft_p99_ms"],
                  "30pct": .70 * pair["arms"]["D"]["flat"]["ttft_p99_ms"]}
    phases = archive / "analysis" / f"mtp3-kv45-ka-r2-C{concurrency}-G.json"
    tail = json.loads(phases.read_bytes())["slowest_one_pct"]
    return dict(pair=pair["pair"], request_export_sha256=digest, phase_summary_sha256=sha256(phases),
                native_slots=native_slots, successful_requests=len(rows), failed_requests=len(all_rows) - len(rows),
                opening_before_first_client_completion=len(initial), opening_origins=opening_origins,
                opening_origins_exceeding_simultaneous_native_capacity=max(0, opening_origins - native_slots),
                first_client_completion_since_issue_ms=(first_end - first_start) / 1e6,
                full_ttft_p99_ms=p99(ttft), thresholds_ms=thresholds,
                only_first_second_ideal_zero_p99_ms=p99(post_first_second + [0.] * (len(rows) - len(post_first_second))),
                after_first_second=dict(samples=len(post_first_second), p99=p99(post_first_second),
                                        misses={k: sum(v > t for v in post_first_second) for k, t in thresholds.items()}),
                slowest_one_pct_phase_ms={k: tail["phase_segments_ms"].get(k) for k in ("queue_wait_ms", "first_token_ms")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = dict(scope="Fixed observations and ideal per-request reductions; no rerun of alternative dispatch or hardware.",
                  c64_decode=c64_decode(args.archive),
                  high_concurrency={f"C{n}": opening_budget(args.archive, n) for n in (128, 256)})
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
