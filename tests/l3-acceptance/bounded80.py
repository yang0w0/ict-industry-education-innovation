"""Explicit bounded80 adapter. The ordinary performance entry stays closed."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.parse

import bounded80_sources as Sources
from bounded80_transport import (AdmissionGate, EventJournal, ProbeError, StreamObserver,
                                 canonical, identity_key, save_new, sha256)
from client_control import ControlledClient
import l3harness as H
import semantic_perf as P
import storage_diagnostic as D


# Resolved only by an explicit caller/CLI, never while importing PreparationHTTP.
ROOT = None
FIXED = dict(business_chat_cap=80, native_fixture_cap=0, max_inflight=1,
             interval_ms=1000, max_tokens=64, temperature=0, stream=True, drain_seconds=10)
INPUT_SHA = "ac515b57a25813c32af9fcfe17a92bd07c0655973e42b84d6575baf90c73c92c"
TEMPLATES = {"A": "efab32085a1fca8ab808a78be6435b582fc7b2bdb514985bc1ab69048a6edac0",
             "C": "584ffc8208b2f13e92059cbda6caba140c14d6ccd273d1da64428caa57836bfc"}
PORT_NAMES = ("qdrant_http", "qdrant_grpc", "embedding", "reranker", "mock_A", "mock_C",
              "gateway_A", "gateway_C", "observer_A", "observer_C", "native_proxy")


def configure_root(root=None):
    global ROOT
    value = root if root is not None else os.environ.get("BOUNDED80_ROOT")
    if not value:
        raise ProbeError("--root or BOUNDED80_ROOT is required")
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise ProbeError("bounded80 root must be an existing absolute directory")
    ROOT = path.resolve()
    return ROOT


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def file_sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1048576), b""):
            digest.update(chunk)
    return digest.hexdigest()


class PhaseCoordinator:
    """Commit native producers only after real M14 live success is visible."""
    def __init__(self, rows, *, diag, gate, read_native):
        self.diag, self.gate, self.read_native = diag, gate, read_native
        self.ledger = Sources.SourceLedger(rows)
        self.pending, self.committed = {}, set()
        self.live_path = None
        self.phase_rows = []
        self.ready = threading.Event()
        self.lock = threading.RLock()
        self.client_runs = {}

    def begin_phase(self, rows, live_path):
        with self.lock:
            if self.pending:
                raise ProbeError("previous client completions remain uncommitted")
            self.phase_rows, self.live_path = rows, Path(live_path)
            self.ready.clear()

    def observe(self):
        start = time.monotonic_ns()
        result = self.read_native()
        end, wall = time.monotonic_ns(), time.time_ns()
        points, offset = result["points"], result["next_page_offset"]
        try:
            event = self.ledger.observe_points(points, read_start_ns=start, read_end_ns=end,
                                              wall_ns=wall, next_page_offset=offset)
        except Exception:
            # Full successful versions are deduplicated in the ledger. An
            # invalid snapshot must also remain reconstructible after stop.
            save_new(self.diag.out / f"invalid-native-observation-{getattr(self.diag, 'native_read_attempts', 0)}.json",
                     dict(points=points, next_page_offset=offset, http=result["http"],
                          read_start_ns=start, read_end_ns=end, wall_ns=wall))
            raise
        self.diag.event("NATIVE_SOURCE_OBSERVED", **event, native_http=result["http"])
        return event

    def sync(self, *, timeout=2.0):
        deadline = time.monotonic() + timeout
        while True:
            with self.lock:
                pending = list(self.pending.items())
                path = self.live_path
            if not pending:
                return
            if path.exists():
                raw = path.read_bytes()
                if len(raw) > 2097152:
                    raise ProbeError("phase live output exceeds bounded read")
                lines = raw.split(b"\n")[:-1]
                rows = [json.loads(line) for line in lines if line]
                by_id = {}
                for row in rows:
                    index = row.get("trace_index")
                    if type(index) is not int or index in by_id:
                        raise ProbeError("duplicate/invalid live identity")
                    by_id[index] = row
                for key, item in pending:
                    row, parsed, headers, observation = item
                    terminal = by_id.get(row["i"])
                    if terminal is None:
                        continue
                    if not (terminal.get("terminal_class") == "success" and terminal.get("complete") is True
                            and terminal.get("output_valid") is True and terminal.get("failed") is False):
                        raise ProbeError("client terminal failed after proxy output validation")
                    completed = time.monotonic_ns()
                    record = self.ledger.complete_request(row, parsed, headers=headers,
                        completed_ns=completed, wall_ns=time.time_ns(), client_terminal=terminal,
                        proxy_upstream_complete_ns=observation["upstream_complete_monotonic_ns"])
                    self.diag.event("CLIENT_SUCCESS_OBSERVED", identity=row["identity"],
                                    client_run_id=terminal["run_id"], client_trace_index=terminal["trace_index"],
                                    observed_monotonic_ns=completed,
                                    proxy_upstream_complete_ns=record["proxy_upstream_complete_ns"])
                    with self.lock:
                        self.committed.add(key)
                        del self.pending[key]
            with self.lock:
                if not self.pending:
                    return
            self.diag.check()
            if time.monotonic() >= deadline:
                raise ProbeError("successful client completion not observed within prefix deadline")
            self.diag.abort.event.wait(.01)

    def before(self, row, observation):
        if not self.ready.wait(timeout=2):
            raise ProbeError("client instance was not registered before Gateway forwarding")
        start = time.monotonic_ns()
        self.sync()
        observation["client_prefix_sync_start_ns"] = start
        observation["client_prefix_sync_end_ns"] = time.monotonic_ns()
        if row["identity"]["arm"] == "C":
            observation["native_observation"] = self.observe()

    def on_forward(self, row, observation):
        observation["source_freeze"] = self.ledger.freeze_request(row,
            forward_ns=observation["upstream_started_monotonic_ns"], wall_ns=time.time_ns())

    def validate(self, row, parsed, headers, observation):
        decision = self.ledger.validate_reuse(row, parsed, headers=headers)
        with self.lock:
            key = identity_key(row["identity"])
            if key in self.pending or key in self.committed:
                raise ProbeError("duplicate validated output")
            self.pending[key] = (row, parsed, headers, observation)
        return decision


def client_command(binary, url, trace, folder, *, label, model, key):
    return [str(binary), "-model", model, "-key", key, "-tenant", "loadtest",
            "-system-prompt-repeats", "40", "-trace", str(trace), "-concurrency", "1",
            "-stream=true", "-max-tokens", "64", "-request-timeout", "15s",
            "-connection-warm", "0", "-dial-concurrency", "1", "-trace-timeout", "90s",
            "-drain", "10s", "-out-dir", str(folder), "-csv", str(folder / "requests.csv"),
            "-label", label, "-control-stdin", "-live-jsonl", "samples.jsonl",
            "-diagnostic-events", "diagnostics.jsonl", "-url", url]


def controlled_phase(*, diag, gate, coordinator, observer, rows, folder, trace,
                     binary, model, key, env):
    arm, phase = rows[0]["identity"]["arm"], rows[0]["identity"]["phase"]
    coordinator.begin_phase(rows, folder / "samples.jsonl")
    anchor = time.monotonic_ns()
    observer.set_phase(phase, anchor_monotonic_ns=anchor)
    command = client_command(binary, f"http://127.0.0.1:{observer.port}", trace, folder,
                             label=f"bm80-{arm}-{phase}", model=model, key=key)
    public_command = list(command)
    public_command[public_command.index("-key") + 1] = "<redacted>"
    planned_path = folder / "planned-command.json"
    if planned_path.exists() and read_json(planned_path)["command"] != public_command:
        raise ProbeError("actual controlled-client argv differs from prepared command")
    save_new(folder / "command.json", dict(command=public_command,
        phase_launch_anchor_monotonic_ns=anchor, anchor_semantics="parent before ControlledClient spawn; not client trace zero",
        requested_interval_ms=1000, minimum_gateway_forward_interval_ms=1000,
        fixture_calls=0, planned_business=len(rows)))
    diag.event("PHASE_CLIENT_LAUNCH", arm=arm, phase=phase, planned=len(rows),
               parent_launch_anchor_monotonic_ns=anchor)
    client = ControlledClient(command, folder, trace, env=env, drain_seconds=10)
    try:
        registered = diag.register_process(f"loadgen-{arm}-{phase}", client.proc)
        if registered["creation_filetime"] is None:
            raise ProbeError("client original process creation identity missing")
        coordinator.ready.set()
        result = client.wait(diag.abort, timeout=110)
    except BaseException:
        diag.abort.request("client_lifecycle_exception", dict(arm=arm, phase=phase))
        if client.proc.poll() is None:
            client.wait(diag.abort, timeout=20)
        raise
    diag.event("PHASE_CLIENT_EXIT", arm=arm, phase=phase, result=result)
    if result.get("forced"):
        diag.refuse_process_cleanup(client.proc, "client_forced_descendants_unconfirmed", result)
    if result.get("outcome") != "completed" or not result.get("control_accepted"):
        gate.seal("controlled_phase_failed", result)
        raise ProbeError("controlled phase did not complete")
    try:
        coordinator.sync()
        with (folder / "requests.csv").open(encoding="utf-8-sig", newline="") as handle:
            actual = list(csv.DictReader(handle))
        if len(actual) != len(rows):
            raise ProbeError("phase CSV count mismatch")
    except Exception as exc:
        gate.seal("phase_closed_output_invalid", dict(type=type(exc).__name__, error=str(exc)))
        raise
    return result, actual


def checked_reference(item):
    path = Path(item["path"])
    if not path.is_absolute() or file_sha(path) != item["sha256"]:
        raise ProbeError("frozen reference does not match: " + str(path))
    return path


def planned_commands(plan, assets):
    ports, out = plan["ports"], Path(plan["out"])
    commands = {"qdrant": [assets["qdrant_binary"]["path"], "--config-path", str(out / "runtime" / "qdrant.yaml")]}
    for label, extra in (("embedding", ["--embedding", "-c", "2048", "-np", "8"]),
                         ("reranker", ["--reranking", "-c", "1024", "-np", "4"])):
        commands[label] = [assets[label + "_binary"]["path"], "-m", assets[label + "_model"]["path"],
            "--host", "127.0.0.1", "--port", str(ports[label]), "--no-webui", "-t", "4", "-ngl", "0", *extra]
    for arm in ("A", "C"):
        commands["mock-" + arm] = [assets["mock_binary"]["path"], "-addr", f"127.0.0.1:{ports['mock_' + arm]}",
                                  "-node-id", "mock-a", *H.MOCK_COMMON_ARGS]
        commands["gateway-" + arm] = [assets["gateway_binary"]["path"], "-config", str(out / "configs" / f"{arm}.json")]
    commands["gateway-native-zero-business"] = [assets["gateway_binary"]["path"], "-config",
                                                 str(out / "configs" / "C-zero-business-helper.json")]
    return commands


def validate_plan(path, *, authorized=False):
    if ROOT is None:
        configure_root()
    if not Path(path).is_absolute() or not Path(path).is_file():
        raise ProbeError("plan must be an existing absolute file")
    path = D.owned_target(ROOT, Path(path))
    plan = read_json(path)
    if plan.get("schema") != "bounded80_plan_v1" or plan.get("run_id") != "bm80":
        raise ProbeError("wrong explicit bounded80 schema/run")
    for key, value in FIXED.items():
        if type(plan.get(key)) is not type(value) or plan[key] != value:
            raise ProbeError("frozen parameter changed: " + key)
    if (plan.get("sample_interval_seconds") != .25 or plan.get("hard_limit_bytes") != D.HARD_LIMIT
            or plan.get("early_stop_bytes") != D.EARLY_STOP or plan.get("finish_reserve_bytes") != 67108864
            or plan.get("ordinary_performance_enabled") is not False
            or plan.get("temperature_policy") != "require_explicit_zero"):
        raise ProbeError("budget, ordinary gate, sampling or request transformation changed")
    if plan.get("native_preparation") != dict(enabled=True, refresh_ms=30000, chat_cap=0,
                                               fixture_cap=0, outer_timeout_seconds=60):
        raise ProbeError("zero-business native preparation policy differs")
    if plan.get("model_threads") != 4 or plan.get("gpu_layers") != 0:
        raise ProbeError("model CPU policy changed")
    if plan.get("collection_request") != dict(vectors=dict(size=512, distance="Cosine"),
        wal_config=dict(wal_capacity_mb=1), optimizers_config=dict(default_segment_number=1)):
        raise ProbeError("Qdrant collection factors changed")
    ports = plan.get("ports", {})
    if (set(ports) != set(PORT_NAMES) or any(type(x) is not int or not 1024 <= x <= 65535 for x in ports.values())
            or len(set(ports.values())) != len(ports)):
        raise ProbeError("unregistered/duplicate endpoint")
    collections = plan.get("collections", {})
    if set(collections) != {"A", "C"} or len(set(collections.values())) != 2:
        raise ProbeError("separate fresh A/C collections required")
    if any(not re.fullmatch(r"bm80_[a-z0-9_]{1,24}", value) for value in collections.values()):
        raise ProbeError("plain fresh bm80 collections required")
    out = D.owned_target(ROOT, Path(plan["out"]))
    if out.parent != ROOT / "b" or not re.fullmatch(r"probe(?:-prep[2-9])?", out.name):
        raise ProbeError("only the owned single probe output is allowed")
    if (ROOT / "b" / "business-started.json").exists():
        raise ProbeError("business already began; replacement or continuation group forbidden")
    inputs = checked_reference(plan["inputs"])
    if plan["inputs"]["sha256"] != INPUT_SHA:
        raise ProbeError("different frozen input dataset")
    frozen = Sources.load_frozen_inputs(inputs, INPUT_SHA, run_id=plan["run_id"])
    for arm in ("A", "C"):
        checked_reference(plan["templates"][arm])
        if plan["templates"][arm]["sha256"] != TEMPLATES[arm]:
            raise ProbeError("template identity changed")
    assets = read_json(checked_reference(plan["assets_manifest"]))
    required = {"gateway_binary", "loadgen_binary", "mock_binary", "qdrant_binary", "embedding_binary",
                "reranker_binary", "embedding_model", "reranker_model"}
    if not required <= set(assets):
        raise ProbeError("missing asset")
    for key in required:
        checked_reference(assets[key])
    runtime = read_json(checked_reference(plan["runtime_manifest"]))
    if runtime.get("passed") is not True or runtime.get("count") != 54 or len(runtime.get("files", [])) != 54:
        raise ProbeError("frozen runtime dependency manifest incomplete")
    for item in runtime["files"]:
        checked_reference(item)
    reference = read_json(checked_reference(plan["source_reference"]))
    if reference.get("active_seed_use_allowed") is not False or reference.get("count") != 4:
        raise ProbeError("historical distribution must never become active sources")
    if plan.get("service_commands") != planned_commands(plan, assets):
        raise ProbeError("full service argv differs from frozen public harness arguments")
    for key in ("gateway_binary", "loadgen_binary"):
        D.owned_target(ROOT, Path(assets[key]["path"]))
    if assets["embedding_binary"]["sha256"] != assets["reranker_binary"]["sha256"]:
        raise ProbeError("different llama server runtimes")
    if not isinstance(plan.get("source_hashes"), dict) or len(plan["source_hashes"]) < 8:
        raise ProbeError("source dependency identities missing")
    required_sources = {"bounded80.py", "bounded80_transport.py", "bounded80_sources.py", "client_control.py",
                        "storage_diagnostic.py", "semantic_perf.py", "full_payload.py", "l3harness.py"}
    if not required_sources <= {Path(source).name for source in plan["source_hashes"]}:
        raise ProbeError("runtime source dependency omitted")
    for source, expected in plan["source_hashes"].items():
        checked_reference(dict(path=source, sha256=expected))
    estimates = plan.get("estimates", {})
    if (set(estimates) != {"service", "create", "native_preparation", "phase"}
            or any(type(value) is not int or not 0 < value <= 268435456 for value in estimates.values())):
        raise ProbeError("allocation estimates missing or outside bounded action policy")
    if authorized:
        protocol = read_json(ROOT / "protocol.json")
        window = protocol.get("service_window", {})
        if (window.get("status") != "authorized" or window.get("owner") != "B"
                or window.get("plan_sha256") != file_sha(path)
                or protocol.get("real_business_started") is not False):
            raise ProbeError("main's immutable single execution window does not match")
    return plan, assets, frozen, out


def substitutions(plan):
    ports = plan["ports"]
    return {arm: {"NEXT_QDRANT_HTTP_HOSTPORT": f"127.0.0.1:{ports['qdrant_http']}",
                  "NEXT_EMBEDDING_HOSTPORT": f"127.0.0.1:{ports['embedding']}",
                  "NEXT_RERANKER_HOSTPORT": f"127.0.0.1:{ports['reranker']}",
                  "NEXT_MOCK_HOSTPORT": f"127.0.0.1:{ports['mock_' + arm]}",
                  "NEXT_GATEWAY_HOSTPORT": f"127.0.0.1:{ports['gateway_' + arm]}",
                  "NEXT_COLLECTION": plan["collections"][arm]} for arm in ("A", "C")}


def materialized_configs(plan):
    replacements = substitutions(plan)
    templates, actuals = {}, {}
    for arm in ("A", "C"):
        templates[arm] = read_json(plan["templates"][arm]["path"])
        raw = canonical(templates[arm]).decode("utf-8")
        for key, value in replacements[arm].items():
            raw = raw.replace("${" + key + "}", value)
        actuals[arm] = json.loads(raw)
        if H.API_KEY not in actuals[arm]["auth"]["api_keys"] or plan["model"] != H.MODEL_NAME:
            raise ProbeError("fixed model or existing test authentication is unavailable")
    audit = Sources.validate_config_pair(templates["A"], templates["C"], actuals["A"], actuals["C"], replacements)
    return actuals, replacements, audit


def prepare(path):
    plan, assets, frozen, out = validate_plan(path)
    if out.exists():
        raise ProbeError("prepared output already exists; never overwrite")
    out.mkdir()
    D.owned_target(ROOT, ROOT / "b" / "runtime-temp").mkdir(exist_ok=True)
    configs, replacements, audit = materialized_configs(plan)
    config_dir = out / "configs"
    config_dir.mkdir()
    manifest = dict(schema="bounded80_input_manifest_v1", rows=frozen["rows"],
                    input_sha256=frozen["input_sha256"], plan_path=str(Path(path).absolute()),
                    plan_sha256=file_sha(path), fixed_parameters=FIXED,
                    label_policy="original ans labels retained; mandatory dynamic source/body audit")
    save_new(out / "input-manifest.json", manifest)
    save_new(out / "service-commands.json", plan["service_commands"])
    hashes = {}
    for arm in ("A", "C"):
        save_new(config_dir / f"{arm}.json", configs[arm])
        for phase in ("source", "warmup", "formal"):
            rows = frozen["arms"][arm][phase]
            if not rows:
                continue
            folder = out / arm / phase
            folder.mkdir(parents=True)
            derived = Sources.derive_client_trace(rows)
            trace = folder / "trace.jsonl"
            with trace.open("xb") as handle:
                for row in derived["rows"]:
                    handle.write(canonical(row) + b"\n")
            save_new(folder / "audit-mapping.json", derived["audit_mapping"])
            command = client_command(assets["loadgen_binary"]["path"],
                f"http://127.0.0.1:{plan['ports']['observer_' + arm]}", trace, folder,
                label=f"bm80-{arm}-{phase}", model=plan["model"], key="<redacted>")
            save_new(folder / "planned-command.json", dict(command=command, actual_key_source="frozen H.API_KEY; never persisted"))
            hashes[str(trace.relative_to(out))] = file_sha(trace)
            hashes[str((folder / "audit-mapping.json").relative_to(out))] = file_sha(folder / "audit-mapping.json")
            hashes[str((folder / "planned-command.json").relative_to(out))] = file_sha(folder / "planned-command.json")
    helper = json.loads(canonical(configs["C"]))
    helper["cache"]["l3"]["stage1"]["index_refresh_ms"] = 30000
    helper["cache"]["l3"]["vector_store"]["address"] = f"http://127.0.0.1:{plan['ports']['native_proxy']}"
    save_new(config_dir / "C-zero-business-helper.json", helper)
    save_new(out / "config-audit.json", dict(audit=audit, replacements=replacements,
        business_stage1_ms=3000, zero_business_helper_stage1_ms=30000,
        helper_allowed_differences=["/cache/l3/stage1/index_refresh_ms", "/cache/l3/vector_store/address"]))
    # No Gateway is served. -check-config is a separate finite validation process.
    hashes[str((config_dir / "C-zero-business-helper.json").relative_to(out))] = file_sha(config_dir / "C-zero-business-helper.json")
    for arm in ("A", "C"):
        cfg = config_dir / f"{arm}.json"
        command = [assets["gateway_binary"]["path"], "-config", str(cfg), "-check-config"]
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=15, env=child_environment(plan, assets))
        (config_dir / f"{arm}-check.log").write_bytes(result.stdout)
        save_new(config_dir / f"{arm}-check.json", dict(command=command, exit_code=result.returncode,
            config_sha256=file_sha(cfg), no_business=True,
            temporary_environment={key: child_environment(plan, assets)[key] for key in ("TMPDIR", "TEMP", "TMP")},
            test_fixture_environment="0"))
        if result.returncode:
            raise ProbeError("Gateway -check-config failed")
        hashes[str(cfg.relative_to(out))] = file_sha(cfg)
    save_new(out / "prepared.json", dict(schema="bounded80_prepared_v1", plan_sha256=file_sha(path),
                                         hashes=hashes, complete=True, business_requests=0, fixtures=0))
    return dict(out=str(out), prepared=True, planned=80, business_requests=0, fixtures=0)


def child_environment(plan, assets):
    env = dict(os.environ)
    for key in list(env):
        if key.upper().startswith("QDRANT"):
            del env[key]
    env.update(RUN_MODE="development", L3_ACCEPT_LLAMA_DEVICE="cpu", L3_ACCEPT_LLAMA_THREADS="4",
               MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE="0", MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS="1",
               GOMAXPROCS="4", TMPDIR=str(ROOT / "b" / "runtime-temp"), TEMP=str(ROOT / "b" / "runtime-temp"),
               TMP=str(ROOT / "b" / "runtime-temp"))
    for variable, asset in {"L3_ACCEPT_GATEWAY_BIN": "gateway_binary", "L3_ACCEPT_MOCK_BIN": "mock_binary",
        "L3_ACCEPT_QDRANT_BIN": "qdrant_binary", "L3_ACCEPT_LLAMA_SERVER_BIN": "embedding_binary",
        "L3_ACCEPT_EMBEDDING_MODEL": "embedding_model", "L3_ACCEPT_RERANKER_MODEL": "reranker_model"}.items():
        env[variable] = assets[asset]["path"]
    return env


def exclusive_ports(ports):
    probes = []
    try:
        for port in ports.values():
            probe = socket.socket()
            probes.append(probe)
            if os.name == "nt":
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            probe.bind(("127.0.0.1", port))
        return dict(ports=ports, exclusive_free=True, observed_unix_ns=time.time_ns())
    finally:
        for probe in probes:
            probe.close()


class RegisteredGroup(H.ProcessGroup):
    """Use H's spawning only; D owns original-handle exit and cleanup proof."""
    def __init__(self, diag, log_dir, env, commands):
        super().__init__(log_dir)
        self.diag, self.env = diag, env
        self.commands = commands

    def spawn(self, label, argv, env=None, cwd=None):
        if argv != self.commands.get(label):
            raise ProbeError("actual owned service argv differs from frozen plan: " + label)
        target = self.diag.prepare_qdrant_startup() if label == "qdrant" else None
        with self.diag.lock:
            proc = super().spawn(label, argv, env=self.env if env is None else env,
                                 cwd=cwd or self.diag.out / "runtime")
            self.diag.register_process(label, proc)
            if target is not None:
                self.diag.arm_qdrant_startup(label, proc, target)
        self.diag.event("OWNED_SERVICE_SPAWNED", label=label, pid=proc.pid, argv=argv,
                        cwd=str(cwd or self.diag.out / "runtime"))
        return proc

    def stop(self):
        errors = []
        for label, proc in reversed(self._procs):
            if proc.poll() is None:
                try:
                    self.diag.stop(proc, label)
                except Exception as exc:
                    errors.append(dict(label=label, error=str(exc)))
        if errors:
            raise ProbeError("owned service stop could not be confirmed")


class PreparationHTTP:
    """Observe H's existing health/selfcheck calls, without changing retries."""
    def __init__(self, original, diag, ports):
        self.original, self.diag, self.ports = original, diag, set(ports.values())
        self.counts = {}

    def __getattr__(self, name):
        return getattr(self.original, name)

    def call(self, method, url, **kwargs):
        target = urllib.parse.urlsplit(url)
        if target.scheme != "http" or target.hostname != "127.0.0.1" or target.port not in self.ports:
            raise ProbeError("unregistered preparation HTTP endpoint")
        if method == "GET" and target.path in ("/health", "/healthz", "/readyz"):
            category = "health_poll"
        elif method == "POST" and target.path in ("/v1/embeddings", "/rerank"):
            category = "model_selfcheck"
        else:
            raise ProbeError("H preparation attempted undeclared HTTP route")
        self.diag.check()
        row = dict(method=method, url=url, category=category, start_monotonic_ns=time.monotonic_ns(),
                   status_code=None, error=None, timeout_seconds=kwargs.get("timeout"))
        self.counts[category] = self.counts.get(category, 0) + 1
        try:
            response = getattr(self.original, method.lower())(url, **kwargs)
            row["status_code"] = response.status_code
            return response
        except Exception as exc:
            row["error"] = dict(type=type(exc).__name__, error=str(exc))
            raise
        finally:
            row["end_monotonic_ns"] = time.monotonic_ns()
            self.diag.event("PREPARATION_HTTP", **row)

    def get(self, url, **kwargs):
        return self.call("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self.call("POST", url, **kwargs)


def start_qdrant_owned(diag, stack):
    ready = False
    try:
        stack._start_qdrant()
        ready = True
    finally:
        processes = [proc for label, proc in stack.group._procs if label == "qdrant"]
        if processes:
            if len(processes) != 1:
                raise ProbeError("ambiguous registered Qdrant instance")
            with diag.lock:
                if ready:
                    diag.event("QDRANT_READY", readiness="HTTP /readyz 200")
                diag.disarm_qdrant_startup(processes[0])


def resource_floor(diag, stage):
    resources = diag.resources()
    available = resources.get("host_available_physical_bytes")
    free = shutil.disk_usage(ROOT).free
    diag.event("HOST_RESOURCE_FLOOR", stage=stage, available_physical_bytes=available,
               volume_free_bytes=free, minimum_physical_bytes=6 * 1073741824,
               minimum_volume_free_bytes=2 * 1073741824)
    if available is None or available < 6 * 1073741824 or free < 2 * 1073741824:
        diag.fail("host_resource_floor", dict(stage=stage, available_physical_bytes=available,
                                              volume_free_bytes=free))
        diag.check()


def native_read(diag, session, collection):
    diag.check()
    request = dict(limit=43, with_payload=True, with_vector=True)
    route = f"/collections/{collection}/points/scroll"
    start = time.monotonic_ns()
    metadata = dict(method="POST", collection=collection, route=route, request=request,
                    status_code=None, next_page_offset=None, points_count=None,
                    read_start_ns=start, read_end_ns=None, response_entity_sha256=None)
    diag.native_read_attempts = getattr(diag, "native_read_attempts", 0) + 1
    try:
        with session.post(diag.url + route, json=request, timeout=2, stream=True,
                          allow_redirects=False) as response:
            metadata["status_code"] = response.status_code
            raw = bytearray()
            for part in response.iter_content(65536):
                if len(raw) + len(part) > 2097152:
                    raise ProbeError("native observation exceeds 2 MiB")
                raw.extend(part)
            metadata.update(response_entity_sha256=sha256(raw), response_entity_bytes=len(raw),
                            entity_encoding="requests decoded HTTP entity; not TCP wire")
            if response.status_code != 200:
                raise ProbeError("native observation HTTP status failed")
            data = json.loads(raw)["result"]
            points, offset = data["points"], data.get("next_page_offset")
            metadata.update(next_page_offset=offset, points_count=len(points),
                            snapshot_sha256=sha256(canonical(sorted(points, key=lambda p: str(p["id"])))))
            if len(points) > 42 or offset is not None:
                raise ProbeError("native observation overflow/incomplete pagination")
            return dict(points=points, next_page_offset=offset, http=metadata)
    finally:
        metadata["read_end_ns"] = time.monotonic_ns()
        diag.event("NATIVE_READ_HTTP", **metadata)


def native_preparation(diag, group, plan, assets, out):
    cfg = out / "configs" / "C-zero-business-helper.json"
    proxy = D.NativeIndexProxy(diag, diag.url, plan["collections"]["C"],
                                listen_port=plan["ports"]["native_proxy"], tag="native-eight", timeout=10)
    proc = None
    started = time.monotonic_ns()
    try:
        proxy.start()
        proc = group.spawn("gateway-native-zero-business", [assets["gateway_binary"]["path"], "-config", str(cfg)])
        proxy.bind_gateway(proc, Path(assets["gateway_binary"]["path"]), cfg)
        H.wait_http(f"http://127.0.0.1:{plan['ports']['gateway_C']}/healthz", timeout=30)
        fields = proxy.wait_for_indexes(timeout=max(1, 60 - (time.monotonic_ns() - started) / 1e9))
        if H.mock_request_count(group.log_path("mock-C")) != 0:
            raise ProbeError("zero-business helper performed a Mock business call")
        return fields
    finally:
        try:
            if proc is not None:
                diag.stop(proc, "gateway-native-zero-business")
        finally:
            try:
                proxy.close()
            finally:
                closed = proxy.closed or {}
                save_new(out / "native-preparation.json", dict(schema="bounded80_native_preparation_v1",
                    started_monotonic_ns=started, ended_monotonic_ns=time.monotonic_ns(),
                    chat_requests=0, fixtures=0, actual_stage1_refresh_ms=30000,
                    actual_config_sha256=file_sha(cfg), gateway_exit_code=None if proc is None else proc.poll(),
                    proxy_manifest_path=closed.get("proxy_manifest_path"), proxy_manifest_sha256=closed.get("proxy_manifest_sha256")))


def distribution_difference(reference, observed):
    result = {}
    if set(reference) != set(observed):
        raise ProbeError("distribution comparison fields are incomplete")
    for name in sorted(reference):
        old, new = reference[name], observed[name]
        keys = set(old["histogram"]) | set(new["histogram"])
        result[name] = dict(reference=old, observed=new,
            delta={key: new[key] - old[key] for key in ("count", "min", "max", "total")},
            histogram_delta={key: new["histogram"].get(key, 0) - old["histogram"].get(key, 0)
                             for key in sorted(keys, key=int)})
    return result


def freeze_source_receipt(diag, coordinator, plan, out):
    schema = diag.request("GET", "/collections/" + plan["collections"]["C"])["result"]["payload_schema"]
    frozen = coordinator.ledger.freeze_initial_sources(schema, wall_ns=time.time_ns())
    path = out / "initial-native-sources.json"
    save_new(path, frozen)
    reference_path = checked_reference(plan["source_reference"])
    reference = read_json(reference_path)
    sample = diag.sample("fresh_source_distribution_and_budget", full=True)
    diag.check()
    delta, reserve = plan["estimates"]["phase"], plan["finish_reserve_bytes"]
    estimate = dict(stage="C_warmup", observed_bytes=sample["logical_bytes"], needed_bytes=delta,
                    reserve_bytes=reserve, projected_with_reserve_bytes=sample["logical_bytes"] + delta + reserve)
    save_new(out / "source-distribution-budget-receipt.json", dict(
        schema="bounded80_new_source_distribution_budget_v1", new_source_path=str(path), new_source_sha256=file_sha(path),
        historical_reference=plan["source_reference"], historical_reference_active=False,
        distribution_diff=distribution_difference(reference["distribution"], frozen["distribution"]),
        new_native_usage_values=frozen["native_usage_values"], reference_native_usage_values=reference["native_usage_values"],
        usage_unit=frozen["usage_unit"], vector_note="four fresh native 512-dimensional vectors; no M16 ID or vector recomputation; no replicas",
        complete_budget_sample=dict(scan_start_unix_ns=sample.get("scan_start_unix_ns"), scan_end_unix_ns=sample.get("scan_end_unix_ns"),
            logical_bytes=sample["logical_bytes"], allocated_bytes=sample.get("allocated_bytes"),
            inventory_reference=diag.result["inventories"][-1]), next_warmup_estimate=estimate,
        distributions_required_equal=False, parameters_retuned=False))
    if estimate["projected_with_reserve_bytes"] > D.HARD_LIMIT:
        diag.fail("source_freeze_next_action_budget_refused", estimate)
        diag.check()
    diag.event("FRESH_SOURCE_DISTRIBUTION_AND_BUDGET_FROZEN", source_sha256=file_sha(path), **estimate)


def terminal_ledger(out, frozen, observers):
    items, stage_rows, read_errors = [], {}, []
    for arm in ("A", "C"):
        for phase in ("source", "warmup", "formal"):
            path = out / arm / phase / "requests.csv"
            if path.exists():
                try:
                    with path.open(encoding="utf-8-sig", newline="") as handle:
                        rows = list(csv.DictReader(handle))
                    ids = [int(row["trace_index"]) for row in rows]
                    if len(ids) != len(set(ids)):
                        raise ProbeError("duplicate client CSV identity")
                    stage_rows[arm, phase] = dict(zip(ids, rows))
                except Exception as exc:
                    read_errors.append(dict(arm=arm, phase=phase, path=str(path), error=str(exc)))
    observations = {}
    for observer in observers:
        for item in observer.observations:
            if item.get("identity"):
                observations.setdefault(identity_key(item["identity"]), []).append(item)
    for ordinal, row in enumerate(frozen["rows"], 1):
        identity = row["identity"]
        csv_row = stage_rows.get((identity["arm"], identity["phase"]), {}).get(row["i"])
        matches = observations.get(identity_key(identity), [])
        obs = next((item for item in matches if item.get("upstream_http_call_started_monotonic_ns")), matches[0] if matches else None)
        started = (out / identity["arm"] / identity["phase"] / "command.json").exists()
        state = ("stage_not_started" if not started else "client_terminal_missing") if csv_row is None else (
            "client_granted" if csv_row.get("dispatch_granted") == "true" else "client_not_dispatched")
        items.append(dict(identity=identity, ordinal=ordinal, client_state=state,
            client_row=csv_row, proxy_upstream_attempted=any(item.get("upstream_http_call_started_monotonic_ns") is not None for item in matches),
            proxy_request_written=any(item.get("upstream_request_written_monotonic_ns") is not None for item in matches),
            proxy_response_observed=any(item.get("upstream_headers_monotonic_ns") is not None for item in matches),
            proxy_observation_count=len(matches),
            proxy_observation_references=[dict(path=item.get("evidence_path"), rejection_sequence_id=item.get("rejection_sequence_id")) for item in matches],
            raw_observation_path=None if obs is None else obs.get("evidence_path")))
    return dict(schema="bounded80_terminal_ledger_v1", items=items, planned=80, read_errors=read_errors,
                note="client grant/HTTP terminal and proxy upstream attempts are separate; never infer not_dispatched from absent Gateway response")


def persist_ledgers(diag, coordinator, frozen, observers):
    errors, proofs = [], {}
    for name, producer in (("source-ledger", coordinator.ledger.export),
                           ("terminal-ledger", lambda: terminal_ledger(diag.out, frozen, observers))):
        path = diag.out / (name + ".json")
        try:
            value = producer()
            if not path.exists():
                save_new(path, value)
            if read_json(path) != value:
                raise ProbeError("closed evidence readback differs")
            proofs[name] = dict(path=str(path), sha256=file_sha(path), bytes=path.stat().st_size)
            if name == "terminal-ledger" and (len(value["items"]) != 80 or value["read_errors"]
                    or any(item["client_state"] == "client_terminal_missing" for item in value["items"])):
                raise ProbeError("terminal ledger has unknown or unreadable client outcomes")
        except Exception as exc:
            detail = dict(stage=name, type=type(exc).__name__, error=str(exc))
            errors.append(detail)
            diag.fail("critical_evidence_write_failed", detail)
    if proofs:
        try:
            proof_path = diag.out / "ledger-write-proofs.json"
            if not proof_path.exists():
                save_new(proof_path, proofs)
        except Exception as exc:
            errors.append(dict(stage="ledger_write_proofs", error=str(exc)))
            diag.fail("critical_evidence_write_failed", errors[-1])
    return dict(errors=errors, proofs=proofs, complete=not errors and len(proofs) == 2)


def close_owned(diag, group, observers, *, success, persist):
    """Keep sampling until owned actors exit; never scan concurrently with rm."""
    failures = []
    for label, proc in diag.procs:
        if label.startswith("loadgen-") and proc.poll() is None:
            diag.refuse_process_cleanup(proc, "client_exit_unconfirmed", dict(label=label, pid=proc.pid))
            try:
                diag.stop(proc, label)
            except Exception as exc:
                failures.append(dict(stage="client_stop", label=label, error=str(exc)))
    if any(label.startswith("loadgen-") and proc.poll() is None for label, proc in diag.procs):
        diag.fail("client_exit_unconfirmed_services_retained", failures)
        raise ProbeError("client remains unconfirmed: service stop forbidden by public lifecycle contract")
    try:
        group.stop()
    except Exception as exc:
        failures.append(dict(stage="service_stop", error=str(exc)))
    for observer in observers:
        try:
            observer.close()
        except Exception as exc:
            failures.append(dict(stage="observer_stop", error=str(exc)))
    try:
        diag.assert_cleanup_safe()
    except Exception as exc:
        failures.append(dict(stage="exit_proof", error=str(exc)))
    if failures:
        diag.fail("final_exit_or_cleanup_failed", failures)
        raise ProbeError("owned final exit proof incomplete")
    persisted = persist()
    # This full sample is taken with all services/clients exited. Only then can
    # the monitor stop; runtime deletion starts after a confirmed join.
    try:
        diag.sample("all_instances_exited_precleanup", full=True)
    finally:
        diag.finished.set()
        if diag.monitor:
            diag.monitor.join(timeout=10)
            if diag.monitor.is_alive():
                diag.fail("monitor_exit_unconfirmed", {})
                raise ProbeError("monitor still reading owned runtime")
    if success and persisted["complete"] and not diag.first_failure:
        return D.cleanup_owned(ROOT, diag.out / "runtime", diag.owner, diag.procs)
    return None


def await_main_coordination(diag, group, observers):
    """Only an unconfirmed-exit failure can enter this retained live monitor."""
    actors = [dict(label=label, pid=proc.pid, instance=diag.process_instances.get(id(proc)))
              for label, proc in diag.procs if proc.poll() is None]
    if not actors:
        return
    diag.event("NEEDS_MAIN_COORDINATION", actors=actors, admitted=False, cleanup_forbidden=True)
    print(json.dumps(dict(event="NEEDS_MAIN_COORDINATION", actors=actors,
                          admitted=False, monitor_retained=True), ensure_ascii=True), flush=True)
    # No new dispatch, new service, or repeated normal-path stop is attempted.
    # Keep this original parent/Popen ownership alive until main reconciles the
    # exact instances. D's worker can have stopped on its first cause, so the
    # parent also attempts bounded observations while retaining that cause.
    while any(label.startswith("loadgen-") and proc.poll() is None for label, proc in diag.procs):
        try:
            diag.sample("awaiting_main_client_exit")
        except Exception:
            pass
        time.sleep(.25)
    try:
        group.stop()
    except Exception as exc:
        diag.fail("main_coordination_service_stop_failed", str(exc))
    for observer in observers:
        observer.close()
    while any(proc.poll() is None for _, proc in diag.procs):
        try:
            diag.sample("awaiting_main_service_exit")
        except Exception:
            pass
        time.sleep(.25)
    diag.event("MAIN_COORDINATION_ALL_INSTANCE_EXIT_OBSERVED", admitted=False, cleanup_forbidden=True)


def final_evidence(diag, gate, coordinator, frozen, observers, summary, *, error, completed, cleanup):
    errors = []
    def attempt(name, callback):
        try:
            return callback()
        except Exception as exc:
            detail = dict(stage=name, type=type(exc).__name__, error=str(exc))
            errors.append(detail)
            diag.fail("final_evidence_failed", detail)
            return None
    attempt("final_scan", lambda: diag.sample("final", full=True))
    persisted = attempt("critical_ledgers", lambda: persist_ledgers(diag, coordinator, frozen, observers))
    if persisted and not persisted["complete"]:
        errors.extend(persisted["errors"])
    summary.update(error=error, primary_stop_trigger=diag.abort.trigger,
        monitor_first_failure=diag.first_failure, admission_first_failure=gate.first_failure,
        completed_phases=completed, completed_client_successes=len(coordinator.committed),
        proxy_admitted_requests=gate.cursor,
        gateway_upstream_call_attempts=sum(bool(item.get("upstream_http_call_started_monotonic_ns"))
            for observer in observers for item in observer.observations), fixtures=0,
        maximum_logical_bytes=diag.maximum, maximum_allocated_bytes=diag.maximum_allocated,
        samples=len(diag.sample_times), cleanup=cleanup, evidence_errors=errors,
        runtime_preserved_on_failure=cleanup is None,
        processes=[dict(label=label, pid=proc.pid, exited=proc.poll() is not None,
            returncode=proc.returncode, instance=diag.process_instances.get(id(proc))) for label, proc in diag.procs])
    summary["admitted"] = bool(error is None and not diag.first_failure and not gate.first_failure
                              and not errors and len(coordinator.committed) == 80 and cleanup is not None)
    attempt("summary", lambda: diag.save(diag.out / "summary.json", summary))
    attempt("final_event", lambda: diag.event("BOUNDED80_FINAL", admitted=summary["admitted"],
        ordinary_performance_admission=False, planned=80,
        successful_client_completions=len(coordinator.committed), fixtures=0))
    if errors:
        summary.update(admitted=False, evidence_errors=errors, monitor_first_failure=diag.first_failure)
        attempt("failed_summary", lambda: diag.save(diag.out / "summary.json", summary))
    return summary


def run(path):
    plan, assets, frozen, out = validate_plan(path, authorized=True)
    prepared = read_json(out / "prepared.json")
    if not prepared.get("complete") or prepared["plan_sha256"] != file_sha(path):
        raise ProbeError("prepared plan does not match authorization")
    for relative, expected in prepared["hashes"].items():
        if file_sha(D.owned_target(ROOT, out / relative)) != expected:
            raise ProbeError("prepared trace/config/audit mapping changed")
    save_new(out / "execution-freeze.json", dict(plan_sha256=file_sha(path),
        prepared_sha256=file_sha(out / "prepared.json"), source_hashes=plan["source_hashes"],
        execution_unix_ns=time.time_ns()))
    runtime = D.owned_target(ROOT, out / "runtime")
    runtime.mkdir(exist_ok=False)
    env = child_environment(plan, assets)
    D.owned_target(ROOT, Path(env["TEMP"])).mkdir(exist_ok=True)
    old_env = dict(os.environ)
    os.environ.clear(); os.environ.update(env)
    diag = D.Diagnostic(P, ROOT, out, {**plan, "group": "bounded80", "registered_shards": ["0"],
                                     "compact_inventory": True, "inventory_deltas": True})
    diag.collection = plan["collections"]["C"]
    ports = H.PortMap(plan["ports"]["qdrant_http"])
    for key in ("qdrant_http", "qdrant_grpc", "embedding", "reranker"):
        setattr(ports, key, plan["ports"][key])
    stack = H.L3Stack(runtime, ports)
    group = RegisteredGroup(diag, out / "logs", env, plan["service_commands"])
    stack.group = group
    diag.url = stack.qdrant_url
    save_new(runtime / D.MARKER, diag.owner)
    gate = AdmissionGate([row["identity"] for row in frozen["rows"]], abort=diag.abort,
                         check=diag.check, event=diag.event)
    session = P.requests.Session()
    session.trust_env = False
    coordinator = PhaseCoordinator(frozen["rows"], diag=diag, gate=gate,
        read_native=lambda: native_read(diag, session, plan["collections"]["C"]))
    observers, completed, error, cleanup = [], [], None, None
    def action(name, estimate, callback, *, full=False):
        def checked():
            resource_floor(diag, name)
            return callback()
        return diag.action(name, plan["estimates"][estimate], checked, full=full)
    def forward(row, observation):
        marker = ROOT / "b" / "business-started.json"
        if not marker.exists():
            save_new(marker, dict(identity=row["identity"], plan_sha256=file_sha(path),
                conservative_forward_attempt_boundary_monotonic_ns=time.monotonic_ns(),
                replacement_run_forbidden=True))
        coordinator.on_forward(row, observation)
    summary = dict(schema="bounded80_probe_summary_v1", admitted=False, ordinary_performance_admission=False,
                   run_id=plan["run_id"], business_chat_cap=80, native_fixture_cap=0)
    original_h_requests = H.requests
    preparation_http = PreparationHTTP(original_h_requests, diag, plan["ports"])
    H.requests = preparation_http
    try:
        save_new(out / "ports-before.json", exclusive_ports(plan["ports"]))
        diag.sample("initial", full=True)
        resource_floor(diag, "initial")
        diag.start_monitor()
        action("start_qdrant", "service", lambda: start_qdrant_owned(diag, stack))
        action("start_embedding", "service", lambda: stack._start_llama("embedding", ports.embedding,
            H.embedding_model_path(), extra=["--embedding", "-c", "2048", "-np", "8"]))
        action("start_reranker", "service", lambda: stack._start_llama("reranker", ports.reranker,
            H.reranker_model_path(), extra=["--reranking", "-c", "1024", "-np", "4"]))
        action("real_model_selfcheck", "service", lambda: save_new(out / "model-selfcheck.json", stack._selfcheck()))
        for arm in ("A", "C"):
            action("create_empty_" + arm, "create", lambda arm=arm: diag.request("PUT",
                   "/collections/" + plan["collections"][arm], plan["collection_request"]), full=True)
            info = diag.request("GET", "/collections/" + plan["collections"][arm])["result"]
            if (info.get("points_count") != 0 or info.get("segments_count") != 1
                    or info["config"]["optimizer_config"].get("indexing_threshold") != 10000
                    or info.get("payload_schema") != {}):
                raise ProbeError("empty initial collection effective factors differ")
            save_new(out / f"initial-{arm}-collection.json", info)
        for arm in ("A", "C"):
            ports.mock = plan["ports"]["mock_" + arm]
            mock_proc = action("start_mock_" + arm, "service", lambda arm=arm: group.spawn("mock-" + arm,
                [assets["mock_binary"]["path"], "-addr", f"127.0.0.1:{ports.mock}", "-node-id", "mock-a", *H.MOCK_COMMON_ARGS]))
            H.wait_http(f"http://127.0.0.1:{ports.mock}/health", timeout=30)
            if arm == "C":
                action("native_eight_zero_business", "native_preparation",
                       lambda: native_preparation(diag, group, plan, assets, out), full=True)
            gateway_proc = action("start_gateway_" + arm, "service", lambda arm=arm: group.spawn("gateway-" + arm,
                [assets["gateway_binary"]["path"], "-config", str(out / "configs" / f"{arm}.json")]))
            H.wait_http(f"http://127.0.0.1:{plan['ports']['gateway_' + arm]}/healthz", timeout=30)
            observer_folder = out / arm / "requests"
            observer_folder.mkdir()
            observer = StreamObserver(arm=arm, port=plan["ports"]["observer_" + arm],
                upstream_port=plan["ports"]["gateway_" + arm], folder=observer_folder,
                rows=frozen["rows"], gate=gate, parse=Sources.parse_complete_sse,
                before=coordinator.before, on_forward=forward, validate=coordinator.validate,
                model=plan["model"], temperature_policy="require_explicit_zero").start()
            observers.append(observer)
            for phase in ("source", "warmup", "formal"):
                rows = frozen["arms"][arm][phase]
                if not rows:
                    continue
                folder = out / arm / phase
                result, csv_rows = action(f"{arm}_{phase}", "phase", lambda rows=rows, folder=folder: controlled_phase(
                    diag=diag, gate=gate, coordinator=coordinator, observer=observer, rows=rows, folder=folder,
                    trace=folder / "trace.jsonl", binary=Path(assets["loadgen_binary"]["path"]),
                    model=plan["model"], key=H.API_KEY, env={**env, "GOMAXPROCS": "1"}))
                completed.append(dict(arm=arm, phase=phase, planned=len(rows),
                    client_run_id=csv_rows[0]["run_id"], outcome=result["outcome"]))
                if arm == "C":
                    coordinator.observe()
                    if phase == "source":
                        freeze_source_receipt(diag, coordinator, plan, out)
            observer.close()
            diag.event("ARM_DRAIN_COMPLETE", arm=arm, configured_drain_seconds=10, pending_clients=0,
                       outputs_confirmed_closed=True)
            diag.stop(gateway_proc, "gateway-" + arm)
            diag.stop(mock_proc, "mock-" + arm)
            diag.check()
        if len(coordinator.committed) != 80 or gate.cursor != 80 or gate.first_failure:
            raise ProbeError("whole80 completion/source audit is not closed")
    except BaseException as exc:
        error = dict(type=type(exc).__name__, error=str(exc))
        gate.seal("bounded80_failed", error)
        diag.fail("bounded80_failed", error)
    finally:
        try:
            cleanup = close_owned(diag, group, observers,
                success=error is None and not diag.first_failure and not gate.first_failure,
                persist=lambda: persist_ledgers(diag, coordinator, frozen, observers))
        except Exception as exc:
            diag.fail("final_exit_or_cleanup_failed", dict(type=type(exc).__name__, error=str(exc)))
            error = error or dict(type=type(exc).__name__, error=str(exc))
        finally:
            if any(proc.poll() is None for _, proc in diag.procs):
                await_main_coordination(diag, group, observers)
            diag.finished.set()
            if diag.monitor:
                diag.monitor.join(timeout=10)
                if diag.monitor.is_alive():
                    diag.fail("monitor_exit_unconfirmed", {})
            session.close()
            try:
                summary["preparation_http_counts"] = preparation_http.counts
                summary["qdrant_diagnostic_http_counts"] = diag.http_counts
                summary["native_source_read_http_attempts"] = getattr(diag, "native_read_attempts", 0)
                final_evidence(diag, gate, coordinator, frozen, observers, summary,
                               error=error, completed=completed, cleanup=cleanup)
            finally:
                H.requests = original_h_requests
                os.environ.clear(); os.environ.update(old_env)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="external bounded80 root; overrides BOUNDED80_ROOT")
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--prepare", action="store_true", help="freeze traces/configs and check configs; no serving or chat")
    args = parser.parse_args()
    configure_root(args.root)
    result = prepare(args.plan) if args.prepare else run(args.plan)
    print(json.dumps(dict(prepared=result.get("prepared"), admitted=result.get("admitted"),
                          ordinary_performance_admission=False, business_requests=result.get("business_requests")),
                     ensure_ascii=True))
    return 0 if result.get("prepared") or result.get("admitted") else 1


if __name__ == "__main__":
    raise SystemExit(main())
