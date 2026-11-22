"""Capture one replica's local listener, GPU owners and vLLM slot gauges."""

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.request import ProxyHandler, build_opener

import psutil


GAUGE = re.compile(r"^vllm:num_requests_(running|waiting)(?:\{.*\})?\s+(\S+)(?:\s|$)")


def smi(table, fields):
    result = subprocess.run(["nvidia-smi", f"--query-{table}={','.join(fields)}",
                             "--format=csv,noheader,nounits"], capture_output=True,
                            text=True, encoding="utf-8", check=True, timeout=5)
    rows = [row for row in csv.reader(result.stdout.splitlines(), skipinitialspace=True)
            if row and row != ["No running processes found"]]
    return [dict(zip(fields, (cell.strip() for cell in row), strict=True)) for row in rows]


def cli_setting(argv, option):
    for index, item in enumerate(argv):
        if item == option and index + 1 < len(argv):
            return argv[index + 1]
        if item.startswith(option + "="):
            return item.split("=", 1)[1]
    return None


def slot_gauges(text):
    series = defaultdict(dict)
    for line in text.splitlines():
        found = GAUGE.match(line)
        if found is None:
            continue
        kind, token = found.groups()
        value = float(token)
        if not (value >= 0 and value.is_integer()):
            raise ValueError(f"Invalid vLLM {kind} gauge")
        label = line[:found.start(2)].rstrip()
        if label in series[kind]:
            raise ValueError(f"Duplicate vLLM {kind} gauge series")
        series[kind][label] = int(value)
    return {kind: sum(series[kind].values()) if series[kind] else None
            for kind in ("running", "waiting")}


def capture(pid, port):
    origin = psutil.Process(pid)
    epoch, argv = origin.create_time(), origin.cmdline()
    owned = {proc.pid: proc for proc in [origin, *origin.children(recursive=True)]}
    listening = sorted(proc.pid for proc in owned.values() for item in proc.net_connections(kind="tcp")
                       if item.status == psutil.CONN_LISTEN and item.laddr.port == port)
    gpus = smi("gpu", ("uuid", "name", "pci.bus_id", "memory.total"))
    adapters = {row["uuid"] for row in gpus}
    registered = defaultdict(set)
    for row in smi("compute-apps", ("gpu_uuid", "pid")):
        registered[row["gpu_uuid"]].add(int(row["pid"]))
    gpu_owners = {uuid: {"engine_pids": sorted(pids & owned.keys()),
                         "other_visible_owner_count": len(pids - owned.keys()),
                         "parent_gpu_visible": uuid in adapters}
                  for uuid, pids in registered.items() if pids & owned.keys()}

    client = build_opener(ProxyHandler({}))
    url = f"http://127.0.0.1:{port}/metrics"
    with client.open(url, timeout=3) as response:
        metrics = response.read(4 * 1024 * 1024 + 1)
    if len(metrics) > 4 * 1024 * 1024:
        raise ValueError("vLLM metrics exceeded snapshot bound")
    if not origin.is_running() or origin.create_time() != epoch:
        raise ValueError("Engine changed during snapshot")
    boot = Path("/proc/sys/kernel/random/boot_id")
    return {"capture_unix_ns": time.time_ns(), "capture_monotonic_ns": time.monotonic_ns(),
            "boot_sha256": sha256(boot.read_bytes()).hexdigest() if boot.is_file() else None,
            "engine": {"api_pid": pid, "started_unix_seconds": epoch,
                       "argv_sha256": sha256("\0".join(argv).encode()).hexdigest(),
                       "declared_max_num_seqs": cli_setting(argv, "--max-num-seqs"),
                       "tensor_parallel_size_arg": cli_setting(argv, "--tensor-parallel-size"),
                       "listening_pids": sorted(set(listening)), "port": port},
            "gpus": gpus, "gpu_owners_in_process_tree": gpu_owners,
            "unresolved_compute_contexts": sum(len(pids) for key, pids in registered.items() if key not in adapters),
            "gauges": slot_gauges(metrics.decode("utf-8")),
            "metrics_sha256": sha256(metrics).hexdigest()}, metrics


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--node", required=True)
    cli.add_argument("--pid", required=True, type=int)
    cli.add_argument("--port", required=True, type=int)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    snapshot, metrics = capture(args.pid, args.port)
    args.out.mkdir(parents=True)
    (args.out / "vllm.prom").write_bytes(metrics)
    snapshot.update(node=args.node, evidence_scope="one local snapshot of visible GPU contexts and slot gauges")
    (args.out / "receipt.json").write_text(json.dumps(snapshot, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(args.out / "receipt.json")


if __name__ == "__main__":
    main()
