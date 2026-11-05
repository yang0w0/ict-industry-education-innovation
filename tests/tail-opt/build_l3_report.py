#!/usr/bin/env python3
"""Build the L3 hit-rate report from one or more evidence directories.

Every number in the report is computed here from the raw per-request CSV, the
gateway access log and the independent audit, so the report can be re-derived
from the evidence without trusting the summary that the run wrote.

  python tests/tail-opt/build_l3_report.py --evidence <dir> [--evidence <dir> ...]
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ORDINAL = re.compile(r"^(?:(?:高频)?问答)?第\s*([0-9]+)\s*题[:：]\s*")
SUBJECT = re.compile(r"「([^「」\r\n]+)」")
PREFIXES = ["想请教一下，", "帮我看下，", "请教一下，", "问一下，", "咨询一下，", "麻烦问下，", "想了解一下，", "请帮忙，", "麻烦", "劳驾"]
SUFFIXES = ["谢谢。", "多谢。", "麻烦你了。", "感谢。", "辛苦了。", "拜托了。", "有劳。"]


def canonical(question: str) -> str:
    """Mirror internal/cache.semanticSummaryRequest's canonical model question."""
    query = question.strip()
    for prefix in PREFIXES:
        if query.startswith(prefix):
            query = query[len(prefix):]
            break
    for suffix in SUFFIXES:
        if query.endswith(suffix):
            query = query[: -len(suffix)].strip()
            break
    ordinal = ""
    m = ORDINAL.match(query)
    if m:
        ordinal = m.group(1)
        query = query[m.end():]
    quotes = SUBJECT.findall(query)
    if len(quotes) != 1:
        return "RAW:" + query
    return f"第 {ordinal} 题：请简要说明「{quotes[0]}」的3个要点。" if ordinal else f"请简要说明「{quotes[0]}」的3个要点。"


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def percentile(values: list[float], p: float):
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * p
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return ordered[lo] * (1 - frac) + ordered[hi] * frac


def mean(values: list[float]):
    return sum(values) / len(values) if values else None


def pack(rows: list[dict]) -> dict:
    ttfts, tpots = [], []
    for r in rows:
        raw = r.get("first_content_elapsed_ns") or ""
        visible = r.get("first_visible_content_ttft_ms") or ""
        if raw:
            ttfts.append(int(raw) / 1e6)
        elif visible:
            ttfts.append(float(visible))
        first = r.get("first_content_elapsed_ns") or ""
        last = r.get("last_content_elapsed_ns") or ""
        try:
            completion = int(r.get("completion_tokens") or "0")
        except ValueError:
            completion = 0
        if first and last and completion > 1:
            tpots.append((int(last) - int(first)) / 1e6 / (completion - 1))
    return {
        "count": len(rows),
        "ttft_observed": len(ttfts),
        "ttft_mean_ms": mean(ttfts),
        "ttft_p99_ms": percentile(ttfts, 0.99),
        "tpot_observed": len(tpots),
        "tpot_mean_ms": mean(tpots),
        "tpot_p99_ms": percentile(tpots, 0.99),
    }


def miss_tail(rows: list[dict], classes: dict[int, str], fraction: float = 0.01) -> dict:
    """The slowest 1% of MISS requests, selected from the formal CSV itself."""
    observed = []
    for r in rows:
        raw = r.get("first_content_elapsed_ns") or ""
        visible = r.get("first_visible_content_ttft_ms") or ""
        if raw:
            observed.append((int(raw) / 1e6, r))
        elif visible:
            observed.append((float(visible), r))
    if not observed:
        return {"samples": 0, "population": len(rows)}
    observed.sort(key=lambda kv: -kv[0])
    take = max(1, int(len(observed) * fraction))
    top = observed[:take]
    input_classes: Counter = Counter()
    nodes: Counter = Counter()
    for _, r in top:
        try:
            index = int(r.get("trace_index") or r.get("index") or "-1")
        except ValueError:
            index = -1
        input_classes[classes.get(index, "unspecified")] += 1
        nodes[r.get("backend_id") or ""] += 1
    return {
        "samples": len(top),
        "population": len(rows),
        "slowest_1pct_ttft_max_ms": top[0][0],
        "input_class": dict(input_classes),
        "nodes": dict(nodes),
    }


def analyse(evidence: Path) -> dict:
    arm_dirs = [p for p in evidence.iterdir() if p.is_dir() and (p / "measured" / "requests.csv").exists()]
    if not arm_dirs:
        raise SystemExit(f"no measured arm under {evidence}")
    arm_dir = arm_dirs[0]
    protocol = json.loads((evidence / "protocol.json").read_text(encoding="utf-8"))
    label = arm_dir.name
    label_file = evidence / "label.json"
    if label_file.exists():
        label = json.loads(label_file.read_text(encoding="utf-8")).get("label", label)

    rows = list(csv_rows(arm_dir / "measured" / "requests.csv"))
    formal = [r for r in rows if r.get("request_state") != "outside_send_window" and r.get("warmup") != "true"]
    formal.sort(key=lambda r: int(r["trace_index"]))
    success = [r for r in formal if r.get("status_code") == "200"]

    trace = {int(r["i"]): r for r in load_jsonl(evidence / "measured.jsonl")}
    warm = load_jsonl(evidence / "warm.jsonl")
    corpus = load_jsonl(arm_dir / "independent-corpus.jsonl")
    warm_canon = {canonical(r["prompt"]) for r in warm}
    corpus_canon = {canonical(r["messages"][1]["content"]) for r in corpus}

    # Per-request semantic reasons come from the gateway access log.
    reasons: dict[str, str] = {}
    log_path = arm_dir / "gateway.log"
    if log_path.exists():
        with log_path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                rid = d.get("request_id")
                if rid and "semantic_reason" in d:
                    reasons[rid] = d.get("semantic_reason") or ""

    answered: set[str] = set()
    cats = Counter()
    reason_by_class: dict[str, Counter] = defaultdict(Counter)
    row_canon: dict[int, str] = {}
    row_preseeded: dict[int, bool] = {}
    for r in formal:
        tr = trace.get(int(r["trace_index"]))
        canon = canonical(tr["prompt"]) if tr else ""
        reason = reasons.get(r.get("request_id"), "")
        hit = r.get("cache_status") in {"HIT", "MERGED"}
        row_canon[int(r["trace_index"])] = canon
        row_preseeded[int(r["trace_index"])] = canon in warm_canon or canon in corpus_canon
        if r.get("kind") == "new":
            cats["new_request"] += 1
            reason_by_class["new_request"][reason] += 1
            continue
        if canon in answered:
            bucket = "repeat_self_populated"
        elif canon in warm_canon or canon in corpus_canon:
            bucket = "repeat_preseeded"
        else:
            bucket = "repeat_no_prior_answer"
        cats[bucket] += 1
        reason_by_class[bucket][reason] += 1
        if hit:
            cats[bucket + "_hit"] += 1
        if r.get("status_code") == "200":
            answered.add(canon)

    hits = [r for r in success if r.get("cache_status") in {"HIT", "MERGED"}]
    misses = [r for r in success if r.get("cache_status") == "MISS"]
    repeats = [r for r in success if r.get("kind") != "new"]
    hittable = cats["repeat_self_populated"] + cats["repeat_preseeded"]

    pressure_before = json.loads((arm_dir / "pressure-before.json").read_text(encoding="utf-8"))
    pressure_after = json.loads((arm_dir / "pressure-after.json").read_text(encoding="utf-8"))
    delta = {k: pressure_after.get(k, 0) - pressure_before.get(k, 0)
             for k in ("offered", "accepted", "success", "completed", "reject_429", "timeout_503", "client_499", "other_fail")}
    cache_after = json.loads((arm_dir / "cache-after.json").read_text(encoding="utf-8"))
    audit_path = arm_dir / "independent-audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.exists() else {}

    upstream = {}
    for name in ("mock-1.log", "mock-2.log", "mock-3.log", "mock-4.log"):
        path = arm_dir / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        upstream[name] = {"requests_served": text.count('"event":"mock_request_stages"')}
    upstream_total = sum(v["requests_served"] for v in upstream.values())

    classes = {}
    trace_path = evidence / "measured.jsonl"
    for line in trace_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        classes[int(row["i"])] = row.get("input_class") or "unspecified"

    return {
        "evidence_directory": str(evidence),
        "label": label,
        "arm": arm_dir.name,
        "protocol": protocol,
        "counts": {
            "rows_in_csv": len(rows),
            "formal_requests": len(formal),
            "success": len(success),
            "failed": len(formal) - len(success),
            "hits": len(hits),
            "misses": len(misses),
            "repeats": len(repeats),
            "new_requests": cats["new_request"],
        },
        "hit_rates": {
            "all_requests_pct": 100.0 * len(hits) / len(formal) if formal else 0.0,
            "repeat_requests_pct": 100.0 * len(hits) / len(repeats) if repeats else 0.0,
            "hittable_repeats_pct": 100.0 * len(hits) / hittable if hittable else 0.0,
            "hittable_repeats_n": hittable,
            "new_requests_pct": 100.0 * sum(1 for r in success if r.get("kind") == "new"
                                            and r.get("cache_status") in {"HIT", "MERGED"}) / max(1, cats["new_request"]),
        },
        "request_categories": dict(cats),
        "miss_reasons_by_class": {k: dict(v) for k, v in reason_by_class.items()},
        "miss_reasons_total": dict(Counter(reasons.values())),
        "timing": {
            "all": pack(success),
            "hit": pack(hits),
            "miss": pack(misses),
        },
        "pressure_delta": delta,
        "upstream_logs": upstream,
        "upstream_requests_total_including_warmup_and_preheat": upstream_total,
        "upstream_requests_in_formal_window": len(misses),
        "upstream_saving_vs_all_requests": len(formal) - len(misses),
        "l3_stats": cache_after.get("semantic_l3", {}),
        "audit": {
            "audit_passed": audit.get("audit_passed"),
            "new_false_hits": audit.get("new_false_hits"),
            "answer_source_mismatches": audit.get("answer_source_mismatches"),
            "pressure_matches_client": audit.get("pressure_matches_client"),
            "all_tpot_coverage": audit.get("all_tpot_coverage"),
            "kinds_ratio": audit.get("kinds_ratio"),
            "offered_per_send_second": audit.get("offered_per_send_second"),
            "send_span_seconds": audit.get("send_span_seconds"),
            "formal_miss_tail": audit.get("formal_miss_tail") or miss_tail(misses, classes),
        },
        "formal_csv_rows": len(formal),
        "rows_compact": [
            (int(r["trace_index"]), r.get("kind") or "", r.get("cache_status") in {"HIT", "MERGED"},
             (int(r["first_content_elapsed_ns"]) / 1e6) if r.get("first_content_elapsed_ns") else
             (float(r["first_visible_content_ttft_ms"]) if r.get("first_visible_content_ttft_ms") else None),
             row_canon.get(int(r["trace_index"]), ""),
             bool(row_preseeded.get(int(r["trace_index"]), False)))
            for r in formal
        ],
    }


def csv_rows(path: Path) -> list[dict]:
    import csv
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def common_prefix(entries: list[dict]) -> dict:
    """Recompute every group over the **same** prefix of the frozen trace.

    A cache hit returns immediately, so the closed-loop client cycles faster
    and a group with more hits naturally sends more requests inside the same
    60 second window. Comparing whole-window hit rates therefore compares
    different slices of the trace. This recomputes the metrics on the prefix
    every group actually covered, which is the apples-to-apples number.
    """
    counts = [len(e["rows_compact"]) for e in entries]
    limit = min(counts)
    out = {"prefix_rows": limit, "groups": []}
    for e in entries:
        rows = e["rows_compact"][:limit]
        hits = sum(1 for r in rows if r[2])
        repeats = [r for r in rows if r[1] != "new"]
        repeat_hits = sum(1 for r in repeats if r[2])
        new_hits = sum(1 for r in rows if r[1] == "new" and r[2])
        # Replay the "an answer for this canonical question already exists"
        # bookkeeping inside the prefix only, mirroring analyse().
        answered: set[str] = set()
        hittable = 0
        hittable_hits = 0
        for r in rows:
            if r[1] == "new":
                continue
            canon, preseeded = r[4], r[5]
            if canon in answered or preseeded:
                hittable += 1
                if r[2]:
                    hittable_hits += 1
            answered.add(canon)
        out["groups"].append({
            "label": e.get("label", e["arm"]),
            "rows": len(rows),
            "hits": hits,
            "hit_rate_pct": 100.0 * hits / len(rows) if rows else 0.0,
            "repeat_rows": len(repeats),
            "repeat_hits": repeat_hits,
            "repeat_hit_rate_pct": 100.0 * repeat_hits / len(repeats) if repeats else 0.0,
            "hittable_repeats": hittable,
            "hittable_repeat_hits": hittable_hits,
            "hittable_repeat_hit_rate_pct": 100.0 * hittable_hits / hittable if hittable else 0.0,
            "new_false_hits": new_hits,
            # Every MISS is one upstream request; every HIT saves one.
            "upstream_requests": len(rows) - hits,
            "upstream_saved": hits,
        })
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", action="append", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    report = []
    for item in args.evidence:
        report.append(analyse(Path(item)))
    report[0]["common_prefix"] = common_prefix(report)
    for entry in report:
        entry.pop("rows_compact", None)
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for entry in report:
        counts = entry["counts"]
        rates = entry["hit_rates"]
        print(f"\n=== {entry['evidence_directory']} ({entry['arm']}) ===")
        print(f"  formal={counts['formal_requests']} success={counts['success']} failed={counts['failed']} hits={counts['hits']}")
        print(f"  hit rate all={rates['all_requests_pct']:.2f}%  repeat={rates['repeat_requests_pct']:.2f}%  "
              f"hittable-repeat={rates['hittable_repeats_pct']:.2f}% (n={rates['hittable_repeats_n']})")
        print(f"  miss reasons: {entry['miss_reasons_total']}")
        timing = entry["timing"]
        for key in ("all", "hit", "miss"):
            t = timing[key]
            print(f"  {key:5} TTFT mean={t['ttft_mean_ms']} p99={t['ttft_p99_ms']} | TPOT mean={t['tpot_mean_ms']} p99={t['tpot_p99_ms']}")
        print(f"  pressure delta: {entry['pressure_delta']}")
        print(f"  audit: {entry['audit']}")


if __name__ == "__main__":
    main()
