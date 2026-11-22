"""Measure first-token clustering among successful requests to each origin replica."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
from statistics import mean, median


def summarize(values):
    return {
        "requests": len(values),
        "mean_ttft_ms": mean(values) if values else None,
        "p50_ttft_ms": median(values) if values else None,
    }


def first_token_clusters(records, gap_ms=15):
    if not math.isfinite(gap_ms) or gap_ms <= 0:
        raise ValueError("gap_ms must be finite and positive")

    points_by_replica = defaultdict(list)
    unmeasurable = 0
    for row in records:
        if not row.get("success") or not row.get("origin"):
            continue
        replica, start, ttft = row.get("backend"), row.get("start"), row.get("ttft_ms")
        if (not replica or not isinstance(start, int) or not isinstance(ttft, (int, float))
                or not math.isfinite(ttft) or ttft < 0):
            unmeasurable += 1
            continue
        points_by_replica[replica].append((start + round(ttft * 1_000_000), ttft))

    buckets = {"1": [], "2-4": [], "5+": []}
    segments = defaultdict(lambda: [[], []])
    gap_ns = round(gap_ms * 1_000_000)
    first_ns = min((t for points in points_by_replica.values() for t, _ in points), default=0)
    cluster_count = 0
    max_span_ns = 0
    for points in points_by_replica.values():
        points.sort()
        start = 0
        for end in range(1, len(points) + 1):
            if end < len(points) and points[end][0] - points[end - 1][0] <= gap_ns:
                continue
            size = end - start
            bucket = "1" if size == 1 else "2-4" if size < 5 else "5+"
            cluster_count += 1
            max_span_ns = max(max_span_ns, points[end - 1][0] - points[start][0])
            for first_token_ns, ttft in points[start:end]:
                buckets[bucket].append(ttft)
                segment = (first_token_ns - first_ns) // 10_000_000_000
                segments[segment][size >= 5].append(ttft)
            start = end

    measured = sum(len(values) for values in buckets.values())
    by_window = []
    for window, (uncrowded, crowded) in sorted(segments.items()):
        by_window.append({
            "start_seconds": window * 10,
            "end_seconds": (window + 1) * 10,
            "crowded_request_share": len(crowded) / (len(uncrowded) + len(crowded)),
            "crowded": summarize(crowded),
            "uncrowded": summarize(uncrowded),
        })
    return {
        "grouped_by": "backend",
        "adjacent_gap_ms": gap_ms,
        "segment_clock": "first-token time relative to earliest measured origin first token",
        "requests": measured,
        "unmeasurable_origin_requests": unmeasurable,
        "clusters": cluster_count,
        "max_cluster_span_ms": max_span_ns / 1_000_000,
        "crowded_request_share": len(buckets["5+"]) / measured if measured else None,
        "cluster_size_buckets": {key: summarize(values) for key, values in buckets.items()},
        "ten_second_windows": by_window,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requests", type=Path)
    parser.add_argument("--gap-ms", type=float, default=15)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with args.requests.open(encoding="utf-8-sig") as source:
        result = first_token_clusters((json.loads(line) for line in source if line.strip()), args.gap_ms)
    rendered = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
