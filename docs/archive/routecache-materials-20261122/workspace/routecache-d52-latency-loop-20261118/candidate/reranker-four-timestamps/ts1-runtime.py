"""Bind the source-instrumented 18193 clone to the reviewed TS1 artifacts."""

from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import time

import extra_reranker as owned
import resident_services as resident


GATEWAY_SHA = "25db53aca11921d020860886dd09cd6dd28a76a43999f184e39afddf2afe67ec"
GATEWAY_ENV = "ROUTECACHE_TS1_SCOPE"
SERVER_LIMIT = 16 * 1024 * 1024
SERVER_TRACE = "ts1-server.jsonl"
CUPTI_TRACE = "ts1-cupti.jsonl"
SERVER_BINARY = "llama-server-ts1"
CUPTI_LIBRARY = "reranker-ts1.so"
HOST_PHASE_ABI = "reranker-ts2-symbol-abi-readonly.safe.json"
HOST_PHASE_ABI_SHA = "873c395ae3bf5cd9f8cf00bc5caf02f6a3e540c449e3e20044a239a3a85c55a9"
HOST_PHASE_PROVIDERS = {
    "ROUTECACHE_TS1_HOST_LLAMA_PROVIDER": "libllama.so.0.0.0",
    "ROUTECACHE_TS1_HOST_GGML_PROVIDER": "libggml-base.so.0.9.5",
}
SHARED_LIBRARIES = {
    "libllama.so.0.0.0": owned.CUPTI_LLAMA_PROVIDER_SHA,
    "libmtmd.so.0.0.0": "e25291440c17c0feb3721278318104c077ffc3f0eb1b29dd20bb1991d1d74489",
    "libggml.so.0.9.5": "3800e1dc52a5ed9fead47c9add3ebbaf94fe50a8046f9a409b35adf89de22b8c",
    "libggml-base.so.0.9.5": "8666654fb81505be9f395c264b737744bf919413fb70ea4db1c735c633ca347f",
    "libggml-cpu.so.0.9.5": "0ff55e2ed24239d644e8c8aa064a16bf51c63630ec2b48a5a94e124e17d44f04",
    "libggml-cuda.so.0.9.5": "a33b0ad60f704bc6bbdce32d434a8c35a9631a61fccd34d61185e4f9f3d5fdbe",
}


def phase_provider_env(libraries, receipt):
    resident.require(receipt.is_file() and not receipt.is_symlink() and owned.sha(receipt) == HOST_PHASE_ABI_SHA,
                     "The sealed host-phase ABI receipt differs")
    proof = owned.read(receipt)
    resident.require(proof.get("schema") == "routecache.ts2-symbol-abi-read-only.v1", "The host-phase ABI scope differs")
    providers = {}
    for key, name in HOST_PHASE_PROVIDERS.items():
        record = proof["libraries"][name]
        path = record["path"]
        resident.require(Path(path).name == name and libraries.get(path) == record["sha256"] == SHARED_LIBRARIES[name],
                         f"The host-phase provider differs: {name}")
        providers[key] = path
    return providers


@dataclass(frozen=True)
class TS1Trace(owned.CuptiTrace):
    binary_sha256: str = ""

    def environment(self, root, inherited):
        variables = super().environment(root, inherited)
        events = root / SERVER_TRACE
        resident.require(self.library == root / CUPTI_LIBRARY and self.output == root / CUPTI_TRACE
                         and self.max_bytes == owned.CUPTI_EXPANDED_MAX_BYTES
                         and self.latency and self.launch_api and not self.llama_cpu
                         and not os.path.lexists(events)
                         and re.search(r"[:\s]", os.path.splitdrive(str(self.library))[1]) is None
                         and not any(key in inherited for key in ("LD_PRELOAD", "LD_AUDIT", GATEWAY_ENV,
                                                                  "ROUTECACHE_TS1_SERVER_FILE", *HOST_PHASE_PROVIDERS)),
                         "TS1 requires the private clone, fresh traces and explicit submission sampling")
        variables.update(ROUTECACHE_CUPTI_TS1="1", ROUTECACHE_TS1_SCOPE=self.token,
                         ROUTECACHE_TS1_SERVER_FILE=str(events), LD_PRELOAD=str(self.library))
        return variables

    def bind(self, root, original_executable):
        binary = root / SERVER_BINARY
        resident.require(re.fullmatch(r"[a-f0-9]{64}", self.binary_sha256)
                         and self.binary_sha256 != owned.CUPTI_EXECUTABLE_SHA
                         and binary.resolve(strict=True) == binary and binary.is_file() and os.access(binary, os.X_OK)
                         and owned.sha(binary) == self.binary_sha256,
                         "TS1 requires the reviewed server executable in the private job")
        libraries = {str(original_executable.parent / name): digest for name, digest in SHARED_LIBRARIES.items()}
        for path, digest in libraries.items():
            file = Path(path)
            resident.require(file.resolve(strict=True) == file and owned.sha(file) == digest,
                             f"The original reranker library differs: {file.name}")
        providers = phase_provider_env(libraries, Path(__file__).with_name(HOST_PHASE_ABI))
        return dict(executable=str(binary), executable_sha256=self.binary_sha256, libraries=libraries,
                    server_max_bytes=SERVER_LIMIT, host_phase_providers=providers, host_phase_abi_sha256=HOST_PHASE_ABI_SHA)


def mapped_files(pid):
    with Path(f"/proc/{pid}/maps").open(encoding="utf-8") as stream:
        mappings = (row.split(maxsplit=5) for row in stream)
        return {row[5].rstrip("\n") for row in mappings if len(row) == 6 and "x" in row[1] and row[5].startswith("/")}


def verify_libraries(binding, pid):
    mapped = mapped_files(pid)
    for path, digest in binding["libraries"].items():
        file = Path(path)
        resident.require(path in mapped and owned.sha(file) == digest,
                         f"The owned TS1 server does not map the original {file.name}")


def trace_header(path):
    resident.require(path.is_file() and path.resolve(strict=True) == path, "TS1 trace is absent or redirected")
    with path.open("rb") as stream:
        return json.loads(stream.readline(4096))


def snapshot(campaign, extra, case, gateway_birth):
    from scope import identity_snapshot

    proof = identity_snapshot(campaign, extra, case, gateway_birth, gateway_sha256=GATEWAY_SHA)
    environment = extra.receipt["work_env"]
    root = case.parent
    gateway = resident.process(proof["gateway_pid"], proof["gateway_birth"])
    cup_header, service_header = (trace_header(root / name) for name in (CUPTI_TRACE, SERVER_TRACE))
    resident.require(environment.get(GATEWAY_ENV) == gateway.environ().get(GATEWAY_ENV) == proof["run_token"]
                     and cup_header.get("ts1_enabled") is True
                     and service_header.get("event") == "start" and service_header.get("scope") == proof["run_token"]
                     and service_header.get("pid") == proof["server_pid"]
                     and all(service_header.get(key) == proof[key] for key in ("boot_id", "time_ns"))
                     and service_header.get("max_bytes") == SERVER_LIMIT
                     and service_header.get("correlation_bridge") is True
                     and (root / SERVER_TRACE).stat().st_size <= SERVER_LIMIT,
                     "TS1 gateway, server, symbol bridge or trace identity is unproved")
    capacity = extra.receipt["cupti_output_capacity"]
    resident.require(capacity["output_free_bytes"] >= capacity["output_reserve_bytes"] + proof["max_bytes"] + SERVER_LIMIT,
                     "The combined TS1 trace reservation is unproved")
    return dict(proof, server_max_bytes=SERVER_LIMIT, instrumented_server_sha256=extra.receipt["executable_sha256"],
                host_phase_abi_sha256=extra.receipt["ts1"]["host_phase_abi_sha256"],
                collector_revision=2, host_phase_revision=1)


@contextmanager
def capture_ts1(campaign, extra, case, lock):
    from scope import hold_performance_lock

    hold_performance_lock(lock)
    path = case / "scope.json"
    resident.require(case.resolve(strict=True) == case and str(case.parent) == extra.receipt["cwd"]
                     and not os.path.lexists(path), "TS1 needs a fresh owned case")
    before = snapshot(campaign, extra, case, None)
    start = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    yield
    extra.drain()
    end = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    after = snapshot(campaign, extra, case, before["gateway_birth"])
    hold_performance_lock(lock)
    resident.require(before == after and start < end, "TS1 owned observations changed")
    owned.write_new(path, dict(schema="routecache.reranker-ts1.scope.v1", **before,
                               start_mono_ns=start, end_mono_ns=end, ingress_exclusive=True,
                               server_idle_at_start=True, server_idle_at_end=True))
