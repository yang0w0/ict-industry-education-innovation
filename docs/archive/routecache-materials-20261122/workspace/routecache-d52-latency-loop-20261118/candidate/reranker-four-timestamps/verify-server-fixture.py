"""Exercise the Linux server observer with concurrent HTTP and scheduler threads."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
DROP_FIELDS = ("dropped_clock", "dropped_identity", "dropped_format", "dropped_cap", "dropped_io")


def verify(path):
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    start, end = rows[0], rows[-1]
    assert start["event"] == "start" and end["event"] == "end"
    assert start["scope"] == end["scope"] == "0123456789abcdef0123456789abcdef"
    assert start["pid"] == end["pid"] and start["correlation_bridge"] is True
    assert start["max_bytes"] == end["max_bytes"] == 16 * 1024 * 1024
    assert not end["error"] and not end["truncated"] and not end["dropped"]
    assert all(end[field] == 0 for field in DROP_FIELDS)
    assert end["batch_cpu_missing"] == end["tokenize_cpu_missing"] == 1
    assert end["rejected_headers"] == 1

    def matching(kind, **keys):
        item, = (row for row in rows if row["event"] == kind and all(row.get(k) == v for k, v in keys.items()))
        return item

    body = matching("body", lane="lookup", ordinal=9)
    documents = matching("documents", lane="lookup", ordinal=9)
    tokens = matching("tokenize", lane="lookup", ordinal=9, task=40, doc=0)
    enqueue = matching("enqueue", lane="lookup", ordinal=9, task=40, doc=0)
    assert documents["count"] == 1 and tokens["tokens"] == 2
    assert body["tid"] == documents["tid"] == tokens["tid"] == enqueue["tid"]
    assert body["mono_ns"] <= documents["mono_ns"] <= tokens["start_ns"] <= tokens["end_ns"] <= enqueue["mono_ns"]
    assert tokens["thread_cpu_ns"] is None and tokens["thread_cpu_status"] == "unavailable"

    blocker = matching("batch_start", batch=enqueue["active_batch"])
    blocker_end = matching("batch_end", batch=blocker["batch"])
    selected = matching("batch_start", batch=2)
    selection_end = matching("batch_end", batch=2)
    dequeue = sorted(row["mono_ns"] for row in rows if row["event"] == "dequeue" and row["task"] == 40)
    defer = matching("defer", task=40)
    requeue = matching("requeue", task=40)
    assigned = matching("assigned", task=40, slot=1)
    assert blocker["batch"] == 1 and blocker["tid"] != enqueue["tid"]
    assert blocker["tid"] == blocker_end["tid"] == selected["tid"] == selection_end["tid"] == assigned["tid"]
    assert blocker["mono_ns"] < enqueue["mono_ns"] < blocker_end["mono_ns"] <= dequeue[0]
    assert dequeue[0] <= defer["mono_ns"] <= requeue["mono_ns"] <= dequeue[1] <= assigned["mono_ns"] <= selected["mono_ns"]
    assert blocker["correlation"] and selected["correlation"] and blocker["complete"] and selected["complete"]
    assert selected["members"] == [{"task": 40, "slot": 1, "tokens": 2}, {"task": 42, "slot": 2, "tokens": 1}]
    assert blocker["members"] == [{"task": 12, "slot": 0, "tokens": 2}]
    assert 0 <= blocker_end["thread_cpu_ns"] <= blocker_end["mono_ns"] - blocker["mono_ns"]
    assert blocker_end["thread_cpu_status"] == "observed"
    assert selection_end["thread_cpu_ns"] is None and selection_end["thread_cpu_status"] == "exceeds_wall"
    task_end = matching("task_terminal", task=40, status="completed")
    http_end = matching("http_terminal", lane="lookup", ordinal=9, status="completed")
    assert selection_end["result"] == 0
    assert selection_end["mono_ns"] <= task_end["mono_ns"] <= http_end["mono_ns"]
    matching("http_terminal", lane="background", ordinal=1, status="canceled")


def verify_structural_loss(path):
    start, end = [json.loads(line) for line in path.read_bytes().splitlines()]
    assert start["event"] == "start" and end["event"] == "end"
    assert end["dropped"] == 3 and end["truncated"] and not end["error"]
    assert [end[field] for field in DROP_FIELDS] == [1, 0, 1, 1, 0]
    assert end["batch_cpu_missing"] == end["tokenize_cpu_missing"] == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cxx", default="g++")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix=".ts1-server-fixture-", dir=HERE) as private:
        target = Path(private)
        executable = target / "server-fixture"
        trace = target / "server.jsonl"
        subprocess.run([args.cxx, "-std=c++17", "-O2", "-pthread", "-Wall", "-Wextra", "-Werror",
                        "-rdynamic", str(HERE / "test_server_ts1.cpp"), "-ldl", "-o", str(executable)], check=True)
        subprocess.run([str(executable), str(trace)], check=True)
        verify(trace)
        broken = target / "structural-loss.jsonl"
        subprocess.run([str(executable), str(broken), "structural-loss"], check=True)
        verify_structural_loss(broken)
    print("TS1 server fixture verified request links, valid wall with nullable CPU, and structural drop reasons")


if __name__ == "__main__":
    main()
