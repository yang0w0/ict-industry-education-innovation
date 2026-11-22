"""Exercise the D52 reader against synthetic rows and the actual local binaries."""

import json
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys
from uuid import uuid4


HERE = Path(__file__).resolve().parent
RECEIPT = json.loads((HERE / "receipt.json").read_bytes())
PARENT = HERE.parent / "margin-observer/gateway-margin-observer"
CANDIDATE = HERE / RECEIPT["binary"]


def jsonl(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


@contextmanager
def fixture_directory():
    window = HERE / ".build" / ("aggregate-test-" + uuid4().hex)
    window.mkdir()
    try:
        yield window
    finally:
        for path in window.iterdir():
            path.unlink()
        window.rmdir()


with fixture_directory() as window:
    manifest = {"role": "G", "concurrency": 64, "gateway_sha256": RECEIPT["binary_sha256"]}
    analysis = {"role": "G", "concurrency": 64, "counts": {"requests": 204, "successful": 202, "failed": 2}}
    native = {"returncode": 1, "error": "private error", "cleanup_alive": ["private process"]}
    for name, data in (("manifest", manifest), ("analysis", analysis), ("native-result", native)):
        (window / (name + ".json")).write_text(json.dumps(data), encoding="utf-8")
    clients = [dict(session_num=i, request_id=f"private-{i}", start_ns=i, ok=i < 202, ttft_ms=i if i < 201 else None)
               for i in range(204)]
    clients[-1]["request_id"] = None
    jsonl(window / "requests-audited.jsonl", clients)

    worker = {"mode": "join", "status": "completed", "gate": "acquired", "work_ns": 50, "rpc_started": True}
    child = {"received": True, "worker": worker, "new_rpc": False, "candidates": 2, "worker_elapsed_ns": 100,
             "pool": {"used": 1, "limit": 4, "continuations": 0}}
    margin = {"top": {"list_support_rank": 3, "completed": True}, "competitor": {"list_support_rank": 0, "completed": True},
              "pair": {"list_supported_sides": 1, "same_completed_text": False}}
    speculative = {"mode": "speculative", "caller_ns": 80}
    events = [
        {"request_id": "private-200", "semantic_reason": "low_margin", "semantic_observation": {
            "rerank": speculative, "speculative_rerank": child, "margin_conflict": margin}},
        {"request_id": "private-199", "request_execution_abandoned_lookup_reason": "low_margin", "semantic_observation": {
            "rerank": speculative, "speculative_rerank": {"received": False}}},
        {"request_id": "private-198", "semantic_observation": {"rerank": speculative}},
        {"request_id": "private-202", "semantic_observation": {"speculative_rerank": child}},
        {"request_id": "private-unjoined"},
    ]
    path = window / "gateway.log"
    log = [dict(row, msg="request") for row in events]
    jsonl(path, log)
    with path.open("a", encoding="utf-8") as stream:
        stream.write("private non-JSON line\n")

    command = [sys.executable, "-B", str(HERE / "aggregate.py"), str(window), str(PARENT), str(CANDIDATE)]
    run = subprocess.run(command, capture_output=True, text=True, check=True)
    report = json.loads(run.stdout)
    tail = report["slow_1pct"]
    assert report["overall"]["requests"] == 204 and report["failed"]["requests"] == 2
    assert report["failed"]["missing_gateway"] == report["client_missing_response_id"] == 1
    assert report["gateway_unparsed_lines"] == report["gateway_unjoined_log_rows"] == 1
    assert report["native_reported_error"] == report["native_cleanup_alive"] == 1
    assert report["slow_1pct_eligible"] == 201 and report["successful_missing_ttft"] == 1
    assert tail["requests"] == tail["parent_speculative"] == 3
    assert tail["parent_speculative_child_received"] == tail["parent_speculative_child_not_received"] == tail["parent_speculative_child_field_missing"] == 1
    assert tail["worker_mode"]["join"] == tail["new_rpc"]["no"] == tail["underlying_rpc_started"]["yes"] == 1
    assert tail["pool_headroom"]["mean"] == 3 and tail["worker_ns"]["http_body_ns"]["missing"] == 1
    assert tail["low_margin"]["top_only"] == tail["abandoned_low_margin"]["missing"] == 1
    assert report["failed"]["child_received_parent_not_speculative"] == 1
    assert "private" not in run.stdout and RECEIPT["binary_sha256"] not in run.stdout

    jsonl(path, log + log[:1])
    run = subprocess.run(command, capture_output=True, text=True)
    assert run.returncode and not run.stdout and run.stderr.strip() == "Duplicate matching gateway request log."
    manifest["gateway_sha256"] = RECEIPT["measurement_parent_sha256"]
    (window / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    run = subprocess.run(command, capture_output=True, text=True)
    assert run.returncode and not run.stdout and run.stderr.strip() == "Candidate or window hash mismatch."

print("PASS aggregate counts, tail, missing, support, privacy, duplicates and hash rejection")
