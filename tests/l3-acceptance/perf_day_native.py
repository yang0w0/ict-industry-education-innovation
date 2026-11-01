"""Explicit bounded performance-day G/O entry and shared asynchronous raw guard.

This module never changes the ordinary semantic_perf admission gate. Native
services and request counts require an immutable main-authorized batch plan.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import zlib


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_new(path, value):
    with Path(path).open("xb") as output:
        output.write(canonical(value))


class RawGuard:
    """Read flushed gzip outside the HTTP path; preserve all original evidence.

    Body validity and known forbidden reuse are checked as they become visible.
    A valid native source is a separate final-watermark audit, never inferred
    from this guard or from a cache-status header.
    """
    def __init__(self, path, trace_rows, arm, diag, max_tokens=512):
        if arm not in ("D", "G", "O") or max_tokens != 512:
            raise ValueError("explicit frozen arm and max512 required")
        self.path, self.arm, self.diag = Path(path), arm, diag
        self.rows = {row["i"]: row for row in trace_rows}
        if len(self.rows) != len(trace_rows):
            raise ValueError("raw guard trace identities duplicated")
        self.max_tokens = max_tokens
        self.position = self.count = self.cpu_ns = 0
        self.pending = b""
        self.decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        self.seen = set()
        self.failure = None
        self.stop_event = threading.Event()
        self.thread = None

    def _record(self, raw):
        from perf_day_sources import parse_loadgen_record
        record = json.loads(raw)
        index = record.get("trace_index")
        if index not in self.rows or index in self.seen:
            raise ValueError("raw guard unknown/duplicate trace identity")
        row = self.rows[index]
        prompt = row.get("question", row.get("prompt"))
        if not isinstance(prompt, str) or ("question" in row and "prompt" in row and row["question"] != row["prompt"]):
            raise ValueError("frozen request prompt alias missing or conflicting")
        parsed = parse_loadgen_record(record, max_output_units=self.max_tokens)
        if parsed["http_status"] != 200 or parsed["body"] is None:
            raise ValueError("raw business status or complete body invalid")
        request = parsed["request_body"]
        if (request.get("stream") is not True or request.get("temperature") != 0
                or request.get("messages", [{}])[-1].get("content") != prompt):
            raise ValueError("actual request stream/temperature/prompt differs from frozen trace")
        units = parsed["body"]["usage"]["completion_tokens"]
        if not 20 <= units <= 80:
            raise ValueError("unchanged Mock output work-unit range violated")
        headers = {key.lower(): value for key, value in parsed["response_headers"].items()}
        def single(name):
            value = headers.get(name)
            if isinstance(value, list):
                if len(value) != 1:
                    raise ValueError("ambiguous response evidence header")
                return value[0]
            return value
        status = single("x-cache-status")
        if self.arm == "D":
            if "x-cache-status" in headers or "x-cache-layer" in headers:
                raise ValueError("direct Baseline unexpectedly contains gateway cache headers")
        elif not isinstance(status, str) or not status:
            raise ValueError("gateway cache classification missing")
        elif self.arm == "G" and (status != "DISABLED" or single("x-cache-layer") not in (None, "")):
            raise ValueError("cache-off cost arm must report actual DISABLED without a cache layer")
        elif self.arm == "O" and status not in ("HIT", "MISS", "BYPASS", "MERGED"):
            raise ValueError("candidate cache error/disabled/unknown classification observed")
        elif self.arm == "O" and status == "HIT" and single("x-cache-layer") not in ("L1", "L2", "L3"):
            raise ValueError("candidate stored hit lacks an actual cache layer")
        elif self.arm == "O" and row["kind"] == "novel" and status not in ("MISS", "BYPASS"):
            raise ValueError("preregistered NEW generation request reused an answer")
        self.seen.add(index)
        self.count += 1

    def poll(self):
        started = time.thread_time_ns()
        try:
            if not self.path.exists():
                return
            with self.path.open("rb") as source:
                source.seek(self.position)
                encoded = source.read(65536)
            self.position += len(encoded)
            if not encoded:
                return
            self.pending += self.decoder.decompress(encoded, 16777216)
            if self.decoder.unconsumed_tail or self.decoder.unused_data:
                raise ValueError("raw gzip expansion/member bound violated")
            while b"\n" in self.pending:
                raw, self.pending = self.pending.split(b"\n", 1)
                if raw:
                    self._record(raw)
            if len(self.pending) > 4194304:
                raise ValueError("raw JSONL record bound exceeded")
        finally:
            self.cpu_ns += time.thread_time_ns() - started

    def _run(self):
        while True:
            try:
                self.poll()
            except Exception as exc:
                self.failure = dict(type=type(exc).__name__, reason=str(exc),
                                    discovered_monotonic_ns=time.monotonic_ns(),
                                    records_checked=self.count, compressed_offset=self.position)
                self.diag.fail("raw_body_or_known_reuse_failure", self.failure)
                return
            if self.stop_event.wait(.05):
                return

    def start(self):
        self.thread = threading.Thread(target=self._run, name="raw-body-guard")
        self.thread.start()
        return self

    def finish(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(3)
        if self.thread and self.thread.is_alive():
            self.diag.fail("raw_guard_exit_unconfirmed", {})
            raise RuntimeError("raw guard still active")
        try:
            deadline = time.monotonic()+5
            while self.path.exists() and self.position < self.path.stat().st_size:
                if time.monotonic() >= deadline:
                    raise TimeoutError("raw guard final tail upper bound exceeded")
                self.poll()
            if self.failure or not self.decoder.eof or self.pending or self.count != len(self.rows):
                raise ValueError("raw guard closed gzip/count/watermark incomplete")
        except Exception as exc:
            if self.failure is None:
                self.failure = dict(type=type(exc).__name__, reason=str(exc), records_checked=self.count)
                self.diag.fail("raw_guard_final_watermark_failure", self.failure)
            raise
        return dict(records_checked=self.count, planned=len(self.rows), compressed_bytes_read=self.position,
                    gzip_eof=self.decoder.eof, known_wrong_reuse_detected=False,
                    native_source_validated=False, guard_thread_cpu_ns=self.cpu_ns,
                    source_scope="final native/origin watermark audit still required",
                    discovery_scope="asynchronous flushed raw gzip; no HTTP-path interception")


def validate_capture_phase_policy(plan):
    limits = plan.get("capture_limits", {})
    if not isinstance(limits, dict) or type(limits.get("observe_upstream_phases", False)) is not bool:
        raise ValueError("upstream phase observation policy must be an explicit bool")
    if limits.get("observe_upstream_phases") and not plan.get("series_supplement"):
        raise ValueError("upstream phase observation requires its separately frozen series supplement")
    policy = limits.get("upstream_pool_policy", "legacy")
    idle_ms = limits.get("upstream_pool_max_idle_ms", 0)
    if type(policy) is not str or policy not in ("legacy", "guarded_idle"):
        raise ValueError("explicit known upstream pool policy required")
    if type(idle_ms) is not int or idle_ms < 0 or (policy == "legacy" and idle_ms != 0):
        raise ValueError("upstream pool idle bound must be an explicit policy-bound integer")
    if policy == "guarded_idle" and (
            idle_ms <= 0 or limits.get("upstream_keepalive") is not True
            or limits.get("observe_upstream_phases") is not True or not plan.get("series_supplement")):
        raise ValueError("guarded pool requires positive idle bound, keepalive, phase observation and supplement")


def validate_plan(path):
    path = Path(path).absolute()
    plan = json.loads(path.read_bytes())
    validate_capture_phase_policy(plan)
    if plan.get("arm") not in ("G", "O") or plan.get("mode") not in (
            "native_wiring", "gateway_cost", "candidate_screen", "formal_optimized"):
        raise ValueError("new explicit native experiment mode required")
    frozen = dict(max_tokens=512, hard_limit_bytes=1073741824, early_stop_bytes=805306368,
                  finish_reserve_bytes=67108864, raw_SSE_capture=True, native_fixture_cap=0)
    if any(type(plan.get(key)) is not type(value) or plan[key] != value for key, value in frozen.items()):
        raise ValueError("native correctness/resource bounds differ")
    if type(plan.get("qdrant_wal_open_tmp_rescan", False)) is not bool:
        raise ValueError("WAL observation policy must be an explicit bool")
    if plan.get("qdrant_wal_open_tmp_rescan") and not plan.get("resource_supplement"):
        raise ValueError("WAL observation requires its separately frozen resource supplement")
    if type(plan.get("gzip_closed_gateway_logs", False)) is not bool:
        raise ValueError("closed log representation policy must be an explicit bool")
    if plan.get("gzip_closed_gateway_logs") and (
            not plan.get("log_representation_supplement")
            or type(plan.get("closed_gateway_log_gzip_limit_bytes")) is not int
            or plan["closed_gateway_log_gzip_limit_bytes"] != 25165824):
        raise ValueError("closed logs require the frozen supplement and24MiB encoded bound")
    if (not .25 <= plan.get("sample_interval_seconds", .25) <= 1
            or plan.get("cleanup_reserve_seconds", 0) < 180
            or plan.get("audit_timeout_seconds", 0) < 1
            or plan.get("evidence_reserve_seconds", 0) < 30):
        raise ValueError("explicit observation/cleanup/audit reserve required")
    master = json.loads((Path(plan["master_root"]) / "protocol.json").read_bytes())
    window = master.get("current_service_window") or {}
    if (window.get("status") != "authorized" or window.get("owner") != "main"
            or window.get("plan_sha256") != sha(path)):
        raise ValueError("main immutable native measurement window does not match")
    from perf_day_calendar import check_calendar_admission
    check_calendar_admission(plan, master)
    for name, expected in plan["source_hashes"].items():
        if sha(name) != expected:
            raise ValueError("native producer source changed: " + name)
    for asset in plan["assets"].values():
        if sha(asset["path"]) != asset["sha256"]:
            raise ValueError("native dependency binary/model changed")
    count, seen, traces = 0, set(), {}
    for phase in plan["phases"]:
        raw = Path(phase["trace_path"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != phase["trace_sha256"]:
            raise ValueError("native phase trace changed")
        rows = [json.loads(line) for line in raw.splitlines() if line]
        if len(rows) != phase["count"] or not rows:
            raise ValueError("native phase count mismatch")
        for row in rows:
            if (not isinstance(row.get("prompt"), str) or not row["prompt"].strip()
                    or row["i"] in seen or row["max_tokens"] != 512 or row["stream"] is not True
                    or row["expected_answer_id"] != ""):
                raise ValueError("native trace identity/output mapping changed")
            seen.add(row["i"])
        if rows[0]["at_ms"] != 0 or any(a["at_ms"] > b["at_ms"] for a, b in zip(rows, rows[1:])):
            raise ValueError("native phase arrival clock invalid")
        count += len(rows)
        traces[phase["name"]] = (raw, rows)
    if count != plan["business_chat_cap"] or len(traces) != len(plan["phases"]):
        raise ValueError("native total request or phase identity mismatch")
    return plan, traces


def run(path):
    import storage_diagnostic as D
    import semantic_perf as P
    from client_control import ControlledClient
    from l3harness import API_KEY
    from perf_day import watch_terminals
    from perf_day_stack import NativeStack
    from perf_day_sources import audit_face
    started = time.monotonic()
    old_environment = dict(os.environ)
    plan, traces = validate_plan(path)
    root, out = Path(plan["budget_root"]).absolute(), Path(plan["out"]).absolute()
    D.owned_target(root, out).mkdir(exist_ok=False)
    save_new(out / "frozen-plan.json", plan)
    diag = D.Diagnostic(P, root, out, dict(plan, group=plan["mode"], compact_inventory=True,
                                        inventory_deltas=True))
    diag.collection = plan["collection"]
    stack, client, capture_thread = NativeStack(diag, plan, out), None, None
    capture_done = threading.Event()
    work_done = threading.Event()
    work_deadline = started+plan["wall_limit_seconds"]-plan["cleanup_reserve_seconds"]-plan["audit_timeout_seconds"]-plan["evidence_reserve_seconds"]
    if work_deadline <= started:
        raise ValueError("work upper bound does not fit frozen reserves")
    def deadline_watch():
        if not work_done.wait(max(0, work_deadline-time.monotonic())):
            diag.fail("batch_work_deadline", dict(wall_limit_seconds=plan["wall_limit_seconds"],
                cleanup_reserve_seconds=plan["cleanup_reserve_seconds"],
                audit_timeout_seconds=plan["audit_timeout_seconds"]))
    deadline_thread = threading.Thread(target=deadline_watch, name="native-work-deadline")
    deadline_thread.start()
    capture_count = 0
    summary = dict(schema="perf_day_native_run_v1", complete=False, formal_performance_admission=False,
                   phases=[], first_failure=None, source_audit=None)
    def pump():
        nonlocal capture_count
        while True:
            try:
                proxy = stack.native_proxy
                if proxy is not None:
                    capture_count += stack.poll_native()
                    if proxy.failure_event.is_set():
                        diag.fail("native_capture_failure", proxy.first_failure)
                        return
            except Exception as exc:
                diag.fail("native_capture_observation_reader_failed", dict(type=type(exc).__name__, reason=str(exc)))
                return
            if capture_done.wait(.025):
                return
    try:
        stack.prepare()
        marker = D.owned_target(root, stack.runtime/D.MARKER)
        save_new(marker, diag.owner)
        diag.prepare_qdrant_startup()
        diag.event("RUNTIME_OWNER_MARKER_VERIFIED", path=str(marker), sha256=sha(marker),
                   scope="existing Diagnostic original-owner guard; no relaxed cleanup rule")
        os.environ.clear()
        os.environ.update(stack.env)
        diag.sample("initial", full=True)
        diag.start_monitor()
        check_argv = [plan["assets"]["gateway_binary"]["path"], "-config",
                      str(stack.cfg_paths["business"]), "-check-config"]
        with (out/"gateway-config-check.log").open("xb") as check_log:
            check_proc = subprocess.Popen(check_argv, cwd=out, env=stack.env, stdout=check_log,
                stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)
            diag.register_process("gateway-config-check", check_proc)
            try:
                check_proc.wait(timeout=5)
            finally:
                diag.stop(check_proc, "gateway-config-check")
            if check_proc.returncode != 0:
                raise RuntimeError("actual Gateway binary rejected frozen business configuration")
        capture_thread = threading.Thread(target=pump, name="native-capture-watermark-drain")
        capture_thread.start()
        stack.start_dependencies()
        import requests
        with requests.Session() as session:
            session.trust_env = False
            status = session.get(f"http://127.0.0.1:{plan['ports']['mock']}/admin/status",
                                 timeout=max(.1, min(5, work_deadline-time.monotonic())))
            diag.event("MOCK_EFFECTIVE_STATUS_HTTP", status=status.status_code,
                       discovery="one preparation read before any business; not a periodic pressure gauge")
            status.raise_for_status()
            actual = status.json()
        save_new(out/"mock-status-before.json", actual)
        expected = dict(rng_seed=plan["rng_seed"], tokens_range=[20,80], base_latency_ms=120,tpot_ms=8,
            queue_threshold=16,queue_slope_ms=30,max_queue_delay_ms=800,max_inflight=200,
            tpot_batch_threshold=6,tpot_batch_slope=.08,tpot_max_multiple=4)
        if any(actual.get(key) != value for key, value in expected.items()):
            raise ValueError("actual Mock seeded distribution/physical curve differs from frozen Baseline")
        stack.prepare_native_indexes()
        stack.start_business_gateway()
        for phase in plan["phases"]:
            diag.check()
            raw, rows = traces[phase["name"]]
            folder = out / phase["name"]
            folder.mkdir(exist_ok=False)
            trace = folder / "trace.jsonl"
            trace.open("xb").write(raw)
            command = [plan["assets"]["loadgen_binary"]["path"], "-url", stack.gateway_url,
                "-model", plan["model"], "-key", API_KEY, "-tenant", "loadtest",
                "-system-prompt-repeats", str(plan["system_prompt_repeats"]), "-trace", str(trace),
                "-concurrency", str(phase.get("concurrency", plan["concurrency"])), "-max-tokens", "512", "-stream=true",
                "-request-timeout", str(plan["request_timeout_seconds"])+"s", "-trace-timeout",
                str(plan["wall_limit_seconds"])+"s", "-drain", str(plan["drain_seconds"])+"s",
                "-connection-warm", "0", "-dial-concurrency", str(phase.get("concurrency", plan["concurrency"])),
                "-out-dir", str(folder), "-csv", str(folder/"requests.csv"), "-label", plan["run_id"],
                "-control-stdin", "-live-jsonl", "samples.jsonl", "-diagnostic-events", "diagnostics.jsonl",
                "-response-evidence", "responses.jsonl.gz"]
            save_new(folder/"client-command.json", dict(argv=command))
            result = guard_result = None
            phase_receipt = dict(name=phase["name"], planned=len(rows), outcome="started",
                                 client=None, raw_guard=None, folder=str(folder))
            summary["phases"].append(phase_receipt)
            def measure():
                nonlocal client, result, guard_result
                stack.resource_floor("loadgen_"+phase["name"])
                client = ControlledClient(command, folder, trace, env=stack.env, drain_seconds=plan["drain_seconds"])
                diag.register_process("loadgen-"+phase["name"], client.proc)
                done = threading.Event()
                watcher = threading.Thread(target=watch_terminals,
                    args=(folder/"responses.jsonl.gz.index.jsonl", diag, done), name="native-terminal-gate")
                guard = RawGuard(folder/"responses.jsonl.gz", rows, plan["arm"], diag).start()
                watcher.start()
                try:
                    result = client.wait(diag.abort, timeout=max(1, work_deadline-time.monotonic()))
                finally:
                    done.set()
                    watcher.join(3)
                    if watcher.is_alive():
                        diag.fail("terminal_reader_exit_unconfirmed", {})
                    guard_result = guard.finish()
                if result.get("forced"):
                    diag.refuse_process_cleanup(client.proc, "forced_client", result)
                if (result.get("outcome") != "completed" or not result.get("control_accepted")
                        or not result.get("performance_valid")):
                    raise RuntimeError("native controlled phase failed or incomplete")
            try:
                diag.action("phase_"+phase["name"], phase["estimated_increment_bytes"], measure, full=False)
                phase_receipt["outcome"] = "completed"
            finally:
                phase_receipt.update(client=result, raw_guard=guard_result)
                if phase_receipt["outcome"] != "completed":
                    phase_receipt["outcome"] = "failed_or_incomplete"
            if phase["name"] == "source":
                summary["native_source_readback"] = stack.verify_source_phase(folder, rows)
            deadline = time.monotonic()+phase.get("settle_after_seconds", 0)
            while time.monotonic() < deadline:
                diag.check()
                if diag.abort.event.wait(min(.1, deadline-time.monotonic())):
                    diag.check()
        summary["complete"] = True
    except BaseException as exc:
        diag.fail("native_batch_failed", dict(type=type(exc).__name__, reason=str(exc)))
        summary["error"] = dict(type=type(exc).__name__, reason=str(exc))
    finally:
        work_done.set()
        deadline_thread.join(2)
        if deadline_thread.is_alive():
            diag.fail("batch_deadline_thread_exit_unconfirmed", {})
        if client is not None and client.proc.poll() is None:
            diag.abort.request("native_finalize_client_pending", {})
            try:
                client.wait(diag.abort, timeout=plan["drain_seconds"]+5)
            except Exception as exc:
                diag.fail("native_client_exit_unconfirmed", str(exc))
        if client is not None and client.proc.poll() is None:
            try:
                diag.fail("native_client_controlled_drain_unconfirmed", dict(pid=client.proc.pid))
                diag.stop(client.proc, "loadgen-bounded-original-instance-stop")
            except Exception as exc:
                diag.fail("native_client_original_instance_stop_unconfirmed", str(exc))
        unsafe_client = client is not None and client.proc.poll() is None
        if unsafe_client:
            summary["stack_close"] = dict(all_original_instances_exited=False, cleanup_blocked=True,
                reason="live client after bounded original-instance stop; dependent services retained")
            diag.event("NEEDS_MAIN_COORDINATION", pid=client.proc.pid, cleanup_forbidden=True,
                       new_measurements_forbidden=True)
        else:
            try:
                summary["stack_close"] = stack.stop()
            except Exception as exc:
                diag.fail("native_stack_close_failed", dict(type=type(exc).__name__, reason=str(exc)))
        capture_done.set()
        if capture_thread:
            capture_thread.join(3)
            if capture_thread.is_alive():
                diag.fail("native_capture_reader_exit_unconfirmed", {})
        if stack.native_proxy is not None and (capture_thread is None or not capture_thread.is_alive()):
            try:
                tail_deadline = time.monotonic()+5
                while True:
                    if time.monotonic() >= tail_deadline:
                        raise TimeoutError("native observation final tail upper bound")
                    remaining = stack.poll_native()
                    capture_count += remaining
                    if not remaining:
                        break
            except Exception as exc:
                diag.fail("native_final_observation_drain_failed", dict(type=type(exc).__name__, reason=str(exc)))
        summary["native_observations_dequeued"] = capture_count
        try:
            diag.assert_cleanup_safe()
        except Exception as exc:
            diag.fail("native_original_identity_close_unconfirmed", str(exc))
        try:
            diag.sample("before_source_audit", full=True)
            estimate = plan["estimates"]["audit"]
            if diag.maximum+estimate+plan["finish_reserve_bytes"] >= plan["early_stop_bytes"]:
                raise RuntimeError("source audit estimate and finish reserve exceed early-stop budget")
            if unsafe_client:
                raise RuntimeError("source/native watermarks unclosed; source audit cannot pass")
            summary["source_audit"] = audit_face(plan, out, stack_receipt=summary.get("stack_close"))
            if summary["source_audit"].get("evidence_valid") is not True:
                diag.fail("native_source_audit_failed", summary["source_audit"].get("error", "source evidence invalid"))
        except Exception as exc:
            summary["source_audit"] = dict(valid=False, error=dict(type=type(exc).__name__, reason=str(exc)))
            diag.fail("native_source_audit_failed", summary["source_audit"]["error"])
        finally:
            diag.finished.set()
            if diag.monitor:
                diag.monitor.join(10)
                if diag.monitor.is_alive():
                    diag.fail("native_resource_monitor_exit_unconfirmed", {})
            try:
                diag.sample("final", full=True)
            except Exception as exc:
                diag.fail("native_final_resource_sample_failed", str(exc))
            summary.update(first_failure=diag.first_failure, elapsed_seconds=time.monotonic()-started,
                           process_exit_evidence=diag.result["processes"],
                           resources=dict(max_logical_bytes=diag.maximum, max_allocated_bytes=diag.maximum_allocated))
            summary["complete"] = bool(summary["complete"] and not diag.first_failure
                                       and summary["source_audit"].get("evidence_valid") is True)
            try:
                diag.save(out/"summary.json", summary)
                diag.sample("after_final_summary", full=False)
                if diag.first_failure is not None:
                    summary.update(complete=False, first_failure=diag.first_failure,
                                   resources=dict(max_logical_bytes=diag.maximum,
                                                  max_allocated_bytes=diag.maximum_allocated))
                    diag.save(out/"summary.json", summary)
            finally:
                os.environ.clear()
                os.environ.update(old_environment)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    args = parser.parse_args()
    result = run(args.plan)
    print(json.dumps(dict(complete=result["complete"], formal_performance_admission=False,
                          first_failure=result["first_failure"])))
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
