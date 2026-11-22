"""Repeat the frozen connection A/B without enumerating sockets during AIPerf."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import time

import mock_joint_ab
import mock_qdrant_socket_probe
from replay import sha256


@contextmanager
def timing_window(path, ports, target):
    before = mock_qdrant_socket_probe.snapshot(ports, target)
    begin_ns = time.time_ns()
    try:
        yield
    finally:
        finish_ns = time.time_ns()
        after = mock_qdrant_socket_probe.snapshot(ports, target)
        with path.with_name("qdrant-timing-window.json").open("x", encoding="utf-8") as output:
            json.dump({"begin_ns": begin_ns, "finish_ns": finish_ns, "socket_sampler_enabled": False,
                       "socket_before": before, "socket_after": after}, output)
            output.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    argv, observer = sys.argv, mock_qdrant_socket_probe.record
    try:
        sys.argv = [argv[0], "--query-transport-ab", str(args.binary), "--out", str(args.out)]
        mock_qdrant_socket_probe.record = timing_window
        mock_joint_ab.main()
    finally:
        sys.argv = argv
        mock_qdrant_socket_probe.record = observer
    with (args.out / "timing-run.json").open("x", encoding="utf-8") as output:
        json.dump({"driver_sha256": sha256(Path(__file__)), "socket_sampler_enabled": False}, output)
        output.write("\n")


if __name__ == "__main__":
    main()
