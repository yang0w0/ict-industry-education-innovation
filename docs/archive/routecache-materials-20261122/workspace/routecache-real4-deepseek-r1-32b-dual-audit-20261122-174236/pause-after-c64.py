"""Defer the open-loop arms at the completed C64 checkpoint."""
import json
import os
from pathlib import Path
import signal
import sys
import time

root = Path(sys.argv[1]).resolve()
pid = int((root / "runner.pid").read_text().strip())
proc = Path(f"/proc/{pid}")


def identity():
    try:
        stat = (proc / "stat").read_text().rsplit(") ", 1)[1].split()
        return (stat[19], (proc / "cwd").readlink().resolve()) if stat[0] != "Z" else None
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return None


initial = identity()
if initial and initial[1] != root:
    raise RuntimeError("Benchmark PID does not belong to this campaign")
marker = root / "closed-priority.json"
while initial and identity() == initial:
    trace = (root / "progress.jsonl").read_text().splitlines()
    states = {json.loads(line)["state"] for line in trace if line.endswith("}")}
    if "c64_gate_passed" in states:
        summary = json.loads((root / "summary.json").read_text())
        if summary["c64_gate"]["passed"] and {"closed_direct","closed_gateway"} <= summary["runs"].keys():
            marker.write_text(json.dumps({"state":"open_deferred_for_closed_concurrency","runner_pid":pid,
                                          "unix":time.time()},indent=2)+"\n")
            if identity() == initial:
                os.kill(pid, signal.SIGTERM)
            break
    if "cleanup" in states or "c64_gate_failed" in states or "failed" in states:
        break
    time.sleep(.2)
