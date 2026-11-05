"""Opt-in M16 helpers for the separately frozen extreme-load experiment.

There is deliberately no executable service/load entry point in this module.
The root controller owns admission, process windows, clients and final cleanup.
Original NativeStack/Diagnostic shutdown, source and gzip rules are reused.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import threading
import time

import requests
import yaml

import l3harness as H
import storage_diagnostic as D
from perf_day_stack import NativeStack, exclusive_ports, merged, save_new, sha
from perf_day_sources import require


def inspect_v9(plan_path):
    """Read/hash the original plan, known build sources and all dependency assets."""
    plan_path = Path(plan_path).resolve(strict=True)
    plan = json.loads(plan_path.read_bytes())
    identity_path = plan_path.parent / "gateway-admission-identity.json"
    identity = json.loads(identity_path.read_bytes())
    repo = Path(__file__).resolve().parents[2]
    frozen = {str(repo / name): expected
              for name, expected in identity["go_sources_sha256"].items()}
    frozen.update(plan["source_hashes"])
    source_records, changed, missing = [], [], []
    for name, expected in sorted(frozen.items()):
        path = Path(name)
        if not path.is_file():
            missing.append(name)
            source_records.append(dict(path=name, expected_sha256=expected, actual_sha256=None))
            continue
        actual = sha(path)
        row = dict(path=name, bytes=path.stat().st_size,
                   expected_sha256=expected, actual_sha256=actual)
        source_records.append(row)
        if actual != expected:
            changed.append(row)
    assets = {}
    for name, asset in plan["assets"].items():
        path = Path(asset["path"])
        actual = sha(path) if path.is_file() else None
        assets[name] = dict(path=str(path), expected_sha256=asset["sha256"],
                            actual_sha256=actual,
                            bytes=path.stat().st_size if path.is_file() else None,
                            valid=actual == asset["sha256"])
    references = {}
    for name in ("candidate", "gateway_template"):
        item = plan[name]
        path = Path(item["path"])
        actual = sha(path) if path.is_file() else None
        references[name] = dict(path=str(path), expected_sha256=item["sha256"],
                                actual_sha256=actual, valid=actual == item["sha256"])
    return dict(schema="extreme_load_v9_identity_review_v1",
                plan=dict(path=str(plan_path), sha256=sha(plan_path)),
                build_identity=dict(path=str(identity_path), sha256=sha(identity_path)),
                build_source_count=len(identity["go_sources_sha256"]),
                source_union_count=len(frozen), source_records=source_records,
                missing=missing, changed=changed, assets=assets, references=references,
                valid=not missing and not changed
                and all(row["valid"] for row in assets.values())
                and all(row["valid"] for row in references.values()),
                scope="Hashes establish the known v9 source/build identity; no Git-commit equivalence claimed.")


def gateway_overrides(v9_plan, arm, ports, collection):
    """Preserve v9 mechanisms; G explicitly disables the registered optimization pack."""
    require(arm in ("D", "G", "O"), "explicit D/G/O arm required")
    result = copy.deepcopy(v9_plan["gateway_overrides"])
    result["server"]["listen"] = f"127.0.0.1:{ports['gateway']}"
    for model in result["models"]:
        for endpoint in model["endpoints"]:
            endpoint["url"] = f"http://127.0.0.1:{ports['mock']}"
    l3 = result["cache"]["l3"]
    l3["embedding"]["endpoint"] = f"http://127.0.0.1:{ports['embedding']}/v1/embeddings"
    l3["reranker"]["endpoint"] = f"http://127.0.0.1:{ports['reranker']}/rerank"
    l3["vector_store"].update(address=f"http://127.0.0.1:{ports['native_proxy']}", collection=collection)
    if arm in ("D", "G"):
        result["cache"]["enabled"] = False
        l3["enabled"] = False
        result["routing"]["max_concurrency_per_instance"] = 32
        result["routing"]["queue"]["enabled"] = False
    return result


def configuration_differences(template_path, g_overrides, o_overrides):
    """Return every actual rendered G/O difference; no implicit baseline tuning."""
    base = yaml.safe_load(Path(template_path).read_text(encoding="utf-8"))
    g_config, o_config = merged(base, g_overrides), merged(base, o_overrides)
    result = []
    absent = object()

    def visit(g_value, o_value, prefix):
        if isinstance(g_value, dict) and isinstance(o_value, dict):
            for name in sorted(g_value.keys() | o_value.keys()):
                visit(g_value.get(name, absent), o_value.get(name, absent), prefix + [name])
        elif g_value != o_value:
            result.append(dict(path=".".join(prefix),
                               G=None if g_value is absent else g_value,
                               O=None if o_value is absent else o_value,
                               G_absent=g_value is absent, O_absent=o_value is absent))

    visit(g_config, o_config, [])
    return result


class ExtremeStack(NativeStack):
    """Original owned stack with a Mock-only dependency path for D and G.

    O uses the original native stack/source observer without changed semantics.
    G keeps the same gateway binary/backend transport, with cache/L3 off.
    D never starts a gateway. Caller freezes D gzip_closed_gateway_logs=false.
    """

    def __init__(self, diag, plan, out):
        require(plan.get("arm") in ("D", "G", "O"), "explicit extreme-load arm required")
        self.arm = plan["arm"]
        if self.arm == "D":
            require(plan.get("gzip_closed_gateway_logs") is False,
                    "D has no Gateway logs; freeze closed-log gzip as false")
        super().__init__(diag, plan, out)

    def prepare(self):
        result = super().prepare()
        if self.arm in ("D", "G"):
            require(self.business["cache"]["enabled"] is False
                    and self.business["cache"]["l3"]["enabled"] is False,
                    "G/D must explicitly disable cache and L3")
        return result

    def start_dependencies(self):
        if self.arm == "O":
            return super().start_dependencies()
        require(self.prepared is not None and not self.group._procs,
                "dependencies already started/unprepared")
        used_ports = [self.ports["mock"]] + ([self.ports["gateway"]] if self.arm == "G" else [])
        save_new(self.out / "ports-before.json", exclusive_ports(used_ports))

        def start_mock():
            proc = self.group.spawn("mock", self.commands["mock"])
            with self._h_context():
                H.wait_http(f"http://127.0.0.1:{self.ports['mock']}/health", timeout=60)
            return proc

        self._action("start_seeded_mock", "service", start_mock)
        return dict(arm=self.arm, native_services_started=False,
                    source_collection="not_applicable_cache_off", actions=self.actions,
                    health_counts=self.http.counts)

    def start_business_gateway(self):
        require(self.arm != "D", "D is direct Mock; no Gateway process permitted")
        return super().start_business_gateway()

    def resource_floor(self, stage):
        # Retain the original floor, then enforce any tighter newly frozen floor.
        observed = super().resource_floor(stage)
        memory_floor = self.plan.get("min_available_memory_bytes", 6 * 1073741824)
        memory_reserve = self.plan.get("next_action_memory_reserve_bytes", 0)
        disk_floor = self.plan.get("min_free_disk_bytes", 2 * 1073741824)
        require(type(memory_floor) is int and memory_floor >= 6 * 1073741824
                and type(memory_reserve) is int and memory_reserve >= 0
                and type(disk_floor) is int and disk_floor >= 2 * 1073741824,
                "new host floors may only tighten the original floors")
        admission = dict(stage=stage, min_available_memory_bytes=memory_floor,
                         next_action_memory_reserve_bytes=memory_reserve,
                         required_memory_bytes=memory_floor + memory_reserve,
                         required_disk_bytes=disk_floor, **observed)
        if (observed["host_available_physical_bytes"] < memory_floor + memory_reserve
                or observed["volume_free_bytes"] < disk_floor):
            self.diag.fail("extreme_host_resource_floor", admission)
            self.diag.check()
        self.diag.event("EXTREME_HOST_RESOURCE_ADMISSION", **admission)
        return observed


class RuntimeSampler:
    """Default-off bounded sampling, with full read-only endpoint receipts.

    It samples the original public Mock/Gateway Prometheus endpoints.
    G/O have identical endpoint cadence. HTTP errors remain explicit and make
    diagnosis incomplete; the sampler never changes business policies.
    """

    def __init__(self, stack, directory, *, enabled=False, interval_seconds=1,
                 max_bytes=16 * 1048576, response_limit_bytes=262144,
                 observe_host_processes=False):
        require(type(enabled) is bool and type(interval_seconds) in (int, float)
                and math.isfinite(interval_seconds) and interval_seconds >= 1,
                "explicit bounded runtime sampling policy required")
        require(type(max_bytes) is int and max_bytes > 0
                and type(response_limit_bytes) is int and response_limit_bytes > 0,
                "explicit positive runtime sampling byte bounds required")
        require(type(observe_host_processes) is bool, "host process observation must be explicit bool")
        self.stack, self.directory = stack, Path(directory)
        self.enabled, self.interval = enabled, interval_seconds
        self.max_bytes, self.response_limit = max_bytes, response_limit_bytes
        self.observe_host_processes = observe_host_processes
        self.done, self.thread = threading.Event(), None
        self.failure, self.count, self.written = None, 0, 0
        self.started_ns = self.closed_ns = None

    def _request(self, session, name, url):
        start = time.monotonic_ns()
        result = dict(endpoint=name, url=url, start_monotonic_ns=start,
                      status=None, body_bytes=None, body_sha256=None,
                      response=None, error=None)
        try:
            require(name in ("mock_metrics", "gateway_metrics"),
                    "only frozen public Prometheus endpoints may be sampled")
            with session.get(url, headers={},
                             timeout=2, stream=True) as response:
                result["status"] = response.status_code
                body = bytearray()
                for chunk in response.iter_content(65536):
                    require(len(body) + len(chunk) <= self.response_limit,
                            "runtime response byte limit exceeded")
                    body.extend(chunk)
                result.update(body_bytes=len(body), body_sha256=hashlib.sha256(body).hexdigest())
                result["response"] = bytes(body).decode("utf-8")
                response.raise_for_status()
        except Exception as exc:
            result["error"] = dict(type=type(exc).__name__, detail=str(exc))
        result["end_monotonic_ns"] = time.monotonic_ns()
        return result

    def start(self):
        if not self.enabled:
            return dict(enabled=False, state="not_started")
        require(self.thread is None and self.started_ns is None, "runtime sampler already started")
        self.directory.mkdir(exist_ok=False)
        path = self.directory / "runtime-samples.jsonl"
        self.started_ns = time.monotonic_ns()
        initial_processes = host_process_snapshot(self.stack.diag) if self.observe_host_processes else None
        if initial_processes is not None:
            initial_raw = json.dumps(initial_processes, sort_keys=True, ensure_ascii=True,
                                     separators=(",", ":")).encode()
            require(len(initial_raw) <= self.max_bytes, "initial host process evidence cap exceeded")
            with (self.directory / "host-processes-before.json").open("xb") as output:
                require(output.write(initial_raw) == len(initial_raw), "initial host process short write")
            self.written += len(initial_raw)
            check_host_process_snapshot(self.stack.diag, initial_processes)

        def worker():
            try:
                with path.open("xb") as output, requests.Session() as session:
                    session.trust_env = False
                    while not self.done.is_set():
                        tick = time.monotonic()
                        endpoints = [("mock_metrics", f"http://127.0.0.1:{self.stack.ports['mock']}/metrics")]
                        if self.stack.arm != "D":
                            endpoints += [("gateway_metrics", self.stack.gateway_url + "/metrics")]
                        processes = host_process_snapshot(self.stack.diag) if self.observe_host_processes else None
                        import psutil
                        available_memory = psutil.virtual_memory().available
                        row = dict(sample=self.count, monotonic_ns=time.monotonic_ns(),
                                   requests=[self._request(session, *pair) for pair in endpoints],
                                   host_processes=processes,
                                   host_available_physical_bytes=available_memory,
                                   host_memory_floor_bytes=self.stack.plan.get("min_available_memory_bytes", 6 * 1073741824))
                        raw = (json.dumps(row, sort_keys=True, ensure_ascii=True, separators=(",", ":")) + "\n").encode()
                        require(self.written + len(raw) <= self.max_bytes, "runtime sampler evidence cap exceeded")
                        require(output.write(raw) == len(raw), "runtime sample short write")
                        output.flush()
                        self.written += len(raw)
                        self.count += 1
                        check_runtime_memory_floor(self.stack.diag, self.stack.plan, available_memory)
                        if processes is not None:
                            check_host_process_snapshot(self.stack.diag, processes)
                        if any(item["error"] is not None for item in row["requests"]):
                            raise RuntimeError("runtime observation HTTP failed; retained in raw sample")
                        self.done.wait(max(0, self.interval - (time.monotonic() - tick)))
            except Exception as exc:
                self.failure = dict(type=type(exc).__name__, detail=str(exc))
                self.stack.diag.fail("extreme_runtime_observation_failed", self.failure)

        self.thread = threading.Thread(target=worker, name="extreme-runtime-sampler", daemon=True)
        self.thread.start()
        return dict(enabled=True, path=str(path), interval_seconds=self.interval)

    def close(self):
        self.done.set()
        if self.thread is not None:
            self.thread.join(8)
            if self.thread.is_alive():
                self.failure = dict(type="ThreadExitUnconfirmed", detail="runtime sampler exceeded close grace")
                self.stack.diag.fail("extreme_runtime_observation_exit_unconfirmed", self.failure)
        self.closed_ns = time.monotonic_ns()
        path = self.directory / "runtime-samples.jsonl"
        return dict(schema="extreme_load_runtime_sampler_close_v1", enabled=self.enabled,
                    closed=self.thread is None or not self.thread.is_alive(),
                    path=str(path) if self.enabled else None,
                    sha256=sha(path) if path.is_file() else None,
                    bytes=self.written, samples=self.count, failure=self.failure,
                    started_monotonic_ns=self.started_ns, closed_monotonic_ns=self.closed_ns,
                    observe_host_processes=self.observe_host_processes,
                    continuous_memory_gate="Only the frozen minimum; next-action reserve is not a continuous threshold.",
                    scope="Discrete read-only endpoint samples; no unsampled peak or isolated sampler CPU guarantee.")


def check_runtime_memory_floor(diag, plan, available_bytes):
    floor = plan.get("min_available_memory_bytes", 6 * 1073741824)
    require(type(floor) is int and floor >= 6 * 1073741824
            and type(available_bytes) is int and available_bytes >= 0,
            "runtime memory observation/floor must be valid byte counts")
    if available_bytes < floor:
        diag.fail("extreme_runtime_memory_floor", dict(host_available_physical_bytes=available_bytes,
                  min_available_memory_bytes=floor, scope="continuous minimum; no next-action reserve"))
        diag.check()
    return dict(host_available_physical_bytes=available_bytes, min_available_memory_bytes=floor)


def host_process_snapshot(diag, *, iterator=None):
    """Record only PID/name/create-time, with registered live-handle exclusion.

    A caller may inject an iterator for offline qualification. External command
    lines are deliberately neither requested nor inspected.
    """
    if iterator is None:
        import psutil
        iterator = psutil.process_iter(["pid", "name", "create_time"], ad_value=None)
    registered = {proc.pid for _, proc in diag.procs if proc.poll() is None}
    processes, unowned, missing_names = [], [], []
    for proc in iterator:
        info = proc.info
        row = dict(pid=info["pid"], name=info.get("name"), create_time=info.get("create_time"))
        processes.append(row)
        name = row["name"]
        if not isinstance(name, str) or not name:
            if row["pid"] not in (0, 4):
                missing_names.append(row["pid"])
            continue
        folded = name.casefold()
        if (folded == "go.exe" or folded.endswith(".test.exe")) and row["pid"] not in registered:
            unowned.append(row)
    return dict(sample_unix_ns=time.time_ns(), processes=sorted(processes, key=lambda row: row["pid"]),
                registered_live_pids=sorted(registered), unowned_heavy_work=unowned,
                unobserved_name_pids=sorted(missing_names),
                scope="Process names and creation times only; missing names remain unknown. Heavy-work detection covers readable names; no command-line collection or external-process control.")


def check_host_process_snapshot(diag, snapshot):
    if snapshot["unowned_heavy_work"]:
        diag.fail("unowned_host_heavy_work", dict(processes=snapshot["unowned_heavy_work"]))
        diag.check()
    return snapshot


def assert_no_unowned_heavy_work(diag):
    """Root calls before starting a service/build/load window; never kills others."""
    return check_host_process_snapshot(diag, host_process_snapshot(diag))


def resource_snapshot(directory, processes=()):
    """Host/process counters and disk free; no process starts, stops or HTTP."""
    directory = Path(directory).resolve(strict=True)
    return dict(resources=D.resource_observation(processes),
                volume_free_bytes=shutil.disk_usage(directory).free,
                python_pid=os.getpid(), sampled_monotonic_ns=time.monotonic_ns())
