"""Owned native dependencies for explicit day-performance faces; no chat API."""
from __future__ import annotations

import contextlib
import copy
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import socket
import stat
import threading
import time
import requests

import l3harness as H
import storage_diagnostic as D
import yaml

from bounded80 import PreparationHTTP
from perf_day_sources import (CaptureLimits, NativeCaptureConsumer, NativeCaptureProxy,
                              SourceLimits, canonical, fingerprint, inspect_native_point,
                              json_value, parse_loadgen_record, require)


KEYWORDS = {"entry_kind", "tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
            "constraint_scope", "extra_scope", "prompt_scope"}
CLOSED_LOG_GZIP_CAP = 24 * 1048576


@contextlib.contextmanager
def closed_log_read_handle(path):
    """Windows denies every concurrent write handle; existing receiver is untouched."""
    require(os.name == "nt", "closed log writer-handle proof requires Windows")
    import ctypes
    import msvcrt
    from ctypes import wintypes as W
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID, W.DWORD, W.DWORD, W.HANDLE]
    kernel.CreateFileW.restype = W.HANDLE
    handle = kernel.CreateFileW(str(path), 0x80000000, 1 | 4, None, 3, 0x08000000, None)
    require(handle != ctypes.c_void_p(-1).value, "closed log write handles unconfirmed: " + str(ctypes.get_last_error()))
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except Exception:
        kernel.CloseHandle.argtypes = [W.HANDLE]
        kernel.CloseHandle(handle)
        raise
    with os.fdopen(fd, "rb") as stream:
        yield stream


def ordinary_log_stamp(path):
    D.reject_links(path)
    value = path.lstat()
    require(stat.S_ISREG(value.st_mode) and value.st_nlink == 1, "ordinary single-link Gateway log required")
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)


class _CappedLogWriter:
    def __init__(self, stream, budget, diag):
        self.stream, self.budget, self.diag = stream, budget, diag
        self.digest = hashlib.sha256()
    def write(self, raw):
        self.diag.check()
        require(self.budget["written"] + len(raw) <= CLOSED_LOG_GZIP_CAP, "closed Gateway gzip aggregate cap exceeded")
        written = self.stream.write(raw)
        if written:
            self.budget["written"] += written
            self.digest.update(raw[:written])
        require(written == len(raw), "closed Gateway gzip short write")
        return written
    def flush(self):
        self.stream.flush()


class _HashedLogReader:
    def __init__(self, stream, diag):
        self.stream, self.diag = stream, diag
        self.digest, self.count = hashlib.sha256(), 0
    def read(self, size=-1):
        self.diag.check()
        raw = self.stream.read(min(size, 65536) if size >= 0 else 65536)
        self.digest.update(raw); self.count += len(raw)
        return raw


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1048576), b""):
            digest.update(chunk)
    return digest.hexdigest()


def save_new(path, value):
    with Path(path).open("xb") as output:
        output.write(canonical(value))


def merged(base, overrides):
    result = copy.deepcopy(base)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merged(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def gateway_command(binary, cfg, drain_seconds):
    require(type(drain_seconds) is int and drain_seconds in (0, 8), "Gateway shutdown drain must be absent/0 or explicit8")
    argv = [binary, "-config", str(cfg)]
    return argv + (["-semantic-shutdown-drain", "8s"] if drain_seconds else [])


def validate_semantic_shutdown_ack(rows, returncode, drain_seconds):
    require(drain_seconds == 8 and type(drain_seconds) is int, "explicit8s drain required for acknowledgement")
    success = [row for row in rows if row.get("msg") == "semantic_shutdown_drained"]
    failed = [row for row in rows if row.get("msg") == "semantic_shutdown_failed"]
    require(type(returncode) is int and returncode == 0, "Gateway original process did not exit0")
    require(len(success) == 1 and not failed, "one successful semantic shutdown acknowledgement required")
    ack = success[0]
    require(ack.get("http_drained") is True and ack.get("worker_joined") is True
            and ack.get("fanout_cleanup_after_http") is True and ack.get("forced_cancel") is False,
            "semantic shutdown was not drained/joined with the declared HTTP-first cleanup order")
    for name in ("queued_tasks_at_request", "active_work_at_request", "pending_semantic_tasks", "active_work_after_join", "drain_budget_ms"):
        require(type(ack.get(name)) is int and ack[name] >= 0, "semantic shutdown count missing/invalid: " + name)
    require(ack["active_work_after_join"] == 0 and ack["drain_budget_ms"] == 8000, "semantic shutdown terminal state/budget differs")
    elapsed = ack.get("elapsed_ms")
    require(type(elapsed) in (int, float) and math.isfinite(elapsed) and 0 <= elapsed <= 8000,
            "semantic shutdown elapsed time missing/outside shared8s budget")
    return ack


def exclusive_ports(ports):
    sockets = []
    try:
        for port in ports:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sockets.append(sock)
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind(("127.0.0.1", port))
        return dict(ports=list(ports), exclusive_bind=True, checked_unix_ns=time.time_ns())
    finally:
        for sock in sockets:
            sock.close()


class RegisteredGroup(H.ProcessGroup):
    def __init__(self, diag, directory, env, commands):
        super().__init__(directory)
        self.diag, self.env, self.commands = diag, env, commands

    def spawn(self, label, argv, env=None, cwd=None):
        requested = list(argv)
        expected = self.commands.get(label)
        if label in ("gateway-helper", "gateway-business") and expected is not None \
                and expected[-2:] == ["-semantic-shutdown-drain", "8s"] and argv == expected[:-2]:
            argv = list(expected)
        require(argv == self.commands.get(label), "service argv differs from prepared command: " + label)
        target = self.diag.prepare_qdrant_startup() if label == "qdrant" else None
        with self.diag.lock:
            proc = super().spawn(label, argv, env=self.env if env is None else env,
                                 cwd=cwd or self.diag.out / "runtime")
            self.diag.register_process(label, proc)
            if target is not None:
                self.diag.arm_qdrant_startup(label, proc, target)
        self.diag.event("NATIVE_STACK_SPAWN", label=label, pid=proc.pid, argv=argv,
                        harness_requested_argv=requested if requested != argv else None)
        return proc


class NativeStack:
    def __init__(self, diag, plan, out):
        self.diag, self.plan = diag, copy.deepcopy(plan)
        face_out = D.owned_target(diag.root, Path(out).absolute())
        self.out = face_out / "native-stack" if face_out == diag.out else face_out
        self.deadline = time.monotonic() + plan["wall_limit_seconds"] - sum(plan.get(name, 0) for name in
            ("cleanup_reserve_seconds", "audit_timeout_seconds", "evidence_reserve_seconds"))
        self.runtime = D.owned_target(diag.root, diag.out / "runtime")
        self.assets, self.ports = plan["assets"], plan["ports"]
        names = {"qdrant_http", "qdrant_grpc", "embedding", "reranker", "mock", "gateway", "native_proxy"}
        require(set(self.ports) == names and all(type(p) is int and 1 <= p <= 65535 for p in self.ports.values())
                and len(set(self.ports.values())) == len(names), "seven unique explicit native ports required")
        require(diag.collection == plan["collection"], "Diagnostic current collection differs from native stack")
        self.native_proxy = self.native_consumer = self.group = self.stack = None
        self.consumer_lock = threading.RLock()
        self.actions, self.close_errors, self.native_summary = [], [], None
        self.prepared = self.business = self.helper = self.stopped = None
        self.shutdown_drain_seconds = plan.get("gateway_shutdown_drain_seconds", 0)
        require(type(self.shutdown_drain_seconds) is int and self.shutdown_drain_seconds in (0, 8),
                "Gateway shutdown drain must be absent/0 or explicit8")
        self.gateway_shutdown_receipts = {}
        self.gzip_closed_gateway_logs = plan.get("gzip_closed_gateway_logs", False)
        require(type(self.gzip_closed_gateway_logs) is bool, "gzip_closed_gateway_logs must be bool")
        if self.gzip_closed_gateway_logs:
            require(type(plan.get("closed_gateway_log_gzip_limit_bytes")) is int
                    and plan["closed_gateway_log_gzip_limit_bytes"] == CLOSED_LOG_GZIP_CAP,
                    "closed Gateway gzip cap must be explicit24MiB")
            require(self.shutdown_drain_seconds == 8, "closed log gzip requires original Gateway drain acknowledgements")
        self.gateway_log_gzip = None
        self.env = dict(os.environ)
        self.removed_qdrant_environment = sorted(k for k in self.env if k.upper().startswith("QDRANT"))
        for key in self.removed_qdrant_environment:
            self.env.pop(key)
        self.env.update(RUN_MODE="development", L3_ACCEPT_LLAMA_DEVICE="cpu", L3_ACCEPT_LLAMA_THREADS="4",
                        MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS="1", GOMAXPROCS="4",
                        MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE="0")
        env_assets = {"L3_ACCEPT_QDRANT_BIN": "qdrant_binary", "L3_ACCEPT_LLAMA_SERVER_BIN": "embedding_binary",
            "L3_ACCEPT_EMBEDDING_MODEL": "embedding_model", "L3_ACCEPT_RERANKER_MODEL": "reranker_model",
            "L3_ACCEPT_GATEWAY_BIN": "gateway_binary", "L3_ACCEPT_MOCK_BIN": "mock_binary"}
        self.env.update({key: self.assets[value]["path"] for key, value in env_assets.items()})
        self.qdrant_url = f"http://127.0.0.1:{self.ports['qdrant_http']}"
        self.gateway_url = f"http://127.0.0.1:{self.ports['gateway']}"
        self.runtime_paths = [str(self.runtime)]

    def prepare(self):
        require(self.prepared is None and not self.out.exists(), "native preparation path already exists")
        self.out.mkdir()
        template = self.plan["gateway_template"]
        require(sha(template["path"]) == template["sha256"], "Gateway template SHA differs")
        for name in ("gateway_binary", "loadgen_binary", "mock_binary", "qdrant_binary", "embedding_binary", "embedding_model", "reranker_model"):
            require(sha(self.assets[name]["path"]) == self.assets[name]["sha256"], "native asset SHA differs: " + name)
        base = yaml.safe_load(Path(template["path"]).read_text(encoding="utf-8"))
        self.business = merged(base, self.plan["gateway_overrides"])
        rendered = yaml.safe_dump(self.business, allow_unicode=True)
        require("${" not in rendered and "NEXT_" not in rendered, "unmaterialized Gateway placeholder")
        l3 = self.business["cache"]["l3"]
        require(l3["stage1"]["index_refresh_ms"] == 3000, "business index maintenance must remain3s")
        require(self.business["server"]["listen"] == f"127.0.0.1:{self.ports['gateway']}", "Gateway listen differs from owned port")
        if self.business["cache"]["enabled"] and l3["enabled"]:
            require(l3["vector_store"]["address"] == f"http://127.0.0.1:{self.ports['native_proxy']}"
                    and l3["vector_store"]["collection"] == self.plan["collection"], "all Gateway native operations must use capture proxy")
            require(self.plan["model"].startswith("test-") and str(self.business.get("auth", {}).get("key_tenants", {}).get(H.API_KEY, "")).startswith("test-"),
                    "actual test tenant/model required for existing opt-in source diagnostics")
        self.helper = copy.deepcopy(self.business)
        self.helper["cache"]["l3"]["stage1"]["index_refresh_ms"] = 30000
        self.cfg_paths = {name: self.out / (name + ".yaml") for name in ("business", "native-helper")}
        for name, cfg in (("business", self.business), ("native-helper", self.helper)):
            with self.cfg_paths[name].open("x", encoding="utf-8") as output:
                yaml.safe_dump(cfg, output, allow_unicode=True, sort_keys=False)
        temp = self.out / "process-temp"
        temp.mkdir()
        self.env.update({name: str(temp) for name in ("TEMP", "TMP", "TMPDIR")})
        self.env["PATH"] = str(Path(self.assets["embedding_binary"]["path"]).parent) + os.pathsep + self.env.get("PATH", "")
        common = ["--host", "127.0.0.1"]
        exe = self.assets["embedding_binary"]["path"]
        self.commands = {
            "qdrant": [self.assets["qdrant_binary"]["path"], "--config-path", str(self.runtime / "qdrant.yaml")],
            "embedding": [exe, "-m", self.assets["embedding_model"]["path"], *common, "--port", str(self.ports["embedding"]), "--no-webui", "-t", "4", "-ngl", "0", "--embedding", "-c", "2048", "-np", "8"],
            "reranker": [exe, "-m", self.assets["reranker_model"]["path"], *common, "--port", str(self.ports["reranker"]), "--no-webui", "-t", "4", "-ngl", "0", "--reranking", "-c", "1024", "-np", "4"],
            "mock": list(self.plan["mock_argv"]),
            "gateway-helper": gateway_command(self.assets["gateway_binary"]["path"], self.cfg_paths["native-helper"], self.shutdown_drain_seconds),
            "gateway-business": gateway_command(self.assets["gateway_binary"]["path"], self.cfg_paths["business"], self.shutdown_drain_seconds),
        }
        require(self.commands["mock"][0] == self.assets["mock_binary"]["path"]
                and self.commands["mock"][self.commands["mock"].index("-addr") + 1] == f"127.0.0.1:{self.ports['mock']}", "Mock argv address/asset differs")
        ports = H.PortMap(self.ports["qdrant_http"])
        for name in ("qdrant_http", "qdrant_grpc", "embedding", "reranker", "mock", "gateway"):
            setattr(ports, name, self.ports[name])
        self.stack = H.L3Stack(self.runtime, ports)
        self.group = RegisteredGroup(self.diag, self.runtime / "logs", self.env, self.commands)
        self.stack.group = self.group
        owner = self
        class BoundedPreparationHTTP(PreparationHTTP):
            def call(self, method, url, **kwargs):
                kwargs["timeout"] = min(float(kwargs.get("timeout", 5)), owner.remaining())
                return super().call(method, url, **kwargs)
        self.http = BoundedPreparationHTTP(H.requests, self.diag, self.ports)
        self.prepared = dict(schema="perf_day_native_stack_prepared_v1", commands=self.commands,
            template=template, gateway_overrides=self.plan["gateway_overrides"],
            configurations={name: dict(path=str(path), sha256=sha(path)) for name, path in self.cfg_paths.items()},
            fixed=dict(model_threads=4, gpu_layers=0, business_index_refresh_ms=3000, private_helper_index_refresh_ms=30000,
                       gateway_shutdown_drain_seconds=self.shutdown_drain_seconds),
            environment={name: self.env[name] for name in ("TEMP", "TMP", "TMPDIR", "RUN_MODE", "L3_ACCEPT_LLAMA_DEVICE", "L3_ACCEPT_LLAMA_THREADS", "GOMAXPROCS", "MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE")},
            removed_qdrant_environment_keys=self.removed_qdrant_environment, ports=self.ports,
            preparation_business_chat_count=0, native_fixture_count=0, config_check_status="pending_main_validation")
        save_new(self.out / "prepared.json", self.prepared)
        return self.prepared

    @contextlib.contextmanager
    def _h_context(self):
        keys = {key: os.environ.get(key) for key in self.env if key.startswith("L3_ACCEPT_")}
        original = H.requests
        original_wait = H.wait_http
        try:
            os.environ.update({key: self.env[key] for key in keys})
            H.requests = self.http
            H.wait_http = self._wait_http
            yield
        finally:
            H.requests = original
            H.wait_http = original_wait
            for key, value in keys.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def remaining(self):
        self.diag.check()
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            self.diag.fail("native_stack_wall_limit", dict(deadline_monotonic=self.deadline))
            self.diag.check()
            raise RuntimeError("native stack wall limit expired")
        return remaining

    def _wait_http(self, url, *, timeout=180, ok=(200,)):
        deadline = min(self.deadline, time.monotonic() + timeout)
        last = None
        while time.monotonic() < deadline:
            self.diag.check()
            try:
                response = H.requests.get(url, timeout=min(5, self.remaining(), deadline - time.monotonic()))
                last = response.status_code
                if last in ok:
                    return
            except Exception as exc:
                self.diag.check()
                last = type(exc).__name__
            pause_end = min(deadline, time.monotonic() + 1)
            while time.monotonic() < pause_end:
                self.diag.check()
                time.sleep(min(.05, max(0, pause_end - time.monotonic())))
        raise H.EvidenceError("bounded readiness expired: " + url + " last=" + str(last))

    def resource_floor(self, stage):
        self.remaining()
        observed = self.diag.resources()
        available = observed.get("host_available_physical_bytes")
        free = shutil.disk_usage(self.diag.root).free
        if type(available) is not int or available < 6442450944 or free < 2147483648:
            self.diag.fail("host_resource_floor", dict(stage=stage, available=available, free=free))
            self.diag.check()
        return dict(host_available_physical_bytes=available, volume_free_bytes=free)

    def _request(self, method, route, body=None, *, via_capture=False):
        self.diag.check()
        key = method + " " + route
        self.diag.http_counts[key] = self.diag.http_counts.get(key, 0) + 1
        started, status, error = time.monotonic_ns(), None, None
        try:
            with requests.Session() as session:
                session.trust_env = False
                address = self.native_proxy.url if via_capture else self.qdrant_url
                encoding = {"headers": {"Accept-Encoding": "gzip"}} if via_capture else {}
                response = session.request(method, address + route, json=body, timeout=min(30, self.remaining()), **encoding)
                status = response.status_code
                response.raise_for_status()
                return response.json()
        except Exception as exc:
            error = dict(type=type(exc).__name__, detail=str(exc))
            raise
        finally:
            self.diag.event("NATIVE_PREPARATION_HTTP", method=method, route=route, status=status, error=error,
                            start_monotonic_ns=started, end_monotonic_ns=time.monotonic_ns())

    def _action(self, name, estimate_key, callback):
        require(self.prepared is not None, "native stack not prepared")
        estimates = self.plan.get("estimates", {})
        require(type(estimates.get(estimate_key)) is int and estimates[estimate_key] > 0, "explicit native allocation estimate missing: " + estimate_key)
        def checked():
            self.resource_floor(name)
            return callback()
        started = time.monotonic_ns()
        observed_create = name == "create_empty_collection" and self.plan.get("qdrant_wal_open_tmp_rescan", False) is True
        armed = complete = False
        try:
            if observed_create:
                self.diag.begin_wal_open_tmp_create_scope()
                armed = True
            result = self.diag.action(name, estimates[estimate_key], checked, full=observed_create)
            complete = True
            self.actions.append(dict(stage=name, start_monotonic_ns=started, end_monotonic_ns=time.monotonic_ns(), ready=True, state="complete"))
            return result
        except Exception as exc:
            self.actions.append(dict(stage=name, start_monotonic_ns=started, end_monotonic_ns=time.monotonic_ns(), ready=False, state="failed", error=str(exc)))
            self.diag.fail("native_stack_action_failed", dict(stage=name, type=type(exc).__name__, error=str(exc)))
            raise
        finally:
            if armed:
                self.diag.end_wal_open_tmp_create_scope(complete)

    def start_dependencies(self):
        require(self.prepared is not None and not self.group._procs, "dependencies already started/unprepared")
        save_new(self.out / "ports-before.json", exclusive_ports(self.ports.values()))
        require(not (self.runtime / "config").exists(), "unexpected Qdrant cwd configuration layer")
        with self._h_context():
            try:
                self._action("start_qdrant", "service", self.stack._start_qdrant)
            finally:
                processes = [proc for label, proc in self.group._procs if label == "qdrant"]
                if processes:
                    with self.diag.lock:
                        self.diag.disarm_qdrant_startup(processes[0])
            self._action("start_embedding", "service", lambda: self.stack._start_llama("embedding", self.ports["embedding"], H.embedding_model_path(), ["--embedding", "-c", "2048", "-np", "8"]))
            self._action("start_reranker", "service", lambda: self.stack._start_llama("reranker", self.ports["reranker"], H.reranker_model_path(), ["--reranking", "-c", "1024", "-np", "4"]))
            save_new(self.out / "model-selfcheck.json", self._action("real_model_selfcheck", "service", self.stack._selfcheck))
            def start_mock():
                proc = self.group.spawn("mock", self.commands["mock"])
                H.wait_http(f"http://127.0.0.1:{self.ports['mock']}/health", timeout=60)
                return proc
            self._action("start_seeded_mock", "service", start_mock)
        collection_request = self.plan.get("collection_request", {"vectors": {"size": 512, "distance": "Cosine"}, "wal_config": {"wal_capacity_mb": 1}, "optimizers_config": {"default_segment_number": 1}})
        expected = {"vectors": {"size": 512, "distance": "Cosine"}, "wal_config": {"wal_capacity_mb": 1}, "optimizers_config": {"default_segment_number": 1}}
        require(collection_request == expected, "native collection factors differ")
        self._action("create_empty_collection", "create", lambda: self._request("PUT", "/collections/" + self.plan["collection"], collection_request))
        info = self._request("GET", "/collections/" + self.plan["collection"])["result"]
        require(info["points_count"] == 0 and info["segments_count"] == 1 and info["payload_schema"] == {}
                and info["config"]["optimizer_config"]["indexing_threshold"] == 10000, "initial native factors/schema differ")
        save_new(self.out / "initial-collection.json", info)
        capture_dir = self.out / "native-capture"
        capture_dir.mkdir()
        self.native_proxy = NativeCaptureProxy(root=self.diag.root, directory=capture_dir,
            upstream_url=self.qdrant_url, collection=self.plan["collection"], limits=CaptureLimits(**self.plan["capture_limits"]), listen_port=self.ports["native_proxy"])
        self.native_consumer = NativeCaptureConsumer(SourceLimits(**self.plan["source_limits"]), collection=self.plan["collection"],
            code_edge_policy="unique_normal_store_enqueue_value_scope_plus_frozen_worker_path")
        self._action("start_native_capture", "service", self.native_proxy.start)
        return dict(actions=self.actions, selfcheck=self.stack.semantic_selfcheck, health_counts=self.http.counts,
                    native_proxy_url=self.native_proxy.url, actual_collection_info=info)

    def poll_native(self):
        with self.consumer_lock:
            rows = self.native_proxy.poll(256) if self.native_proxy is not None else []
            for row in rows:
                self.native_consumer.observe(row)
            if self.native_proxy is not None and self.native_proxy.first_failure is not None:
                self.diag.fail("native_capture_failed", self.native_proxy.first_failure)
                self.diag.check()
            return len(rows)

    def _start_gateway(self, label, cfg):
        gateway = H.Gateway(cfg, self.runtime, self.stack.ports, self.group)
        gateway.label = label
        with self._h_context():
            gateway.start(extra_env=self.env)
        return dict(label=label, url=gateway.url, ready=True, readiness="HTTP /healthz 200", config_sha256=sha(cfg))

    def prepare_native_indexes(self):
        if not self.business["cache"]["enabled"] or not self.business["cache"]["l3"]["enabled"]:
            return dict(state="not_applicable_cache_off", business_chat_count=0, fixture_count=0)
        require(self.native_proxy is not None, "native capture not started")
        def prepare():
            ready = self._start_gateway("gateway-helper", self.cfg_paths["native-helper"])
            deadline = min(self.deadline, time.monotonic() + 60)
            while time.monotonic() < deadline:
                self.diag.check()
                self.poll_native()
                with self.consumer_lock:
                    fields = set(self.native_consumer.successful_index_fields())
                if fields == KEYWORDS:
                    info = self._request("GET", "/collections/" + self.plan["collection"])["result"]
                    require(set(info["payload_schema"]) == KEYWORDS and info["points_count"] == 0
                            and all(v["data_type"] == "keyword" for v in info["payload_schema"].values()), "native eight schema not proven")
                    ready.update(state="complete", fields=sorted(fields), schema=info["payload_schema"], business_chat_count=0, fixture_count=0)
                    save_new(self.out / "native-index-preparation.json", ready)
                    return ready
                time.sleep(.05)
            raise RuntimeError("native index maintenance did not produce eight complete actual PUT receipts")
        try:
            return self._action("native_index_preparation", "native_preparation", prepare)
        except Exception as exc:
            if self.shutdown_drain_seconds:
                self.diag.fail("native_index_preparation_failed", dict(type=type(exc).__name__, detail=str(exc)))
            raise
        finally:
            for label, proc in self.group._procs:
                if label == "gateway-helper":
                    self._stop_gateway(proc, label)

    def start_business_gateway(self):
        require(all(proc.poll() is not None for label, proc in self.group._procs if label.startswith("gateway")), "owned previous Gateway still active")
        exclusive_ports([self.ports["gateway"]])
        return self._action("start_business_gateway", "service", lambda: self._start_gateway("gateway-business", self.cfg_paths["business"]))

    def verify_source_phase(self, folder, rows):
        """Bounded ACK wait, then exactly one actual-ID read through capture."""
        if not self.business["cache"]["enabled"] or not self.business["cache"]["l3"]["enabled"]:
            return dict(state="not_applicable", extra_http_calls=0)
        self.resource_floor("post_source_readback")
        import gzip
        require(len(rows) == 4 and all(row.get("max_tokens") == 512 for row in rows), "source phase requires four frozen max512 rows")
        raw_path = Path(folder) / "responses.jsonl.gz"
        with gzip.open(raw_path, "rb") as source:
            raw_clients = [parse_loadgen_record(json_value(line), max_output_units=512) for line in source if line.strip()]
        require(len(raw_clients) == 4 and all(row["http_status"] == 200 and row["body"] is not None for row in raw_clients)
                and len({row["body_sha256"] for row in raw_clients}) == 4, "four complete unique origin source responses required")
        body_hashes = {row["body_sha256"] for row in raw_clients}
        deadline = min(self.deadline, time.monotonic() + 15)
        candidates, complete = [], False
        while time.monotonic() < deadline:
            self.remaining()
            self.poll_native()
            with self.consumer_lock:
                candidates = [copy.deepcopy(version) for version in self.native_consumer.versions.values()
                              if version["observed"]["body_sha256"] in body_hashes]
                acked = {key for operation in self.native_consumer.operations.values()
                         if operation["write_succeeded"] is True and operation["visible_via_ack"]
                         for key in operation["version_ids"]}
                complete = len(candidates) == 4 and all(fingerprint(version["point"]) in acked for version in candidates)
            if complete:
                break
            time.sleep(.05)
        require(complete, "source4 completed native wait=true ACKs not observed within15s")
        actual_ids = [version["point"]["id"] for version in candidates]
        require(len(set(actual_ids)) == 4, "source4 actual opaque IDs not distinct")
        points = self._request("POST", "/collections/" + self.plan["collection"] + "/points",
            {"ids": actual_ids, "with_payload": True, "with_vector": True}, via_capture=True)["result"]
        require(isinstance(points, list) and len(points) == 4 and {point["id"] for point in points} == set(actual_ids), "actual source readback incomplete")
        self.poll_native()
        actual_sources, vectors = [], []
        for point in points:
            observed = inspect_native_point(point, wall_ns=time.time_ns(), max_output_units=512)
            matches = [client for client in raw_clients if client["body_sha256"] == observed["body_sha256"]]
            require(len(matches) == 1, "native source differs from actual source-phase full response")
            matches_submit = [version for version in candidates
                              if version["point"]["id"] == point["id"] and version["observed"]["body_sha256"] == observed["body_sha256"]]
            require(len(matches_submit) == 1, "native source submitted vector/version unproven")
            error = max(abs(a-b) for a,b in zip(point["vector"], matches_submit[0]["point"]["vector"]))
            require(error <= 2e-6, "native initial source vector differs beyond frozen2e-6")
            vectors.append(dict(actual_point_id=point["id"], submitted_sha256=matches_submit[0]["observed"]["vector_sha256"],
                                actual_readback_sha256=fingerprint(point["vector"]), max_absolute_error=error))
            actual_sources.append(dict(actual_point=point, client_run_id=matches[0]["run_id"], client_trace_index=matches[0]["trace_index"],
                raw_sse_sha256=matches[0]["raw_entity_sha256"], fullvalue_sha256=observed["fullvalue_sha256"], body_sha256=observed["body_sha256"]))
        result = dict(schema="perf_day_native_initial_four_v1", state="complete", count=4, actual_sources=actual_sources,
            native_keyword_fields_established_before_source=sorted(KEYWORDS), source_readback_kind="actual ID retrieve, not scroll",
            vector_tolerance=2e-6, vector_readback=vectors, extra_http_calls=1, ack_wait_limit_seconds=15,
            inference="normal native source-phase MISS writeback; source audit still requires full-window unique origin bindings")
        with (self.out / "initial-native-sources.json.gz").open("xb") as output, gzip.GzipFile(fileobj=output, mode="wb", mtime=0) as compressed:
            compressed.write(canonical(result))
        return dict(state="complete", count=4, artifact_path=str(self.out / "initial-native-sources.json.gz"), extra_http_calls=1)

    def _read_gateway_shutdown(self, proc, label):
        log = D.owned_target(self.diag.root, self.runtime / "logs" / (label + ".log"))
        D.reject_links(log)
        rows, size, digest = [], 0, hashlib.sha256()
        deadline = time.monotonic() + 10
        with log.open("rb") as stream:
            for raw in stream:
                size += len(raw)
                require(size <= self.plan["source_limits"]["max_artifact_bytes"] and time.monotonic() <= deadline,
                        "Gateway shutdown log scan exceeded frozen bound")
                digest.update(raw)
                if b"semantic_shutdown_drained" in raw or b"semantic_shutdown_failed" in raw:
                    row = json_value(raw)
                    require(isinstance(row, dict), "malformed Gateway shutdown log row")
                    if row.get("msg") in ("semantic_shutdown_drained", "semantic_shutdown_failed"):
                        rows.append(row)
        return dict(label=label, pid=proc.pid, returncode=proc.poll(), original_instance=self.diag.process_instances.get(id(proc)),
                    log_path=str(log), log_sha256=digest.hexdigest(), log_bytes=size, rows=rows)

    def _stop_gateway(self, proc, label):
        key = id(proc)
        if key in self.gateway_shutdown_receipts:
            proof = self.gateway_shutdown_receipts[key]
            require(proof["valid"], "previous Gateway semantic shutdown acknowledgement invalid: " + label)
            return proof
        if proc.poll() is None:
            self.diag.stop(proc, label)
        if not self.shutdown_drain_seconds:
            return None
        proof = dict(label=label, pid=proc.pid, returncode=proc.poll(), valid=False)
        try:
            require(proc.poll() is not None and not getattr(proc, "_l3_cleanup_blocked", None), "Gateway original exit unconfirmed/forced")
            proof.update(self._read_gateway_shutdown(proc, label))
            proof["ack"] = validate_semantic_shutdown_ack(proof["rows"], proc.poll(), self.shutdown_drain_seconds)
            proof["valid"] = True
        except Exception as exc:
            proof["error"] = dict(type=type(exc).__name__, detail=str(exc))
        try:
            save_new(self.out / ("semantic-shutdown-" + label + ".json"), proof)
        except Exception as exc:
            self.diag.fail("gateway_shutdown_receipt_write_failed", dict(label=label, type=type(exc).__name__, detail=str(exc)))
            raise
        self.gateway_shutdown_receipts[key] = proof
        if not proof["valid"]:
            self.diag.fail("gateway_semantic_shutdown_unconfirmed", proof)
            raise RuntimeError("Gateway semantic shutdown acknowledgement invalid: " + label)
        return proof

    def stop(self):
        require(self.stopped is None, "native stack already stopped")
        for gateway_first in (True, False):
            if not gateway_first and self.native_proxy is not None:
                if any(proc.poll() is None for label, proc in self.group._procs if label.startswith("gateway")):
                    self.close_errors.append(dict(stage="native_capture_retained", error="owned Gateway exit unconfirmed; needs main coordination"))
                else:
                    try:
                        self.native_summary = self.native_proxy.close()
                        self.poll_native()
                        with self.consumer_lock:
                            self.native_consumer.close_capture(self.native_summary)
                    except Exception as exc:
                        self.close_errors.append(dict(stage="native_capture_close", error=str(exc)))
            for label, proc in reversed(self.group._procs if self.group is not None else []):
                if label.startswith("gateway") != gateway_first:
                    continue
                try:
                    if label.startswith("gateway"):
                        self._stop_gateway(proc, label)
                    elif proc.poll() is None:
                        self.diag.stop(proc, label)
                except Exception as exc:
                    self.close_errors.append(dict(stage="process_stop", label=label, pid=proc.pid, error=str(exc)))
        try:
            self.diag.assert_cleanup_safe()
        except Exception as exc:
            self.close_errors.append(dict(stage="original_instance_exit_proof", error=str(exc)))
        if self.gzip_closed_gateway_logs:
            try:
                self._gzip_closed_gateway_logs()
            except Exception as exc:
                self.close_errors.append(dict(stage="closed_gateway_log_gzip", error=str(exc)))
        self.stopped = dict(schema="perf_day_native_stack_close_v1", all_original_instances_exited=all(proc.poll() is not None for _, proc in self.group._procs) if self.group is not None else True,
            cleanup_blocked=bool(self.close_errors) or bool(self.diag.cleanup_blocked), errors=self.close_errors,
            semantic_shutdown_proofs=list(self.gateway_shutdown_receipts.values()),
            processes=[dict(label=label, pid=proc.pid, returncode=proc.poll(), identity=self.diag.process_instances.get(id(proc))) for label, proc in (self.group._procs if self.group is not None else [])],
            native_capture=self.native_summary, native_events_path=None if self.native_proxy is None else str(self.native_proxy.paths["events"]),
            gateway_access_logs={label: str(self.group.log_path(label)) for label, _ in (self.group._procs if self.group is not None else []) if label.startswith("gateway")},
            gateway_log_gzip=self.gateway_log_gzip,
            configurations=self.prepared["configurations"] if self.prepared else None, health_counts=self.http.counts if self.prepared else {},
            runtime_retained=True, runtime_paths=self.runtime_paths, no_automatic_cleanup=True)
        if self.gateway_log_gzip and self.gateway_log_gzip["state"] == "complete":
            self.stopped["gateway_access_logs"].update({row["label"]: row["gzip_path"] for row in self.gateway_log_gzip["files"]})
        if self.out.exists():
            save_new(self.out / "stack-close.json", self.stopped)
        return self.stopped

    def _gzip_closed_gateway_logs(self):
        started, cpu = time.monotonic_ns(), time.process_time_ns()
        report = dict(schema="perf_day_closed_gateway_logs_gzip_v1", enabled=True, state="failed",
                      encoded_cap_bytes=CLOSED_LOG_GZIP_CAP, encoded_bytes=0, read_chunk_bytes=65536,
                      files=[], all_original_instances_exited=False, parent_write_handles_closed=False,
                      parent_actor=None, closed=False, cpu_scope="whole runner during post-stop compression action")
        self.gateway_log_gzip = report
        budget = dict(written=0)
        def actor(label, proc):
            registered = self.diag.process_instances.get(id(proc))
            created, error = D.popen_creation_time(proc)
            require(registered is not None and registered["label"] == label and registered["pid"] == proc.pid
                    and type(created) is int and created > 0 and error is None
                    and registered.get("creation_filetime") == created and registered.get("identity_error") is None
                    and type(proc.poll()) is int and proc.poll() == 0
                    and not getattr(proc, "_l3_cleanup_blocked", None), "Gateway original exit0/creation unconfirmed")
            proof = self.gateway_shutdown_receipts.get(id(proc))
            require(proof is not None and proof.get("valid") is True, "Gateway original shutdown ack unconfirmed")
            return dict(registered)
        def compress():
            require(not self.close_errors, "all service/capture close proofs required before log compression")
            self.diag.assert_cleanup_safe()
            report["all_original_instances_exited"] = True
            parent = D.resource_observation([("runner", os.getpid(), True)])["processes"][0]
            require(type(parent.get("creation_filetime")) is int and parent["creation_filetime"] > 0, "compression parent creation identity unconfirmed")
            report["parent_actor"] = dict(pid=os.getpid(), creation_filetime=parent["creation_filetime"])
            marker = D.owned_target(self.diag.root, self.runtime / D.MARKER)
            require(json.loads(marker.read_bytes()) == self.diag.owner, "closed log runtime owner differs")
            targets = [(label, proc) for label, proc in self.group._procs if label.startswith("gateway")]
            require(1 <= len(targets) <= 2 and len({label for label, _ in targets}) == len(targets)
                    and all(label in ("gateway-helper", "gateway-business") for label, _ in targets), "registered Gateway log set differs")
            with contextlib.ExitStack() as handles:
                verified = []
                for label, proc in targets:
                    self.diag.check()
                    source = D.owned_target(self.diag.root, self.runtime / "logs" / (label + ".log"))
                    require(source == self.group.log_path(label), "registered Gateway log path differs")
                    original = actor(label, proc)
                    stamp = ordinary_log_stamp(source)
                    destination = D.owned_target(self.diag.root, source.with_suffix(".log.gz"))
                    require(not destination.exists(), "closed log gzip destination already exists")
                    stream = handles.enter_context(closed_log_read_handle(source))
                    require(os.fstat(stream.fileno()).st_ino == stamp[1], "closed log original file handle differs")
                    row = dict(label=label, original_instance=original, original_exit_code=0,
                               raw_path=str(source), gzip_path=str(destination), raw_bytes=0, gzip_bytes=0,
                               raw_sha256=None, gzip_sha256=None, decoded_bytes=0, decoded_sha256=None,
                               decode_crc_eof=False, source_stable=False, raw_removed=False,
                               parent_write_handles_closed=True, writer_handle_proof="Win32 GENERIC_READ; FILE_SHARE_READ|FILE_SHARE_DELETE; no FILE_SHARE_WRITE")
                    report["files"].append(row)
                    digest = hashlib.sha256()
                    with destination.open("xb") as raw_output:
                        writer = _CappedLogWriter(raw_output, budget, self.diag)
                        with gzip.GzipFile(fileobj=writer, filename="", mode="wb", mtime=0) as output:
                            while True:
                                self.diag.check()
                                chunk = stream.read(65536)
                                if not chunk:
                                    break
                                digest.update(chunk); row["raw_bytes"] += len(chunk)
                                output.write(chunk)
                    row.update(raw_sha256=digest.hexdigest(), gzip_sha256=writer.digest.hexdigest(),
                               gzip_bytes=destination.stat().st_size)
                    decoded_digest = hashlib.sha256()
                    with destination.open("rb") as encoded:
                        reader = _HashedLogReader(encoded, self.diag)
                        with gzip.GzipFile(fileobj=reader, mode="rb") as decoded:
                            while True:
                                chunk = decoded.read(65536)
                                if not chunk:
                                    break
                                decoded_digest.update(chunk); row["decoded_bytes"] += len(chunk)
                        require(reader.count == row["gzip_bytes"] and reader.digest.hexdigest() == row["gzip_sha256"], "closed log encoded hash/size differs")
                    row["decoded_sha256"] = decoded_digest.hexdigest()
                    require(row["decoded_bytes"] == row["raw_bytes"] == stamp[2]
                            and row["decoded_sha256"] == row["raw_sha256"], "closed log decode bytes/hash differs")
                    row["decode_crc_eof"] = True
                    require(ordinary_log_stamp(source) == stamp and actor(label, proc) == original, "closed log source/actor changed")
                    row["source_stable"] = True
                    verified.append((source, row, label, proc, original, stamp))
                report["parent_write_handles_closed"] = True
                # Capture the physical plain+gzip overlap, then serialize only
                # deletion against the same scanner lock (no unlink race).
                with self.diag.lock:
                    self.diag.sample("closed_gateway_log_gzip_overlap", full=True)
                    self.diag.check()
                    require(json.loads(marker.read_bytes()) == self.diag.owner, "closed log owner changed before delete")
                    for source, row, label, proc, original, stamp in verified:
                        D.owned_target(self.diag.root, source)
                        require(ordinary_log_stamp(source) == stamp and actor(label, proc) == original, "closed log delete identity differs")
                    save_new(self.out / "gateway-log-gzip-before-delete.json", report)
                    try:
                        for source, row, *_ in verified:
                            self.diag.check()
                            source.unlink()
                            row["raw_removed"] = True
                    finally:
                        # Windows deletion can remain pending until this read
                        # handle closes. Keep the scanner lock until then.
                        handles.close()
                    require(all(not source.exists() for source, *_ in verified), "closed Gateway duplicate plaintext remains")
                report["state"] = "complete"
            report["closed"] = True
        try:
            self.diag.action("gzip_closed_gateway_logs", CLOSED_LOG_GZIP_CAP, compress, full=False)
        except Exception as exc:
            report["state"] = "failed"
            report["error"] = dict(type=type(exc).__name__, detail=str(exc))
            self.diag.fail("closed_gateway_log_gzip_failed", report["error"])
            raise
        finally:
            try:
                report["encoded_bytes"] = sum(Path(row["gzip_path"]).stat().st_size for row in report["files"] if Path(row["gzip_path"]).is_file())
            except Exception as exc:
                report["state"] = "failed"
                report["encoded_bytes"] = None
                self.diag.fail("closed_gateway_log_gzip_sizes_unconfirmed", dict(type=type(exc).__name__, detail=str(exc)))
            report.update(cpu_ns=time.process_time_ns() - cpu, wall_ns=time.monotonic_ns() - started)
            try:
                save_new(self.out / "gateway-log-gzip.json", report)
            except Exception as exc:
                report["state"] = "failed"
                self.diag.fail("closed_gateway_log_gzip_receipt_failed", dict(type=type(exc).__name__, detail=str(exc)))
                raise
