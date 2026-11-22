"""Deferred offline trace integrity gate; call only after clean sharedGPU close.

Schema is from the reviewed existing M13 source, independent of pending M8 JSON.
No execution entry point, native dependency, HTTP, or subprocess operations.
"""
import collections
import hashlib
import json
from pathlib import Path


def audit(path, shared_closure, stages):
    assert shared_closure["forced"] is False
    assert shared_closure["exit_code"] == 0
    assert shared_closure["job_after"]["active_processes"] == 0
    raw = Path(path).read_bytes()
    assert raw.endswith(b"\n"), "truncated trace"
    entries = [json.loads(line) for line in raw.splitlines()]
    assert len(entries) >= 2
    assert entries[0] == {"type": "header", "contract": "private_iteration_wait_v1",
                          "per_gpu_cap": 50000, "clock": "same_process_monotonic",
                          "real_gpu": False, "recording": "memory_only_until_shutdown"}
    footer = entries[-1]
    assert footer["type"] == "footer"
    gpus = {"gpu-0", "gpu-1"}
    assert set(footer["records"]) == set(footer["dropped"]) == gpus
    assert all(value == 0 for value in footer["dropped"].values())
    counts = collections.Counter()
    previous = {}
    for row in entries[1:-1]:
        gpu = row["gpu"]
        assert row["type"] == "iteration" and gpu in gpus
        assert row["sequence"] == counts[gpu]
        counts[gpu] += 1
        assert 0 <= row["begin_ns"] <= row["wait_begin_ns"] <= row["wait_end_ns"] <= row["end_ns"]
        assert row["planned_ns"] >= 0
        assert row["actual_wait_ns"] == row["wait_end_ns"] - row["wait_begin_ns"]
        assert row["begin_ns"] >= previous.get(gpu, 0)
        previous[gpu] = row["end_ns"]
    assert all(counts[gpu] == footer["records"][gpu] <= 50000 for gpu in gpus)
    coverage = collections.Counter()
    for stage in stages:
        assert stage["gpu_id"] in gpus
        submit, admitted, first, finished = (stage[key] for key in (
            "diag_submitted_ns", "diag_admitted_ns", "diag_first_content_ns", "diag_finished_ns"))
        assert submit >= 0 and finished >= submit
        assert admitted == -1 or submit <= admitted <= finished
        assert first == -1 or (admitted >= 0 and admitted <= first <= finished)
        assert stage["request_id"] and stage["backend_id"]
        coverage["stages"] += 1
        coverage["first_content_observed" if first >= 0 else "first_content_unobserved"] += 1
    return {"status": "PASS_TRACE_INTEGRITY_ONLY", "sha256": hashlib.sha256(raw).hexdigest(),
            "header": entries[0], "footer": footer, "stage_coverage": dict(coverage),
            "clock": "M13 same-process monotonic; no gateway clock projection",
            "real_GPU": "NOT_RUN", "performance_score": "NOT_APPLICABLE"}
