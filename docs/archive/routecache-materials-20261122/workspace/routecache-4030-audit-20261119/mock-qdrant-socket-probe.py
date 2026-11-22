"""Sample Windows TCP counts without retaining unrelated socket addresses."""

from collections import Counter
from contextlib import contextmanager
import json
import re
import subprocess
import threading
import time

import psutil


def dynamic_tcp_ports():
    result = subprocess.run(["netsh", "interface", "ipv4", "show", "dynamicport", "tcp"],
                            check=True, capture_output=True, timeout=10)
    start, count = map(int, re.findall(rb":\s*(\d+)\s*$", result.stdout, re.MULTILINE))
    return range(start, start + count)


def snapshot(ports, target):
    start = time.perf_counter_ns()
    unix_ns = time.time_ns()
    sockets = psutil.net_connections(kind="tcp4")
    enumeration_us = (time.perf_counter_ns() - start) // 1000
    dynamic, peer_ports = set(), set()
    global_states, qdrant_client_states, qdrant_server_states = Counter(), Counter(), Counter()
    for socket in sockets:
        if not socket.laddr:
            continue
        local = socket.laddr.port
        if local in ports:
            dynamic.add(local)
            global_states[socket.status] += 1
        if not socket.raddr or socket.raddr.ip != "127.0.0.1" or socket.laddr.ip != "127.0.0.1":
            continue
        remote = socket.raddr.port
        if remote == target:
            qdrant_client_states[socket.status] += 1
            if local in ports:
                peer_ports.add(local)
        elif local == target:
            qdrant_server_states[socket.status] += 1
            if remote in ports:
                peer_ports.add(remote)
    return {"start_unix_ns": unix_ns, "enumeration_us": enumeration_us,
            "sample_us": (time.perf_counter_ns() - start) // 1000,
            "dynamic_local_ports": len(dynamic), "dynamic_local_states": global_states,
            "qdrant_peer_dynamic_ports": len(peer_ports),
            "qdrant_client_states": qdrant_client_states, "qdrant_server_states": qdrant_server_states}


@contextmanager
def record(path, ports, target):
    done, errors = threading.Event(), []
    with path.open("x", encoding="utf-8", buffering=1) as log:
        def capture():
            log.write(json.dumps(snapshot(ports, target)) + "\n")

        def measure():
            try:
                while not done.wait(1):
                    capture()
            except Exception as error:
                errors.append(error)

        capture()
        sampler = threading.Thread(target=measure, name="qdrant-socket-counts")
        sampler.start()
        try:
            yield
        finally:
            done.set()
            sampler.join()
            capture()
        if errors:
            raise RuntimeError("TCP socket sampling failed") from errors[0]
