"""Recompute the Mock windows and match identical original inputs."""

from collections import Counter, defaultdict
import json
from math import ceil
from pathlib import Path
from statistics import mean


def read_rows(path):
    with path.open(encoding="utf-8") as source:
        return sorted(map(json.loads, source), key=lambda item: item["ordinal"])


def percentile(values, probability):
    values = sorted(values)
    return values[ceil(probability * len(values)) - 1] if values else None


def ttft(rows):
    times = [r["first_ms"] for r in rows if r["ok"]]
    return {f"p{int(p*100)}_ms": percentile(times, p) for p in (.5, .95, .99)}


def keys(row):
    cohort = "semantic" if row["kind"] == "semantic" else "new"
    return {"all", cohort, row["kind"], f"input_{row['length']}",
            f"output_{row['output']}", f"prefix_{row['locality']}"}


def cached(row):
    return row["cache_status"] in ("HIT", "MERGED") or row["layer"] in ("L1", "L2", "L3")


def counts(rows):
    positive = [r for r in rows if r["kind"] == "semantic"]
    scoped = [r for r in positive if r["locality"] != "cold"]
    return {"issued": len(rows), "successful": sum(r["ok"] for r in rows),
            "correct": sum(r["correct"] for r in rows), "semantic_issued": len(positive),
            "scoped_semantic_issued": len(scoped),
            "correct_scoped_l3": sum(r["layer"] == "L3" and r["ok"] for r in scoped),
            "new_false_reuse": sum(r["kind"] != "semantic" and cached(r) for r in rows),
            "cold_scope_reuse": sum(r["locality"] == "cold" and cached(r) for r in positive),
            "hit_layers": dict(Counter(r["layer"] or r["cache_status"] for r in rows if cached(r)))}


def describe(rows, elapsed):
    groups = defaultdict(list)
    for row in rows:
        for group in keys(row):
            groups[group].append(row)
    valid = [row for row in rows if row["ok"]]
    tpots = [r["tpot_ms"] for r in valid if r["tpot_ms"] is not None]
    return {**counts(rows), "elapsed_s": elapsed, "rps_with_drain": len(valid) / elapsed,
            "ttft": ttft(rows), "origin_tpot_mean_ms": mean(tpots) if tpots else None,
            "errors": dict(Counter(row.get("error", "answer_or_protocol") for row in rows if not row["ok"])),
            "strata": {name: {**counts(items), "ttft": ttft(items)} for name, items in sorted(groups.items())}}


def compare(a, b):
    groups = defaultdict(list)
    for d, g in zip(a, b):
        assert (d["ordinal"],d["body_sha256"]) == (g["ordinal"],g["body_sha256"])
        assert keys(d) == keys(g)
        for name in keys(d):
            groups[name].append((d, g))
    result = {}
    for name, pairs in sorted(groups.items()):
        common = [(d,g) for d,g in pairs if d["ok"] and g["ok"]]
        origins = [(d,g) for d,g in common if d["tpot_ms"] is not None and g["tpot_ms"] is not None
                   and d["completion_units"] == g["completion_units"]]
        d_ttft = ttft([a for a,_ in common])
        g_ttft = ttft([b for _,b in common])
        d_tpot = mean(a["tpot_ms"] for a,_ in origins) if origins else None
        g_tpot = mean(b["tpot_ms"] for _,b in origins) if origins else None
        result[name] = {
            "matched": len(pairs), "completed_both": len(common), "common_origins": len(origins),
            "d_ttft": d_ttft, "g_ttft": g_ttft, "d_tpot_ms": d_tpot, "g_tpot_ms": g_tpot,
            "ttft_ratio": g_ttft["p99_ms"] / d_ttft["p99_ms"] if d_ttft["p99_ms"] else None,
            "tpot_ratio": g_tpot / d_tpot if d_tpot else None,
        }
    return result


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    receipt = json.loads((root / "results.safe.json").read_bytes())
    assert receipt["status"] == "COMPLETED"
    arms = [read_rows(root / name / "requests.safe.jsonl") for name in ("D","G")]
    for name, rows in zip(("D","G"), arms, strict=True):
        arm = receipt["arms"][name]
        assert all(arm[key] == val for key,val in describe(rows, arm["elapsed_s"]).items())
    assert receipt["pair"] == compare(*arms)
    print(json.dumps(receipt["pair"]["all"], indent=2))
