"""Finite R2 C128 runner. Default is offline; native/HTTP require a new owned ticket."""

import argparse
import base64
import copy
import http.client
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REUSE = HERE.parents[1] / 'members/D-audit'
sys.path.insert(0, str(REUSE))

from mechanism_controller_v2 import Runner as FixtureRunner
from mechanism_controller_v2 import CONTROLLER, PORTS, cleanup_failed, parse_sse, port_state, read, save, sha, wire_target
from mechanism_windows_v2 import OwnedJob
from s04_audit_v2 import audit_arm, compare, rows

ROUND = REUSE.parent.parent
ORDER = ("service_curve",)
ACTION = "R2_Q08_C128_QUANTILE_DECISION_DIAGNOSTIC"
PENDING_GATEWAY = {"path": None, "sha256": None, "status": "PENDING_ROOT_QUALIFIED_BINARY"}


def redact(argv):
    result = [str(x) for x in argv]
    for i, value in enumerate(result[:-1]):
        if value == "--api-key":
            result[i + 1] = "<redacted>"
    return result


def aiperf_command(plan, arm_folder, key):
    return [plan["files"]["aiperf"]["path"], "profile", "--model", "Qwen3.8-27B", "--url", "http://127.0.0.1:19490",
            "--endpoint-type", "chat", "--api-key", key, "--streaming", "--input-file", plan["files"]["inputs"]["path"],
            "--custom-dataset-type", "mooncake_trace", "--no-fixed-schedule", "--dataset-sampling-strategy", "sequential",
            "--concurrency", "128", "--request-count", "65536", "--benchmark-duration", "60", "--benchmark-grace-period", "120",
            "--request-timeout-seconds", "120", "--wait-for-model-timeout", "0", "--tokenizer", "builtin", "--use-server-token-count",
            "--use-legacy-max-tokens", "--random-seed", "20261114", "--workers-max", "4", "--record-processors", "2",
            "--ui", "none", "--no-gpu-telemetry", "--no-server-metrics", "--export-level", "raw", "--export-http-trace",
            "--artifact-dir", str(arm_folder / "aiperf")]


def mock_command(plan, i, port):
    return [plan["files"]["mock"]["path"], "-addr", "127.0.0.1:" + str(port), "-node-id", "mock-" + str(i + 1),
            "-model-name", "Qwen3.8-27B", "-base-latency-ms", "120" if i < 2 else "260", "-tpot-ms", "8" if i < 2 else "14",
            "-tokens-min", "128", "-tokens-max", "128", "-queue-threshold", "16", "-queue-slope-ms", "40", "-max-queue-delay-ms", "1500",
            "-max-inflight", "200", "-prefix-cache-capacity", "0", "-rng-seed", str(20261114 + i), "-deterministic-request-seed"]


def verify_ticket(ticket, owner, output, now, bindings, window, ticket_path, ticket_sha):
    if ticket.get("controller_thread") != CONTROLLER or ticket.get("round") != "R2-20261115" or ticket.get("status") != "ACTIVE" or ticket.get("owner_thread") != owner:
        raise ValueError("Not an active owned sole-controller R2 ticket")
    if ticket.get("action") != ACTION or ticket.get("max_wall_seconds") != 600 or ticket.get("exclusive_host_window") is not True or ticket.get("bindings") != bindings or ticket.get("sequence") != list(ORDER):
        raise ValueError("Wrong action, bounds, order or exact bindings")
    start, end = (datetime.fromisoformat(ticket[k]) for k in ("valid_from", "valid_until"))
    if start.tzinfo is None or end.tzinfo is None or not start <= now < end or (end - now).total_seconds() < 600:
        raise ValueError("Ticket must cover the complete600s window including cleanup")
    if output.exists() or not output.is_relative_to(REUSE / "q08-runs") or str(output) != str(Path(ticket["output_root"]).resolve()):
        raise ValueError("New exact ticketed D sched-runs output required")
    if not ticket_path.is_relative_to(ROUND / "tickets"):
        raise ValueError("Only a new coordinator R2 tickets file is eligible")
    if window.get("controller_thread") != CONTROLLER or window.get("executor_thread") != owner or window.get("ticket_sha256") != ticket_sha or Path(window.get("ticket", "")).resolve() != ticket_path or window.get("native_started") is not True or window.get("executor_ended") is True or window.get("state") not in ("GRANTED", "RUNNING", "ACTIVE") or window.get("all_other_native_executors") != "PARKED":
        raise ValueError("Matching exclusive coordinator startup lease required")


def load_plan(require_binary=False):
    path = HERE / "q08-plan-v1.json"
    plan = read(path)
    if plan["sequence"] != list(ORDER) or plan["max_wall_seconds"] != 600 or plan["max_arms"] != 1:
        raise ValueError("Frozen finite plan differs")
    bindings = {"plan": {"path": str(path), "sha256": sha(path)}}
    for name, item in plan["files"].items():
        if name == "gateway" and item == PENDING_GATEWAY:
            if require_binary:
                raise ValueError("S10 binary pending: root qualified path/SHA and final review required")
            bindings[name] = item
            continue
        if sha(item["path"]) != item["sha256"]:
            raise ValueError("Frozen file drift:" + name)
        bindings[name] = item
    for name, path in (("script", Path(__file__).resolve()), ("audit", REUSE / "s04_audit_v2.py"),
                       ("reused_controller", REUSE / "mechanism_controller_v2.py"), ("windows_helper", REUSE / "mechanism_windows_v2.py")):
        bindings[name] = {"path": str(path), "sha256": sha(path)}
    if read(HERE / "q08-bindings-v1.json") != bindings or Path(sys.executable).resolve() != Path(plan["files"]["python"]["path"]):
        raise ValueError("Reviewed scripts/runtime bindings differ")
    base = read(plan["files"]["rr_config"]["path"])
    if "ttft_quantile_targets" in base["routing"].get("service_curve", {}):
        raise ValueError("RR config must omit ttft_quantile_targets entirely")
    expected = copy.deepcopy(base)
    expected["routing"]["strategy"] = "service_curve"
    expected["routing"].setdefault("service_curve", {})["ttft_queue_mode"] = "observed"
    expected["routing"]["service_curve"]["window_samples"] = 1024
    expected["routing"]["prediction_guard"] = {"enabled": True, "mode": "enforce"}
    expected["routing"]["service_curve"]["ttft_quantile_targets"] = {"p50_ms": 628.9471, "p99_ms": 1549.99145}
    expected["logging"] = {"level": "info", "access_log": True}
    expected["routing"]["log_decisions"] = True
    if read(plan["files"]["service_curve_config"]["path"]) != expected:
        raise ValueError("Candidate must only change original strategy to service_curve plus S09 observed/window1024/guard and fixed TTFT quantile targets only")
    if base["cache"]["enabled"] or base["prefix"]["enabled"] or base["retry"]["enabled"] or base["logging"] != {"level": "warn", "access_log": False} or base["routing"]["log_decisions"]:
        raise ValueError("Original no-cache/no-retry/logging-OFF policy differs")
    return plan, bindings, base


class Runner(FixtureRunner):
    """Only benchmark orchestration differs; retain validated v2 owned cleanup."""

    def __init__(self, args, ticket, plan, bindings, key):
        super().__init__(args, ticket, bindings, [], key)
        self.plan, self.deadline = plan, self.started + 600
        self.records = {arm: {"state": "NOT_RUN", "reason": "PREDECLARED_NOT_STARTED"} for arm in ORDER}
        self.http_ordinals = {}
        self.inputs = list(rows(plan["files"]["inputs"]["path"]))
        self.labels = list(rows(plan["files"]["labels"]["path"]))
        self.primes = read(plan["files"]["primes"]["path"])
        if len(self.primes) != 4 or len(self.inputs) != 65536 or len(self.labels) != len(self.inputs):
            raise ValueError("Frozen input/label/prime cardinality")
        for i, (item, label) in enumerate(zip(self.inputs, self.labels)):
            if label["sequence"] != i or item["session_id"] != label["session_id"] or item["payload"] != {"model": "Qwen3.8-27B", "messages": [{"role": "user", "content": label["prompt"]}], "temperature": 0, "max_tokens": 128, "stream": True}:
                raise ValueError("Frozen payload/label mismatch")

    def environment(self):
        env = super().environment()
        env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false",
                   TIKTOKEN_CACHE_DIR=self.plan["tiktoken_cache"], AIPERF_HTTP_CONNECTION_LIMIT="256",
                   AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD="24", AIPERF_DATASET_MMAP_CACHE_ENABLED="false",
                   AIPERF_DATASET_MMAP_BASE_PATH=str(self.root / "mmap"))
        return env

    def check(self):
        if self.stop.is_set() or self.remaining() <= 30:
            raise RuntimeError("Stop dispatch; global cleanup reserve reached")
        if getattr(self, "client_deadline", None) is not None and time.monotonic() >= self.client_deadline:
            raise RuntimeError("AIPerf process260s cap reached")

    def watchdog(self):
        if not self.watch_done.wait(max(0, self.remaining() - 30)):
            self.stop.set()
            self.abort_sockets()
            self.event("global600s_cleanup_reserve")
            if not self.watch_done.wait(max(0, self.remaining() - .5)) and self.job is not None:
                self.job.terminate_all()
                self.event("global600s_forced_job_FAILURE")

    def request(self, arm, port, path, payload=None, admin=False):
        self.check()
        ordinal = self.http_ordinals[arm] = self.http_ordinals.get(arm, 0) + 1
        count = self.admin_count.get(arm, 0) + int(payload is None)
        self.admin_count[arm] = count
        if count > 1250:
            raise RuntimeError("Administrative HTTP cap1250/arm exceeded")
        key = self.admin_key if admin else self.key
        client_time = self.client_deadline - time.monotonic() if getattr(self, "client_deadline", None) else 120
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=min(120 if payload is not None else 3, self.remaining() - 30, client_time))
        try:
            conn.connect()
            with self.lock:
                self.active[(arm, port)] = {"sock": conn.sock}
            data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
            conn.request("GET" if payload is None else "POST", path, body=data, headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            response = conn.getresponse()
            def capture_failure(body, complete, reason, error_type=None):
                record = {"arm": arm, "port": port, "path": path, "method": "GET" if payload is None else "POST", "ordinal": ordinal,
                          "prime_ordinal": len(self.records[arm]["primes"]) if payload is not None else None,
                          "status": response.status, "headers": {k.lower(): v for k, v in response.getheaders() if k.lower() not in ("authorization", "proxy-authorization", "api-key", "x-api-key")},
                          "body_base64": base64.b64encode(body).decode("ascii"), "body_bytes_captured": len(body),
                          "body_capture_complete": complete, "body_success_limit_bytes": 2 * 1048576,
                          "reason": reason, "read_error_type": error_type}
                save(self.root / arm / ("http-failure-" + str(ordinal).zfill(6) + ".json"), record)
            try:
                body = response.read(2 * 1048576 + 1)
            except Exception as error:
                capture_failure(getattr(error, "partial", b"")[:2 * 1048576 + 1], False, "BODY_READ_INCOMPLETE", type(error).__name__)
                raise
            if response.status != 200 or len(body) > 2 * 1048576:
                capture_failure(body, len(body) <= 2 * 1048576, "BODY_BOUND_EXCEEDED" if len(body) > 2 * 1048576 else "HTTP_NON200")
                raise RuntimeError("HTTP status/body bound failed")
            return {"status": response.status, "headers": {k.lower(): v for k, v in response.getheaders()}, "body_base64": base64.b64encode(body).decode("ascii")}
        finally:
            conn.close()
            with self.lock:
                self.active.pop((arm, port), None)

    def admin(self, arm, port, path, admin=False):
        result = self.request(arm, port, path, admin=admin)
        self.event("administrative_HTTP", arm=arm, port=port, path=path, status=result["status"])
        raw = base64.b64decode(result["body_base64"])
        return json.loads(raw) if path not in ("/health", "/healthz") else result

    def snapshots(self, arm, folder, when):
        result = {name: self.admin(arm, 19490, "/debug/" + name, name in ("affinity", "ratelimit")) for name in ("cache", "instances", "affinity", "ratelimit")}
        result["nodes"] = [self.admin(arm, port, "/admin/status") for port in PORTS[:4]]
        save(folder / (when + ".json"), result)
        if result["cache"].get("enabled") is not False or any(n.get("inflight") != 0 or n.get("failed") != 0 or n.get("rejected") != 0 for n in result["nodes"]):
            raise RuntimeError("Disabled cache/drained error-free Mock state not proved")
        return result

    def post_run_model_state(self, arm, folder):
        # One diagnostic after natural client exit/export and origin drain; never a quality gate.
        path = "/debug/instances?explain=Qwen3.8-27B"
        output = folder / "post-run-model-state.json"
        result = {"status": "UNKNOWN", "phase": "AFTER_CLIENT_EXIT0_COMPLETE_EXPORT_AND_ORIGIN_DRAIN_BEFORE_CLEANUP",
                  "auth": "business", "path": path,
                  "limits": "End-state only; nil-body default256 candidate costs are not actual128; no historical decision inference"}
        try:
            result["response"] = self.admin(arm, 19490, path, admin=False)
            result["status"] = "CAPTURED_API_RESPONSE"
            save(output, result)
        except Exception as error:
            result.update(status="UNKNOWN", error_type=type(error).__name__)
            try:
                save(output, result)
            except Exception as write_error:
                result["evidence_write_error_type"] = type(write_error).__name__
        return {k: v for k, v in result.items() if k != "response"}

    def start(self, name, argv, folder, console=True):
        self.check()
        try:
            return self.job.start(name, argv, folder, self.environment(), console=console)
        finally:
            # Redact metadata only, after CreateProcess receives the original argv.
            for process in self.job.processes:
                process.argv = redact(process.argv)

    def ready(self, arm, port, process):
        # Administrative readiness only, in the original sequential start order.
        deadline = time.monotonic() + 15
        while True:
            if process.poll() is not None:
                raise RuntimeError("Owned service exited during readiness")
            try:
                self.admin(arm, port, "/healthz" if port == 19490 else "/health")
                return
            except (OSError, http.client.HTTPException):
                if time.monotonic() >= deadline:
                    raise RuntimeError("Administrative readiness deadline")
                time.sleep(.2)

    def arm(self, arm):
        folder = self.root / arm
        folder.mkdir()
        record = self.records[arm] = {"state": "STARTED", "started_unix": time.time(), "primes": []}
        save(folder / "receipt.json", record)
        ports = port_state()
        save(folder / "preflight-ports.json", ports)
        if any(v != "FREE_AT_CHECK" for v in ports.values()):
            raise RuntimeError("Occupied/unknown ports; foreign processes untouched")
        if self.psutil.virtual_memory().available <= 3 * 2**30:
            raise RuntimeError("Original freeRAM>3GiB gate failed")
        self.job = OwnedJob()
        self.current_folder = folder
        failed = False
        try:
            spec = self.plan["arms"][arm]
            cfg = self.plan["files"][spec["config"]]["path"]
            check = self.start("check-config", [self.plan["files"]["gateway"]["path"], "-config", cfg, "-routing", spec["mode"], "-check-config"], folder, console=False)
            check.wait(min(8, max(0, self.remaining() - 30)))
            if check.poll() != 0:
                raise RuntimeError("Owned -check-config failed/timed out")
            roots = []
            for i, port in enumerate(PORTS[:4]):
                roots.append(self.start("mock-" + str(i + 1), mock_command(self.plan, i, port) + ["-diagnostic-timings", "-stage-timing-header"], folder))
                self.ready(arm, port, roots[-1])
            roots.append(self.start("gateway", [self.plan["files"]["gateway"]["path"], "-config", cfg, "-routing", spec["mode"], "-semantic-shutdown-drain", "8s"], folder))
            self.ready(arm, 19490, roots[-1])
            for prime in self.primes:
                payload = {"model": "Qwen3.8-27B", "messages": [{"role": "user", "content": prime["prompt"]}], "temperature": 0, "max_tokens": 128, "stream": True}
                prime_record = {"intent_id": prime["intent_id"], "payload": payload, "state": "DISPATCHED_RESPONSE_UNKNOWN"}
                record["primes"].append(prime_record)
                save(folder / "primes.json", record["primes"])
                response = self.request(arm, 19490, "/v1/chat/completions", payload)
                prime_record.update(state="RECEIVED", **response)
                save(folder / "primes.json", record["primes"])
                packets = [{"base64": base64.b64encode(line).decode("ascii")} for line in base64.b64decode(response["body_base64"]).splitlines(keepends=True)]
                facts = parse_sse(packets)
                if facts["parse_errors"] or facts["done"] != 1 or facts["stop"] != 1 or facts["units"] != 128 or not facts["content_events"] or not wire_target(facts, True)["valid"]:
                    raise RuntimeError("Original prime stream failed")
            self.check()
            time.sleep(2)
            self.snapshots(arm, folder, "before")
            argv = aiperf_command(self.plan, folder, self.key)
            record.update(state="PROFILING", aiperf_command=redact(argv), aiperf_started_unix=time.time())
            save(folder / "receipt.json", record)
            client = self.start("aiperf", argv, folder)
            self.client_deadline, next_update = time.monotonic() + 260, time.monotonic() + 30
            self.psutil.cpu_percent()
            print(arm + " AIPERF C128 60s START", flush=True)
            with (folder / "telemetry.jsonl").open("x", encoding="utf-8") as log:
                while client.poll() is None:
                    self.check()
                    if any(p.poll() is not None for p in roots):
                        raise RuntimeError("Client260s cap or owned service exited")
                    sample = {"unix": time.time(), "system_cpu_percent": self.psutil.cpu_percent(), "available_memory_bytes": self.psutil.virtual_memory().available,
                              "processes": [], "nodes": [self.admin(arm, p, "/admin/status") for p in PORTS[:4]]}
                    for p in roots + [client]:
                        try:
                            tree = [self.psutil.Process(p.pid)]
                            tree += tree[0].children(recursive=True)
                            sample["processes"].append({"name": p.name, "rss_bytes": sum(x.memory_info().rss for x in tree), "cpu_seconds": sum(sum(x.cpu_times()[:2]) for x in tree), "processes": len(tree)})
                        except (self.psutil.NoSuchProcess, self.psutil.AccessDenied):
                            sample["processes"].append({"name": p.name, "state": "UNKNOWN_EXITED_OR_DENIED"})
                    log.write(json.dumps(sample) + "\n")
                    log.flush()
                    if time.monotonic() >= next_update:
                        print(arm + " elapsed remaining_global=" + str(round(self.remaining(), 1)), flush=True)
                        next_update += 30
                    time.sleep(1)
            self.check()
            self.client_deadline = None
            record.update(aiperf_exit_code=client.poll(), aiperf_finished_unix=time.time())
            if client.poll() != 0 or read(folder / "aiperf/profile_export_aiperf.json").get("is_complete") is not True:
                raise RuntimeError("AIPerf nonzero/incomplete export")
            after = self.snapshots(arm, folder, "after")
            if sum(n["completed"] for n in after["nodes"]) < 132:
                raise RuntimeError("Missing completed Mock work")
            record["post_run_model_state"] = self.post_run_model_state(arm, folder)
            record["state"] = "EXPORTED_AWAITING_AUDIT"
        except BaseException as error:
            failed = True
            record.update(state="FAILED", error_type=type(error).__name__, reason=str(error) if isinstance(error, RuntimeError) else "See retained raw records")
            self.fail(arm + ":" + record["reason"])
        finally:
            self.client_deadline = None
            cleanup = self.clean_job(self.job, folder)
            self.job = None
            if cleanup_failed(cleanup):
                failed = True
                record["state"] = "FAILED"
                self.fail(arm + ":owned_cleanup_unknown_or_forced")
            record["finished_unix"] = time.time()
            save(folder / "receipt.json", record)
        if not failed:
            try:
                self.check()
                audit = audit_arm(folder, self.inputs, self.labels, record["primes"])
                save(folder / "audit.json", audit)
                record["audit"] = audit["summary"]
                if audit["summary"]["issues"]:
                    raise RuntimeError("business_or_provenance_audit")
                record["state"] = "COMPLETE_PROTOCOL_AWAITING_ROOT_REVIEW"
            except BaseException as error:
                record["state"] = "FAILED"
                record["audit_error_type"] = type(error).__name__
                record.setdefault("audit", {"status": "UNKNOWN_FILE_AUDIT_INCOMPLETE"})
                self.fail(arm + ":file_audit_failed_or_incomplete")
            save(folder / "receipt.json", record)
        save(self.root / "ledger.json", self.records)

    def run(self):
        import psutil
        self.psutil = psutil
        self.root.mkdir(parents=True, exist_ok=False)
        for name in ("temp", "mmap"):
            (self.root / name).mkdir()
        save(self.root / "bindings.json", self.bindings)
        save(self.root / "ticket.json", self.ticket)
        save(self.root / "planned-ledger.json", self.records)
        watcher = threading.Thread(target=self.watchdog, daemon=True)
        watcher.start()
        try:
            for arm in ORDER:
                self.check()
                if self.errors or self.remaining() < 305:
                    raise RuntimeError("No clean full next-arm window; later arms NOT_RUN")
                self.arm(arm)
        except BaseException as error:
            self.fail("controller:" + type(error).__name__)
            self.abort_sockets()
        finally:
            if self.job is not None:
                try:
                    self.clean_job(self.job, self.current_folder)
                except BaseException:
                    self.job.terminate_all()
                self.fail("outer_cleanup_fallback_FAILURE")
                self.job = None
            self.watch_done.set()
            watcher.join(.2)
            save(self.root / "ledger.json", self.records)
            contrasts = {"service_curve": {"status": "DIAGNOSTIC_ONLY_NO_RR"}}
            save(self.root / "result.json", {"status": "SINGLE_ARM_DIAGNOSTIC_COMPLETE_AWAITING_ROOT_REVIEW" if not self.errors else "FAILED_OR_INCOMPLETE",
                 "errors": self.errors, "elapsed_seconds": time.monotonic() - self.started, "contrasts": contrasts,
                 "administrative_HTTP_counts": self.admin_count, "sequence": list(ORDER), "stable_acceptance": "NOT_ESTABLISHED", "FINAL": "NOT_RUN"})
        return not self.errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--ticket", type=Path)
    parser.add_argument("--ticket-sha256")
    parser.add_argument("--owner-thread")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--key-env", default="ROUTECACHE_R2_BUSINESS_KEY")
    args = parser.parse_args()
    if not args.execute:
        print("PLAN_ONLY: no native process, HTTP or lease mutation; new exact R2 SCHED ticket required")
        return
    if os.name != "nt" or not all((args.ticket, args.ticket_sha256, args.owner_thread, args.output)):
        parser.error("Windows plus every new owner/ticket/output binding required")
    args.execution_started = time.monotonic()
    plan, bindings, base = load_plan(require_binary=True)
    if sha(args.ticket) != args.ticket_sha256:
        parser.error("Ticket digest changed")
    ticket = read(args.ticket)
    window = read(ROUND / "active-native-window.json")
    verify_ticket(ticket, args.owner_thread, args.output.resolve(), datetime.now(timezone.utc), bindings, window, args.ticket.resolve(), args.ticket_sha256)
    key = os.environ.get(args.key_env)
    if not key or key not in base["auth"]["api_keys"]:
        parser.error("Frozen business key environment missing; never printed")
    runner = Runner(args, ticket, plan, bindings, key)
    runner.admin_key = base["auth"]["admin_api_keys"][0]
    verify_ticket(ticket, args.owner_thread, args.output.resolve(), datetime.now(timezone.utc), bindings, read(ROUND / "active-native-window.json"), args.ticket.resolve(), args.ticket_sha256)
    raise SystemExit(0 if runner.run() else 1)


if __name__ == "__main__":
    main()
