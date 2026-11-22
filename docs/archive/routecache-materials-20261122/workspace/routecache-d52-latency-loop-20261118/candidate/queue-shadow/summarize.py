"""Emit only aggregate queue-shadow scalars from the measured JSONL slice."""
from collections import Counter
import json
import sys

STATES = (
    "unsampled", "no_grant", "canceled", "lookup_unqualified", "no_wait_window",
    "version_changed", "history_busy", "history_incomplete", "no_scoped_publication",
    "fence_only_publication", "same_source_publication",
)


def summarize(lines):
    counts = Counter()
    costs = []
    for line in lines:
        if not line.lstrip().startswith("{"):
            continue
        row = json.loads(line)
        if row.get("msg") != "request" or "queue_shadow_v1" not in row:
            continue
        diagnostic = row["queue_shadow_v1"]
        state = diagnostic.get("state")
        if state not in STATES or row.get("cache_outcome") != "MISS":
            raise ValueError("invalid queue shadow row")
        counts[state] += 1
        if "scan_ns" in diagnostic:
            cost = diagnostic["scan_ns"]
            if type(cost) is not int or cost < 0:
                raise ValueError("invalid scan duration")
            costs.append(cost)
    total = counts.total()
    sampled = total - counts["unsampled"]
    observed = sum(counts[state] for state in STATES[-3:])
    costs.sort()
    return {
        "status": "OBSERVED" if observed else "UNKNOWN",
        "queued_actual_misses": total,
        "sampled": sampled,
        "observed": observed,
        "unknown_sampled": sampled - observed,
        "by_state": {state: counts[state] for state in STATES},
        "scan_ns_count": len(costs),
        "scan_ns_p99": costs[(99 * len(costs) + 99) // 100 - 1] if costs else None,
        "verified_rehits": None,
    }


if __name__ == "__main__":
    print(json.dumps(summarize(sys.stdin), indent=2))
