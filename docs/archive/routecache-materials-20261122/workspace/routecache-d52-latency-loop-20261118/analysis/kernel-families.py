"""Reconcile C256 native CUDA trace symbols with each arm's archived trace receipt."""
import argparse
import inspect
import json
from pathlib import Path
from analyze_remote import collect


def measure(root):
    import gzip
    import hashlib
    import math
    from collections import Counter

    def family(name):
        n = name.lower()
        if "marlin::marlin" in n:
            return "marlin"
        if "fused_sigmoid_gating_delta_rule_update_kernel" in n:
            return "fused_sigmoid_gating_delta_rule_update"
        if "humming" in n:
            return "humming_named"
        if "cutlass::" in n:
            return "cutlass_named"
        return "other"

    def merge(spans):
        merged = []
        for left, right in sorted(spans):
            if merged and left <= merged[-1][1]:
                merged[-1][1] = max(right, merged[-1][1])
            else:
                merged.append([left, right])
        return merged

    windows = {}
    for receipt in sorted(root.glob("C*/kernel-profile.json")):
        proof = json.loads(receipt.read_bytes())
        if proof["status"] != "COMPLETE" or proof["qualifying"] or len(proof["traces"]) != 4:
            raise ValueError("Incomplete native kernel profile")
        ports = {}
        totals = Counter()
        per_gpu = {}
        engines = {str(x["port"]): x for x in json.loads((receipt.parent / "manifest.json").read_bytes())["engine_identities"]}
        for port, expected in proof["traces"].items():
            matched = []
            for p in (root / "kernel-traces" / port).rglob("*.pt.trace.json*"):
                with p.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() == expected["trace_sha256"]:
                        matched.append(p)
            if len(matched) != 1:
                raise ValueError("Trace identity mismatch")
            path, = matched
            with (gzip.open if path.suffix == ".gz" else open)(path, "rt", encoding="utf8") as source:
                trace = json.load(source)
            base_ns = trace.get("baseTimeNanoseconds")
            if type(base_ns) is not int or len(trace.get("deviceProperties", [])) != 1:
                raise ValueError("Missing native clock origin or ambiguous device")
            us, calls = Counter(), Counter()
            spans = []
            for e in trace["traceEvents"]:
                if e.get("ph") == "X" and str(e.get("cat", "")).lower() == "kernel":
                    key = family(e["name"])
                    calls[key] += 1
                    us[key] += e["dur"]
                    start = base_ns + round(e["ts"] * 1000)
                    spans.append((start, start + round(e["dur"] * 1000)))
            summary = expected["summary"]
            if sum(calls.values()) != summary["kernel_calls"] or not math.isclose(sum(us.values()) / 1000, summary["summed_kernel_ms"]):
                raise ValueError("Native event membership mismatch")
            totals.update(us)
            ports[port] = {"trace_sha256": expected["trace_sha256"], "calls": dict(calls),
                           "kernel_sum_ms": {k: v / 1000 for k,v in us.items()}, "by_device": summary["by_device"]}
            merged = merge(spans)
            if (merged[0][0] / 1e9 < proof["begin_unix"] or
                    merged[-1][1] / 1e9 > max(proof["stop_ack"])):
                raise ValueError("Native CUDA clock falls outside the observed capture")
            per_gpu.setdefault(engines[port]["gpu"], {})[port] = merged
        common = {}
        if len(per_gpu) != 2 or any(len(siblings) != 2 for siblings in per_gpu.values()):
            raise ValueError("Expected two native engines per card")
        for gpu, siblings in per_gpu.items():
            begin = max(s[0][0] for s in siblings.values())
            end = min(s[-1][1] for s in siblings.values())
            if begin >= end:
                raise ValueError("Siblings have no common measured interval")
            clipped = {k: [(max(left, begin), min(right, end)) for left, right in s if right > begin and left < end]
                       for k,s in siblings.items()}
            per_port = {k: sum(right-left for left,right in s) for k,s in clipped.items()}
            union = sum(right-left for left,right in merge(span for s in clipped.values() for span in s))
            both = sum(per_port.values()) - union
            common[gpu] = {"common_span_ms": (end-begin)/1e6, "kernel_union_ms_by_port": {k:v/1e6 for k,v in per_port.items()},
                           "either_engine_kernel_ms": union/1e6, "both_engine_kernel_intervals_ms": both/1e6,
                           "neither_engine_kernel_ms": (end-begin-union)/1e6}
        windows[receipt.parent.name] = {"ports": ports, "kernel_sum_ms": {k: v / 1000 for k,v in totals.items()},
                                       "common_sample_interval_by_gpu": common,
                                       "share_of_summed_kernel_time": {k: v / sum(totals.values()) for k,v in totals.items()}}
    if len(windows) != 2:
        raise ValueError("Need the completed direct and gateway profile receipts")
    return windows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("remote_job")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source = "import json,sys\nfrom pathlib import Path\n" + inspect.getsource(measure)
    windows = collect(args.remote_job, (source + "\nprint(json.dumps(measure(Path(sys.argv[1]))))").encode())
    report = {"windows": windows, "scope": "Shares of summed sampled GPU kernel durations across four processes. For each physical card, intersect the two native capture spans and compare CUDA intervals using each trace clock origin. Interval overlap can include a descheduled kernel. Neither interval observed does not measure card idleness or other processes. Kernel shares do not measure client wall time."}
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf8")
    for key, row in windows.items():
        print(key, row["share_of_summed_kernel_time"])
