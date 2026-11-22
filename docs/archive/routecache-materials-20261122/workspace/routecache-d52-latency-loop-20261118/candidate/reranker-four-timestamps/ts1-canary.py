"""Run and verify an independent, bounded pressure canary before C64."""

from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from dataclasses import replace
import json
import os
from pathlib import Path
import secrets
import shutil
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import extra_reranker as owned
import planning_policy_trial as planning
import resident_services as resident
from reranker_position_evidence import compare_scores, probe_scores
from ts1_runtime import CUPTI_LIBRARY, CUPTI_TRACE, SERVER_BINARY, SERVER_LIMIT, SERVER_TRACE, mapped_files


MIN_KERNELS = 100_000
LIVE_TARGET = 110_000
MAX_WAVES = 16
SERIAL_PER_WAVE = 16
BURST_PER_WAVE = 16
STRESS_WORKERS = 8
STRESS_SECONDS = 300


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def tagged_request(endpoint, token, ordinal):
    url = urlsplit(endpoint)
    planning.require(url.scheme == "http" and url.netloc == "127.0.0.1:18193",
                     "The tagged probe must target the owned loopback reranker")
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(address, data, timeout):
        planning.require(address == endpoint, "The tagged probe endpoint changed")
        headers = {"Content-Type": "application/json", "X-RouteCache-TS1": f"{token}:lookup:{ordinal}"}
        with opener.open(Request(address, data=json.dumps(data).encode(), headers=headers), timeout=timeout) as response:
            return response.status, response.read(1024 * 1024)

    return request


def warm_scores(extra, endpoint, payloads, reference, *, rounds):
    for _ in range(rounds):
        scores = []
        for payload in payloads:
            extra.drain()
            scores.append(probe_scores(extra.campaign.request, endpoint, payload))
    extra.drain()
    paired = [(("A", "B"), {"A": old["responses"]["A"], "B": actual})
              for old, actual in zip(reference, scores, strict=True)]
    proof = compare_scores(payloads, paired)
    proof["pass_"] &= [row["payload_sha256"] for row in proof["probes"]] == [row["payload_sha256"] for row in reference]
    return scores, proof


def count_live_kernels(stream, start):
    count = 0
    while True:
        offset = stream.tell()
        line = stream.readline()
        if not line.endswith(b"\n"):
            stream.seek(offset)
            return count
        row = json.loads(line)
        if row["event"] == "kernel" and row["start_ns"] >= start:
            count += 1


def stress(endpoint, token, payloads, trace, capacity_guard, extra):
    extra.drain()
    start = time.monotonic_ns()
    deadline = time.monotonic() + STRESS_SECONDS
    completed, live = [], 0

    def request(ordinal):
        remaining = deadline - time.monotonic()
        planning.require(remaining > 0, "The pressure canary reached its fixed time budget")
        send = tagged_request(endpoint, token, ordinal)

        def bounded(address, data, timeout):
            return send(address, data, timeout=min(timeout, remaining))

        began = time.monotonic_ns()
        payload = payloads[(ordinal - 1) % len(payloads)]
        probe_scores(bounded, endpoint, payload)
        return dict(lane="lookup", ordinal=ordinal, status="completed", elapsed_ns=time.monotonic_ns() - began,
                    document_count=len(payload["documents"]))

    with trace.open("rb") as stream, ThreadPoolExecutor(max_workers=STRESS_WORKERS) as pool:
        for _ in range(MAX_WAVES):
            capacity_guard()
            serial = len(completed) + 1
            burst = serial + SERIAL_PER_WAVE
            completed.extend(request(ordinal) for ordinal in range(serial, burst))
            completed.extend(pool.map(request, range(burst, burst + BURST_PER_WAVE)))
            live += count_live_kernels(stream, start)
            if live >= LIVE_TARGET:
                break
    extra.drain()
    return completed, start, time.monotonic_ns(), live


def assess(path, scope, attempts):
    from four_timestamp_report import (CAP_CUPTI, CAP_SERVER, CUPTI_EVENTS, SERVER_EVENTS, cuda_index, cuda_structure,
                                       cupti_trace_integrity, host_phase_index, in_scope, phase_coverage, read_ledger,
                                       reconcile_attempt, server_index, server_trace_integrity)

    server, se, server_sha, server_bytes = read_ledger(path / SERVER_TRACE, SERVER_EVENTS, CAP_SERVER)
    cuda, ce, cupti_sha, cuda_bytes = read_ledger(path / CUPTI_TRACE, CUPTI_EVENTS, CAP_CUPTI)
    server_ok = server_trace_integrity(server, se, server_bytes, scope, require_diagnostics=True)
    cupti_ok = cupti_trace_integrity(cuda, ce, cuda_bytes, scope, require_diagnostics=True)
    if server_ok:
        requests, tasks, batches, by_task, unpaired = server_index(server, scope, se)
        server_ok = not any(se.values()) and not unpaired
    else:
        batches = {}
    structure_ok = server_ok and cupti_ok and cuda_structure(cuda, batches, ce)
    phase_errors = Counter()
    phase_ok, phases = host_phase_index(cuda, batches, scope, phase_errors) if structure_ok else (False, {})
    phase_active = bool(cuda["ts1_host_phase"]) or any(row.get("ts1_host_phase_enabled") is True for row in cuda["start"])
    phase_intact = not phase_active or phase_ok
    split, gaps = cuda_index(cuda, batches, scope, host_phases=phases if phase_ok else None) if structure_ok else ({}, {})
    structure_ok &= not any(gaps.get(name, 0) for name in
                            ("malformed_batch_wrapper", "malformed_api_interval", "malformed_kernel_interval"))
    scoped = [row for row in cuda["kernel"] if in_scope(row.get("start_ns"), scope) and in_scope(row.get("end_ns"), scope)]
    scoped_kernels = len(scoped)
    device_keys = ("device", "context", "stream", "correlation", "graph_id", "graph_node_id", "start_ns", "end_ns")
    unique_kernels = len({tuple(row.get(key) for key in device_keys) for row in scoped}) if structure_ok else 0
    chain = []
    if structure_ok:
        chain = [reconcile_attempt(row, scope, requests, tasks, batches, by_task, split) for row in attempts]
    total = len(attempts)
    body = sum("body_ns" in row for row in chain)
    enqueue = sum(actual.get("documents") == expected["document_count"] for actual, expected in zip(chain, attempts))
    batch = sum("first_batch_id" in row for row in chain)
    terminal = sum(row.get("server_terminal", {}).get("status") == "completed"
                   and row["server_terminal"].get("status_code") == 200 for row in chain)
    task_rows = [task for row in chain for task in row.get("tasks", [])]
    complete_tasks = sum(len(task.get("tokenize", [])) == 1 and
                         [event.get("status") for event in task.get("transitions", [])
                          if event["event"] == "task_terminal"] == ["completed"] for task in task_rows)
    expected_tasks = sum(row["document_count"] for row in attempts)
    first_submitted = sum(row.get("first_submitted_ns") is not None for row in chain)
    first_kernel = sum(row.get("first_kernel_submitted_to_start_ns") is not None for row in chain)
    measured_ids = {batch_id for task in task_rows for batch_id in task.get("batch_ids", [])}
    submitted = sum(split.get(n, {}).get("submitted_rows", 0) for n in measured_ids)
    witness = next((split[n]["submitted_kernel_example"] for n in sorted(measured_ids)
                    if split.get(n, {}).get("submitted_kernel_example") is not None), None)
    request_keys = {(row["lane"], row["ordinal"]) for row in attempts}
    exact_requests = structure_ok and len(request_keys) == total and request_keys == requests.keys()
    return dict(passed=bool(total and structure_ok and phase_intact and exact_requests and body == enqueue == batch == terminal == total
                            and complete_tasks == expected_tasks and unique_kernels == scoped_kernels >= MIN_KERNELS
                            and submitted > 0 and witness is not None),
                checks=dict(server=server_ok, cupti=cupti_ok, both_batch_structures=structure_ok, exact_tagged_requests=exact_requests),
                coverage=dict(attempts=total, body=body, enqueue=enqueue, batch=batch, terminal=terminal,
                              complete_tasks=complete_tasks, expected_tasks=expected_tasks,
                              first_submitted=first_submitted, first_kernel_submitted=first_kernel),
                scoped_kernels=scoped_kernels, unique_scoped_kernels=unique_kernels, min_kernels=MIN_KERNELS,
                exactly_matched_submitted_rows=submitted,
                submitted_kernel_example=witness,
                host_phases=dict(active=phase_active, bound=phase_ok, intact_if_active=phase_intact,
                                 coverage=phase_coverage(batches, phases) if phase_ok else None,
                                 errors=dict(phase_errors)),
                error_counts=dict(server=dict(se), cupti=dict(ce), cuda_join=gaps),
                sha256=dict(server=server_sha, cupti=cupti_sha), bytes=dict(server=server_bytes, cupti=cuda_bytes),
                headers=dict(server=server["start"], cupti=cuda["start"]),
                footer=dict(server=server["end"], cupti=cuda["end"]))


def independent_canary(campaign, root, source, endpoint, payloads, reference, options, capacity_guard):
    canary = root.with_name(f"{root.name}-canary")
    capacity_guard()
    canary.mkdir(mode=0o700)
    (canary / "tmp").mkdir(mode=0o700)
    for name in (SERVER_BINARY, CUPTI_LIBRARY):
        shutil.copy2(root / name, canary / name)
    trace = canary / CUPTI_TRACE
    token = secrets.token_hex(16)
    options = replace(options, library=canary / CUPTI_LIBRARY, output=trace, token=token)
    with owned.temporary_reranker(campaign, job_root=canary, expected_root=source, gpu=1, ubatch=512, cupti=options) as extra:
        _, before = warm_scores(extra, endpoint, payloads, reference, rounds=2)
        owned.write_new(canary / "warm-before.safe.json", before)
        planning.require(before["pass_"] is True, "The pressure canary's warm scores or order changed")
        _, _, live_proof = extra.verify(require_drained=True)
        pid = live_proof["extra_reranker"]["api_pid"]
        planning.require(str(options.library) in mapped_files(pid)
                         and owned.sha(options.library) == extra.receipt["cupti_library_sha256"],
                         "The canary does not map the reviewed private profiler")
        scope = dict(collector_revision=2, host_phase_revision=1, run_token=token, server_pid=pid,
                     boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                     time_ns=os.readlink(f"/proc/{pid}/ns/time"), server_max_bytes=SERVER_LIMIT, max_bytes=options.max_bytes,
                     ingress_exclusive=True, server_idle_at_start=True, server_idle_at_end=True,
                     instrumented_server_sha256=options.binary_sha256,
                     host_phase_abi_sha256=extra.receipt["ts1"]["host_phase_abi_sha256"])
        planning.require(scope["time_ns"] == os.readlink("/proc/self/ns/time"), "Canary clock namespace differs")
        attempts, start_ns, end_ns, live = stress(endpoint, token, payloads, trace, capacity_guard, extra)
        scope.update(start_mono_ns=start_ns, end_mono_ns=end_ns)
        _, after = warm_scores(extra, endpoint, payloads, reference, rounds=1)
        owned.write_new(canary / "warm-after.safe.json", after)
        owned.write_new(canary / "scope.safe.json", scope)
        owned.write_new(canary / "stress-attempts.safe.json", attempts)
        extra.verify(require_drained=True)
    outcome = assess(canary, scope, attempts)
    outcome.update(schema="routecache.reranker-ts1.pressure-canary.v1", directory=str(canary),
                   live_kernels=live, before_scores_match=before["pass_"], after_scores_match=after["pass_"],
                   server_sha256=owned.sha(canary / SERVER_BINARY), library_sha256=owned.sha(canary / CUPTI_LIBRARY),
                   model_sha256=extra.receipt["model_sha256"], gateway_sha256=planning.sha(root / "candidate.bin"),
                   scope_sha256=owned.sha(canary / "scope.safe.json"), formal_acceptance=False)
    outcome["passed"] &= (outcome["before_scores_match"] is True and outcome["after_scores_match"] is True
                          and outcome["server_sha256"] == options.binary_sha256
                          and outcome["library_sha256"] == owned.sha(root / CUPTI_LIBRARY))
    owned.write_new(canary / "canary.safe.json", outcome)
    return outcome
