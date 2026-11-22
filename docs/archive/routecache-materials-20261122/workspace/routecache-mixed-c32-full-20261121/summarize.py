"""Recompute mixed-workload metrics from the paired request ledgers."""

from collections import Counter, defaultdict
import json
from math import ceil
from pathlib import Path
from statistics import mean
import sys


def ttft(rows):
    times = sorted(row["ttft_ms"] for row in rows if row["ok"])
    return {
        key: times[ceil(p * len(times)) - 1] if times else None
        for key, p in (("p50_ms", .5), ("p95_ms", .95), ("p99_ms", .99))
    }


def group_keys(row):
    shape = row["shape"]
    return (
        "all",
        "repeat" if row["repeat"] else "new",
        f"input_{shape['length']}",
        f"output_{shape['output']}",
        f"prefix_{shape['locality']}",
    )


def describe(rows, elapsed):
    groups = defaultdict(list)
    for row in rows:
        for group in group_keys(row):
            groups[group].append(row)
    valid = [row for row in rows if row["ok"]]
    return {
        "issued": len(rows), "completed": len(valid), "correct": sum(row["code_correct"] for row in rows),
        "timeouts": sum(row["timeout"] for row in rows),
        "failures": dict(Counter(row.get("error", "unknown") for row in rows if not row["ok"])),
        "new_wrong_reuse": sum(not row["repeat"] and (
            row["response_hit"] or row.get("cache_status") in ("HIT", "MERGED")
        ) for row in rows),
        "exact_hits": sum(row["ok"] and row["repeat"] and row["response_hit"] for row in rows),
        "cached_prefix_origin": sum(row["cached_tokens"] > 0 and bool(row["origin"]) for row in valid),
        "rps": len(valid) / elapsed, "elapsed_s": elapsed, "ttft": ttft(rows),
        "strata": {
            group: {"issued": len(items), "completed": sum(row["ok"] for row in items), **ttft(items)}
            for group, items in groups.items()
        },
    }


def compare(direct, gateway):
    groups = defaultdict(list)
    for a, b in zip(direct, gateway):
        assert a["ordinal"] == b["ordinal"] and a["payload_sha256"] == b["payload_sha256"]
        assert group_keys(a) == group_keys(b)
        for group in group_keys(a):
            groups[group].append((a, b))
    result = {}
    for group, pairs in groups.items():
        common = [(a, b) for a, b in pairs if a["ok"] and b["ok"]]
        origin = [(a, b) for a, b in common if a["origin"] and b["origin"]
                  and a["completion_tokens"] == b["completion_tokens"]]
        d, g = ttft([a for a, _ in common]), ttft([b for _, b in common])
        dm = mean(a["tpot_ms"] for a, _ in origin) if origin else None
        gm = mean(b["tpot_ms"] for _, b in origin) if origin else None
        result[group] = {
            "matched": len(pairs), "both_completed": len(common), "both_origin": len(origin),
            "d_ttft": d, "g_ttft": g,
            "ttft_p99_ratio": g["p99_ms"] / d["p99_ms"] if d["p99_ms"] else None,
            "d_tpot_ms": dm, "g_tpot_ms": gm, "tpot_ratio": gm / dm if dm else None,
        }
    return result


def read_ledger(folder, arm):
    with (folder / f"{arm}-requests.safe.jsonl").open(encoding="utf-8") as source:
        return sorted(map(json.loads, source), key=lambda row: row["ordinal"])


if __name__ == "__main__":
    source = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent)
    state = json.loads((source / "results.safe.json").read_bytes())
    d, g = (read_ledger(source, arm) for arm in ("D", "G"))
    for label, rows in (("D", d), ("G", g)):
        arm = state["arms"][label]
        assert all(arm[key] == value for key, value in describe(rows, arm["elapsed_s"]).items())
    paired = compare(d, g)
    assert state["comparison"] == paired
    print(json.dumps(paired, indent=2))
