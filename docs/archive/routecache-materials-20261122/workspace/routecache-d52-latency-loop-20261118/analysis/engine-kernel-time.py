"""Aggregate GPU kernels from a single job-owned native Torch profiler trace."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path


def summarize(events):
    durations, calls = Counter(), Counter()
    intervals = defaultdict(list)
    for event in events:
        if event.get("ph") != "X" or str(event.get("cat", "")).lower() != "kernel":
            continue
        metadata = event.get("args") or {}
        device = metadata.get("device", event.get("pid"))
        start, duration, name = event.get("ts"), event.get("dur"), event.get("name")
        if (type(start) not in (float, int) or type(duration) not in (float, int) or
                not math.isfinite(start) or not math.isfinite(duration) or duration < 0 or
                not isinstance(name, str) or not name or device is None):
            raise ValueError("Invalid native kernel event")
        intervals[device].append((start, start + duration))
        durations[name] += duration
        calls[name] += 1
    if not intervals:
        raise ValueError("Trace has no measured CUDA kernel events")
    devices = {}
    for device, spans in intervals.items():
        spans.sort()
        left, right = spans[0]
        total = 0.0
        for start, end in spans[1:]:
            if start > right:
                total += right - left
                left, right = start, end
            else:
                right = max(right, end)
        union = total + right - left
        covered = max(e for _, e in spans) - spans[0][0]
        devices[str(device)] = {"kernel_count": len(spans), "kernel_union_ms": union / 1000,
                                "first_to_last_kernel_ms": covered / 1000,
                                "union_fraction": union / covered if covered else None}
    total_us = sum(durations.values())
    return {"kernel_calls": sum(calls.values()), "distinct_native_kernel_symbols": len(calls),
            "summed_kernel_ms": total_us / 1000, "by_device": devices,
            "top_symbols": [{"name": name[:240], "symbol_sha256": hashlib.sha256(name.encode()).hexdigest(),
                             "calls": calls[name], "sum_ms": duration / 1000,
                             "share_of_summed_kernel_time": duration / total_us if total_us else None}
                            for name, duration in durations.most_common(16)]}


def read_trace(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as source:
        document = json.load(source)
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"trace_sha256": sha, "summary": summarize(document["traceEvents"]),
            "scope": "GPU Chrome trace kernel durations in microseconds. Kernel sums may overlap. Interval union is per trace and device. A trace covers only its sampled model iterations."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    print(json.dumps(read_trace(args.trace), allow_nan=False))
