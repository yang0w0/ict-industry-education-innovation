import hashlib
import json
import math
from pathlib import Path
import sys


root = Path(__file__).resolve().parent
previous = root.parent / "routecache-rerank-slot64-20261119-140248"
sys.path.insert(0, str(previous))
from analyze_requests import stats
from compare import slot_log


def bounds(folder):
    cuts = [json.loads((folder / phase / "reranker-log-offset.json").read_text())["bytes"]
            for phase in ("before", "after")]
    lo, hi = cuts
    active = {}
    rows = []
    latest_launch = None
    peak_active = 0
    log = folder / "reranker.log"
    raw = log.read_bytes()
    for line in raw[lo:hi].splitlines():
        match = slot_log.match(line)
        if match is None:
            continue
        minute, second, milli, micro = map(int, match.groups()[:4])
        stamp = minute * 60_000_000 + second * 1_000_000 + milli * 1000 + micro
        event, slot, task = match.groups()[4:]
        slot, task = int(slot), int(task)
        key = slot, task
        if event == b"launch_slot_":
            if key in active:
                raise ValueError(f"Duplicate launch for {key}")
            active[key] = stamp
            peak_active = max(peak_active, len(active))
            latest_launch = stamp, slot, task
            continue
        started = active.pop(key)
        last_admit, last_slot, last_task = latest_launch
        if not started <= last_admit <= stamp:
            raise ValueError(f"Unordered launch and release for {key}")
        rows.append({
            "slot": slot, "task": task,
            "resident_ms": (stamp - started) / 1000,
            "slot_to_own_batch_lower_ms": (last_admit - started) / 1000,
            "own_batch_through_release_upper_ms": (stamp - last_admit) / 1000,
            "last_admission_before_release": {"slot": last_slot, "task": last_task},
        })
    if active or not rows:
        raise ValueError("Incomplete slot lifecycle coverage")
    ordered = sorted(rows, key=lambda row: row["resident_ms"], reverse=True)
    top = ordered[:math.ceil(len(ordered) * .01)]
    p99_index = len(ordered) - math.ceil(len(ordered) * .99)
    return {
        "log": f"{previous.name}/s64/G/reranker.log",
        "log_sha256": hashlib.sha256(raw).hexdigest(),
        "window_byte_offsets": cuts,
        "candidates": len(rows),
        "peak_active_slots": peak_active,
        "candidates_in_slots_32_to_63": sum(row["slot"] >= 32 for row in rows),
        "top_1_percent": {
            "n": len(top),
            "slots_32_to_63": sum(row["slot"] >= 32 for row in top),
            "resident_ms": stats(row["resident_ms"] for row in top),
            "slot_to_own_batch_lower_ms": stats(row["slot_to_own_batch_lower_ms"] for row in top),
            "own_batch_through_release_upper_ms": stats(row["own_batch_through_release_upper_ms"] for row in top),
            "per_candidate_wait_share_lower_percent": stats(
                100 * row["slot_to_own_batch_lower_ms"] / row["resident_ms"] for row in top),
        },
        "p99_candidate": ordered[p99_index],
        "longest_candidate": top[0],
        "scope": "Bounds from launch and release events in the original 64-slot window",
        "basis": (
            "The main server loop admits tasks before updating slots. While an inference batch is in progress "
            "the yielding worker declines rerank tasks. This BGE rank-pooling prompt completes in a single "
            "decode batch, after which the score is sent and the slot is released in the same callback. "
            "The final admission in a candidate's lifetime therefore precedes its scoring batch."
        ),
        "unobserved": ["first enqueue to slot launch", "exact first decode start", "CUDA kernel timestamps"],
        "source_commit": "4de092659663c1f74c80f8e8f6ade33e87d50077",
    }


if __name__ == "__main__":
    print(json.dumps(bounds(previous / "s64" / "G"), indent=2))
