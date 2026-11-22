"""Bind one native gateway window to the only reranker launched with CUPTI."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import time
from urllib.parse import urlsplit

import psutil
import yaml

import extra_reranker as owned
import resident_services as resident
from planning_policy_trial import OUTPUT_RESERVE_BYTES, POLICY, POLICY_ENV
from rerank_http_timing_report import TIMING_ENV, _timing_rows


GATEWAY_SHA = "7ff7c98d323bb107b73dfb23948d47216349e97497fe37984723bc01b3e96048"
PERFORMANCE_LOCK = resident.DATA_DISK / "routecache-real4-performance.lock"


def hold_performance_lock(lock):
    import fcntl

    fd = lock.fileno()
    resident.require(not PERFORMANCE_LOCK.is_symlink()
                     and os.path.samestat(os.fstat(fd), PERFORMANCE_LOCK.stat()),
                     "The CUPTI scope needs the original performance lock")
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def identity_snapshot(campaign, extra, case, gateway_birth):
    receipt = extra.receipt
    resident.require(owned.REGISTRY.is_file() and not owned.REGISTRY.is_symlink()
                     and owned.read(owned.REGISTRY) == receipt, "The CUPTI clone registration changed")
    _, _, proof = extra.verify(require_drained=True)
    server = proof["extra_reranker"]
    resident.require(server["api_pid"] == receipt["pid"] and server["birth"] == receipt["birth"]
                     and server["port"] == owned.EXTRA_PORT and server["gpu_index"] == 1
                     and server["startup"]["n_batch"] == server["startup"]["n_ubatch"] == 512
                     and server["processing"] == server["deferred"] == 0,
                     "The owned GPU1 512 reranker is not idle or changed identity")

    root = case.parent
    binary, configuration = root / "gateway", case / "gateway.yaml"
    log = case / "gateway.log"
    frontend = campaign.FRONTEND
    args = [str(binary), "-config", str(configuration)]
    resident.require(frontend is not None and frontend.poll() is None and frontend.args == args,
                     "The measured gateway is not the owned case process")
    if gateway_birth is None:
        gateway_birth = psutil.Process(frontend.pid).create_time()
    gateway = resident.process(frontend.pid, gateway_birth)
    birth = gateway.create_time()
    env = gateway.environ()
    expected = {POLICY_ENV: POLICY, "ROUTECACHE_PLANNING_DEFER_RERANK": "1", TIMING_ENV: "1"}
    resident.require(gateway.cmdline() == args and gateway.ppid() == os.getpid()
                     and binary.samefile(Path(f"/proc/{gateway.pid}/exe"))
                     and log.samefile(Path(f"/proc/{gateway.pid}/fd/1"))
                     and all(env.get(key) == value for key, value in expected.items())
                     and env.get("ROUTECACHE_RERANK_NO_SPECULATION", "0") == "0",
                     "The gateway executable, HTTP timing, planning or startup log changed")

    resident.require(owned.sha(binary) == GATEWAY_SHA, "The profiled window requires the frozen gateway")
    config = yaml.safe_load(configuration.read_bytes())
    endpoint = urlsplit(config["cache"]["l3"]["reranker"]["endpoint"])
    resident.require(endpoint.scheme == "http" and endpoint.netloc == "127.0.0.1:18193",
                     "The measured gateway does not use the owned reranker")
    starts, _, _, _ = _timing_rows(log)
    resident.require(len(starts) == 1 and starts[0][0] == gateway.pid, "Gateway HTTP timing start is not unique")

    trace_env = receipt["work_env"]
    library = Path(trace_env["CUDA_INJECTION64_PATH"])
    with Path(f'/proc/{server["api_pid"]}/maps').open(encoding="utf-8", errors="replace") as stream:
        mappings = (line.split(maxsplit=5) for line in stream)
        loaded = {row[5].rstrip("\n") for row in mappings if len(row) == 6 and "x" in row[1]}
    resident.require(str(library) in loaded and library.resolve(strict=True) == library
                     and owned.sha(library) == receipt["cupti_library_sha256"],
                     "The owned server does not map the expected profiler library")
    token = trace_env["ROUTECACHE_CUPTI_TOKEN"]
    trace = Path(trace_env["ROUTECACHE_CUPTI_FILE"])
    cap_env = trace_env.get("ROUTECACHE_CUPTI_MAX_BYTES")
    if cap_env is not None:
        limit = owned.CUPTI_EXPANDED_MAX_BYTES
        capacity = receipt.get("cupti_output_capacity", {})
        available = capacity.get("output_free_bytes") if isinstance(capacity, dict) else None
        resident.require(cap_env == str(limit) and trace.parent == root and trace.resolve(strict=True) == trace
                         and trace.is_file() and trace.stat().st_size <= limit
                         and type(available) is int and available >= OUTPUT_RESERVE_BYTES + limit
                         and capacity.get("trace") == str(trace) and capacity.get("max_bytes") == limit
                         and capacity.get("output_reserve_bytes") == OUTPUT_RESERVE_BYTES,
                         "The expanded CUPTI trace lacks its system output reserve witness")
    with trace.open("rb") as stream:
        header = json.loads(stream.readline(4096))
        clock = json.loads(stream.readline(4096))
    resident.require(("max_bytes" not in header) if cap_env is None else
                     type(header.get("max_bytes")) is int and header["max_bytes"] == limit,
                     "The CUPTI header limit differs from the owned launch")
    namespace = os.readlink("/proc/self/ns/time")
    boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    latency = trace_env["ROUTECACHE_CUPTI_LATENCY"] == "1"
    launch_api = trace_env.get("ROUTECACHE_CUPTI_LAUNCH_API") == "1"
    llama_cpu = trace_env.get("ROUTECACHE_CUPTI_LLAMA_CPU") == "1"
    if llama_cpu:
        provider = Path(receipt["llama_cpu_provider"])
        resident.require(launch_api and trace_env.get("LD_PRELOAD") == str(library)
                         and trace_env.get("ROUTECACHE_CUPTI_LLAMA_PROVIDER") == str(provider)
                         and str(provider) in loaded and provider.resolve(strict=True) == provider
                         and owned.sha(provider) == owned.CUPTI_LLAMA_PROVIDER_SHA,
                         "The owned server does not map the expected libllama provider")
    resident.require(header["event"] == "start" and header["pid"] == server["api_pid"]
                     and header["run_token"] == token and header["boot_id"] == boot and header["time_ns"] == namespace
                     and type(header["cupti_version"]) is int and header["cupti_version"] == 26
                     and header["clock_step_guard"] is True
                     and header["latency_requested"] is latency and header["latency_enabled"] is latency
                     and header.get("launch_api_requested", False) is launch_api
                     and header.get("launch_api_enabled", False) is launch_api
                     and header.get("llama_cpu_requested", False) is llama_cpu
                     and header.get("llama_cpu_enabled", False) is llama_cpu
                     and namespace == os.readlink(f"/proc/{gateway.pid}/ns/time")
                     == os.readlink(f'/proc/{server["api_pid"]}/ns/time'),
                     "The tracer identity, mode, boot or time namespace differs")
    resident.require(clock["event"] == "clock" and 0 < clock["mono_before_ns"] <= clock["cupti_ns"]
                     <= clock["mono_after_ns"] and clock["wall_ns"] > 0,
                     "The profiler did not establish its initial clock bracket")
    witness = dict(gateway_pid=gateway.pid, gateway_birth=birth, gateway_sha256=GATEWAY_SHA,
                   gateway_process_start_time_seconds=str(starts[0][1]), gateway_config_sha256=owned.sha(configuration),
                   server_pid=server["api_pid"], server_birth=server["birth"], run_token=token,
                   boot_id=boot, time_ns=namespace)
    if launch_api:
        witness["launch_api_enabled"] = True
    if llama_cpu:
        witness["llama_cpu_enabled"] = True
    if cap_env is not None:
        witness["max_bytes"] = limit
    return witness


@contextmanager
def capture_scope(campaign, extra, case, *, lock, ingress_exclusive):
    """Wrap one native case after warmup and attest exclusive measured rerank ingress.

    The assertion covers direct clients, other gateways, probes and background
    requests throughout the window and final idle check.
    """
    hold_performance_lock(lock)
    scope_path = case / "scope.json"
    resident.require(ingress_exclusive is True and case.resolve(strict=True) == case
                     and Path(extra.receipt["cwd"]) == case.parent and not os.path.lexists(scope_path),
                     "Use a fresh case and explicitly confirm exclusive rerank request ingress")
    before = identity_snapshot(campaign, extra, case, None)
    start_ns = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    yield
    extra.drain()
    end_ns = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    after = identity_snapshot(campaign, extra, case, before["gateway_birth"])
    resident.require(before == after and start_ns < end_ns, "The measured CUPTI scope changed identity")
    hold_performance_lock(lock)
    owned.write_new(scope_path, dict(schema="routecache.reranker-cupti.scope.v1", **before,
                                    start_mono_ns=start_ns, end_mono_ns=end_ns, ingress_exclusive=True,
                                    ingress_evidence="operator_assertion", server_idle_at_start=True,
                                    server_idle_at_end=True))
