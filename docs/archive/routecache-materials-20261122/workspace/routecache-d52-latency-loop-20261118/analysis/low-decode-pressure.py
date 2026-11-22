"""Main chat only: python analysis/low_decode_pressure.py D52_WINDOW NEW_OUTPUT.json

Pass one completed C32/C64 gateway window. The collector reads archived data
and returns aggregates. Opening means issued in the first second of the window.
"""
import argparse
import ast
from bisect import bisect_left
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys
from urllib.parse import urlsplit


PORTS = {19011, 19012, 19013, 19014}
SCOPES = ("self", "same_node_other", "sibling_node")
TOKEN_BINS = ("2-16", "17-32", "33-64", "65+")


def verified_peers(endpoints, engines, ready):
    """Join the window's node/URL and engine records against services-ready."""
    ports = {row["id"]: urlsplit(row["url"]).port for row in endpoints}
    actual = {row["port"]: row for row in engines}
    archived = {row["port"]: row for row in ready["engines"]}
    physical = ready["groups"]
    if (len(endpoints) != 4 or len(engines) != 4 or len(ready["engines"]) != 4
            or set(ports.values()) != PORTS or set(actual) != PORTS
            or set(archived) != PORTS or ports.keys() != physical.keys()
            or sorted(Counter(physical.values()).values()) != [2, 2]
            or len({row["pid"] for row in engines if type(row["pid"]) is int and row["pid"] > 0}) != 4):
        raise ValueError("Expected four verified ports in two physical GPU pairs")
    peers = {}
    for node, port in ports.items():
        probe, receipt = actual[port], archived[port]
        if (physical[node] != receipt["uuid"]
                or str(probe.get("gpu", probe.get("ordinal"))) != str(receipt["ordinal"])
                or probe.get("uuid", receipt["uuid"]) != receipt["uuid"]):
            raise ValueError("Window engine placement disagrees with the archived GPU pair")
        sibling, = [other for other, gpu in physical.items() if other != node and gpu == physical[node]]
        peers[node] = sibling
    return peers


def gateway_dispatches(path, matched):
    # attach_gateway verifies the same-request join. Read its matched records
    # again for the integer dispatch clock and the final adapter's backend.
    if not matched:
        return {}
    dispatches = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("msg") == "request" and event.get("request_id") in matched:
                dispatches[event["request_id"]] = (
                    event.get("backend_id"), event.get("handler_enter_unix_ns"),
                    event.get("upstream_attempt_dispatch_elapsed_ns"),
                    event.get("retries", 0),
                )
    return dispatches


def nonnegative(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def first_content(row):
    start, ttft = row["start_ns"], row["ttft_ms"]
    if type(start) is int and start > 0 and nonnegative(ttft) and row["content_chunks"]:
        return start + round(ttft * 1_000_000)
    return None


def proxy(row, gateway, first, peers):
    if gateway is None:
        return None, "gateway_unmatched"
    node, handler, elapsed, _ = gateway
    if node is None or node not in peers:
        return None, "node_unverified"
    if row["backend"] and row["backend"] != node:
        return None, "node_disagreement"
    if type(handler) is not int or handler <= 0 or type(elapsed) is not int or elapsed < 0:
        return None, "dispatch_clock_missing"
    if first is None:
        return None, "first_content_missing"
    dispatch = handler + elapsed
    if not row["start_ns"] <= handler <= dispatch <= first:
        return None, "clock_order_invalid"
    return (node, dispatch, first), None


def timeline(intervals):
    valid = [(start, end) for start, end in intervals if end > start]
    return active_integral(valid), sorted(start for start, _ in valid)


def exposure(index, start, end):
    integral, entries = index
    return integral(end) - integral(start), bisect_left(entries, end) - bisect_left(entries, start)


def pressure(indices, own, start, end, peers):
    node, dispatch, first = own
    self_area = max(0, min(first, end) - max(dispatch, start))
    self_entries = int(dispatch < first and start <= dispatch < end)
    node_area, node_entries = exposure(indices[node], start, end)
    peer_area, peer_entries = exposure(indices[peers[node]], start, end)
    return {
        "self": (self_area / (end - start), self_entries),
        "same_node_other": ((node_area - self_area) / (end - start), node_entries - self_entries),
        "sibling_node": (peer_area / (end - start), peer_entries),
    }


def bucket(value, limits):
    if value == 0:
        return "0"
    lower = 0
    for upper in limits:
        if value <= upper:
            return f"({lower},{upper}]"
        lower = upper
    return f">{lower}"


def token_bin(tokens):
    return TOKEN_BINS[sum(tokens > bound for bound in (16, 32, 64))]


def cohort(samples):
    scopes = {}
    for scope in SCOPES:
        by_active, by_arrivals = defaultdict(list), defaultdict(list)
        active, arrivals = [], []
        for tpot, _, values, _ in samples:
            if values is None:
                continue
            mean, entries = values[scope]
            active.append(mean)
            arrivals.append(entries)
            by_active[bucket(mean, (.25, .5, 1, 1.5, 2, 3, 4, 6, 8))].append(tpot)
            by_arrivals[str(entries) if entries <= 8 else "9+"].append(tpot)
        scopes[scope] = {
            "mean_active": dist(active), "arrivals": dist(arrivals),
            "tpot_ms_by_mean_active": {key: dist(values) for key, values in by_active.items()},
            "tpot_ms_by_arrivals": {key: dist(values) for key, values in by_arrivals.items()},
        }
    return {
        "eligible": len(samples),
        "pressure_available": sum(reason is None for _, _, _, reason in samples),
        "pressure_unavailable": dict(Counter(reason for _, _, _, reason in samples if reason)),
        "tpot_ms": dist(tpot for tpot, _, _, _ in samples),
        "own_first_content_proxy_ms": dist(ms for _, ms, _, _ in samples),
        "pressure": scopes,
    }


def summarize(rows, missing, dispatches, peers):
    counts = Counter(requests=len(rows), native_metric_record_missing=missing, successful=0,
                     reuse=0, origin=0, origin_successful=0, observed_zero_proxy=0,
                     origin_requests_reporting_retries=0)
    source_gaps, proxies, intervals = Counter(), {}, defaultdict(list)
    targets = []
    for index, row in enumerate(rows):
        counts["successful"] += bool(row["ok"])
        if not row["origin"]:
            counts["reuse"] += 1
            continue
        counts["origin"] += 1
        counts["origin_successful"] += bool(row["ok"])
        first = first_content(row)
        event = dispatches.get(row["request_id"])
        window_proxy, reason = proxy(row, event, first, peers)
        if window_proxy is None:
            source_gaps[reason] += 1
        else:
            node, dispatch, first = window_proxy
            intervals[node].append((dispatch, first))
            counts["observed_zero_proxy"] += dispatch == first
        if event is not None and type(event[3]) is int and event[3] > 0:
            counts["origin_requests_reporting_retries"] += 1
        proxies[index] = window_proxy, reason
        tokens, decode = row["output_tokens"], row["decode_ms"]
        if (row["ok"] and nonnegative(row.get("native_ttft_ms")) and first is not None
                and nonnegative(decode) and type(tokens) is int and tokens > 1):
            targets.append((index, first, first + round(decode * 1_000_000), decode / (tokens - 1)))

    counts["failed"] = counts["requests"] - counts["successful"]
    counts["origin_failed"] = counts["origin"] - counts["origin_successful"]
    counts["successful_origin_without_complete_target_metrics"] = counts["origin_successful"] - len(targets)
    counts["eligible"] = len(targets)
    counts["observed_proxy"] = counts["origin"] - sum(source_gaps.values())
    counts["observed_positive_proxy"] = counts["observed_proxy"] - counts["observed_zero_proxy"]
    indices = {node: timeline(intervals[node]) for node in peers}
    opening_end = min((r["start_ns"] for r in rows if type(r["start_ns"]) is int), default=0) + 10**9
    groups = {(phase, length): [] for phase in ("all", "opening", "warm")
              for length in ("all", *TOKEN_BINS)}
    for index, start, end, tpot in targets:
        row = rows[index]
        own, reason = proxies[index]
        own_ms = (own[2] - own[1]) / 1_000_000 if own is not None else None
        values = None
        if end == start:
            reason = "zero_decode_duration"
        elif own is not None:
            values = pressure(indices, own, start, end, peers)
        sample = tpot, own_ms, values, reason
        phase = "opening" if row["start_ns"] < opening_end else "warm"
        length = token_bin(row["output_tokens"])
        for dimensions in (("all", "all"), ("all", length), (phase, "all"), (phase, length)):
            groups[dimensions].append(sample)

    return {
        "counts": dict(counts), "proxy_source_gaps": dict(source_gaps),
        "strata": {phase: {length: cohort(groups[phase, length]) for length in ("all", *TOKEN_BINS)}
                   for phase in ("all", "opening", "warm")},
    }


def analyze_window(folder, ready):
    import yaml

    manifest = json.loads((folder / "manifest.json").read_bytes())
    argv = json.loads((folder / "native/command.json").read_bytes())["argv"]
    concurrency = int(argv[argv.index("--concurrency") + 1])
    if concurrency not in (32, 64) or manifest["concurrency"] != concurrency or manifest["role"] != "G":
        raise ValueError("Expected a C32 or C64 gateway window")
    rows, missing = clients(folder)
    matched = attach_gateway(folder, rows)
    try:
        config = yaml.safe_load((folder / "gateway.yaml").read_bytes())
        peers = verified_peers(config["models"][0]["endpoints"], manifest["engine_identities"], ready)
    except (OSError, LookupError, TypeError, ValueError, yaml.YAMLError):
        peers = {}
    result = summarize(rows, missing, gateway_dispatches(folder / "gateway.log", matched), peers)
    return {
        "concurrency": concurrency, "topology_verified": bool(peers), "gateway_matches": len(matched),
        "scope": (
            "Decode spans first to last client content. TPOT is native client decode_ms/(output_tokens-1). "
            "The first-content proxy spans final gateway adapter dispatch to first client content, "
            "includes queueing and network time, and does not measure GPU kernel time. "
            "Only observed original-window requests contribute, including single-token and failed streams "
            "with verified clocks. Retries contribute only their final dispatch. "
            "Pressure is a lower bound when first-content proxies are incomplete. "
            "Mean active is request-time divided by decode duration. Arrivals count positive proxy intervals "
            "starting in the half-open decode span [first,last). Opening is issued in the first second. "
            "These are observational comparisons."
        ),
        **result,
    }


def build_source(ready):
    here = Path(__file__).resolve().parent
    reader = (here / "stage_breakdown.py").read_text(encoding="utf-8").split('if __name__ == "__main__":')[0]
    overlap = ast.parse((here.parent / "decode_overlap.py").read_text(encoding="utf-8"))
    shared = next(ast.literal_eval(node.value) for node in overlap.body if isinstance(node, ast.Assign)
                  and any(isinstance(target, ast.Name) and target.id == "REMOTE_ANALYSIS" for target in node.targets))
    clocks = shared.split("def overlap_summary(")[0]
    own = Path(__file__).read_text(encoding="utf-8").split("def build_source(")[0]
    # Forward only the topology fields the remote analyzer checks.
    topology = {
        "groups": ready["groups"],
        "engines": [{key: engine[key] for key in ("port", "uuid", "ordinal")} for engine in ready["engines"]],
    }
    entry = (
        f"\nREADY = {topology!r}\n"
        "try:\n"
        "    print(json.dumps(analyze_window(Path(sys.argv[1]), READY), allow_nan=False))\n"
        "except Exception:\n"
        "    sys.exit('Could not analyze archived C32/C64 gateway window')\n"
    )
    return "\n".join((reader, clocks, own, entry)).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output must be a new file")
    try:
        from analyze_remote import SAMPLING, collect

        ready = json.loads((SAMPLING / "services-ready.json").read_bytes())
        result = collect(args.window, build_source(ready))
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    except Exception:
        parser.exit(1, "Could not read the archived C32/C64 gateway window or write the aggregate.\n")


if __name__ == "__main__":
    main()
