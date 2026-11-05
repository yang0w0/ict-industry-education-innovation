"""Bounded, request-preserving evidence helpers for the runtime diagnosis runner."""
from __future__ import annotations

import collections
import csv
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time

import compact_evidence
import compact_for_report


def trace_contract(path: Path, expected: int, rate: float | None = None) -> dict:
    """Validate the whole replay, without copying bodies or silently truncating it."""
    indices, arrivals, budgets = set(), [], set()
    count = 0
    with path.open(encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                index, arrival = row["i"], row["at_ms"]
                if (not isinstance(index, int) or isinstance(index, bool) or index <= 0
                        or index in indices or not isinstance(arrival, int) or isinstance(arrival, bool)
                        or arrival < 0
                        or (arrivals and arrival < arrivals[-1])):
                    raise ValueError("invalid/duplicate identity or non-monotone arrival")
                if row.get("warmup", False):
                    raise ValueError("measured trace must not contain warmup records")
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"invalid trace record at line {line_number}: {exc}") from exc
            indices.add(index)
            arrivals.append(arrival)
            budgets.add(row.get("max_tokens"))
            count += 1
    if count != expected or not count:
        raise ValueError(f"--count={expected} must equal complete trace records={count}; no truncation")
    if rate is not None and any(abs(at - int(i * 1000 / rate)) > 1 for i, at in enumerate(arrivals)):
        raise ValueError("--rate does not describe the frozen trace arrival schedule")
    return {"valid_records": count, "unique_trace_indices": count,
            "first_at_ms": arrivals[0], "last_at_ms": arrivals[-1],
            "output_budgets": sorted(budgets, key=str), "indices": sorted(indices)}


AUDIT_VERSION = "runtime_identity_v2"


def request_audit(path: Path, expected_indices: list[int], expected_run_id: str | None = None,
                  require_manifest: bool = False, require_response_ids: bool = True) -> dict:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    measured = [r for r in rows if r.get("warmup") != "true"]
    def integer(value, default=-1):
        try:
            return int(value)
        except (ValueError, TypeError):
            return default
    attempts = [integer(r.get("client_attempts")) for r in measured]
    dispatched = [r for r, n in zip(measured, attempts) if n > 0]
    ids = [r.get("request_id", "").strip() for r in measured]
    nonempty_ids = collections.Counter(i for i in ids if i)
    indices = [integer(r.get("trace_index")) for r in measured]
    expected = set(expected_indices)
    manifest_path = Path(str(path)+".manifest.json")
    binding_ok = not require_manifest
    binding = "explicit expected_run_id" if expected_run_id else "single CSV run_id (no manifest)"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        manifest_run = manifest.get("run_id")
        binding_ok = (isinstance(manifest_run, str) and bool(manifest_run.strip())
            and set(manifest.get("measured_trace_ids") or []) == expected
            and len(manifest.get("measured_trace_ids") or []) == len(expected_indices)
            and (not expected_run_id or expected_run_id == manifest_run))
        expected_run_id = manifest_run
        binding = "manifest run_id bound to frozen measured trace indices"
    run_ids = {r.get("run_id", "").strip() for r in measured}
    if expected_run_id is None and len(run_ids) == 1:
        expected_run_id = next(iter(run_ids))
    local_keys = [(r.get("run_id", "").strip(), i) for r, i in zip(measured, indices)]
    expected_keys = {(expected_run_id, i) for i in expected_indices}
    terminal = {"completed", "failed", "cancelled", "canceled", "request_timeout", "run_cancelled"}
    # An HTTP error is still a terminal request, never a missing offered sample.
    ended = [r for r in dispatched if r.get("request_state") in terminal
             and r.get("in_flight") != "true"]
    success = [r for r in dispatched if r.get("status_code") == "200"
               and r.get("request_state") == "completed" and r.get("response_complete") == "true"
               and r.get("output_units_valid") != "false"]
    local = dict(planned_requests=len(expected_indices), csv_rows=len(measured), dispatched=len(dispatched),
        terminal_requests=len(ended), unique_local_identities=len(set(local_keys)),
        expected_run_id=expected_run_id, manifest_binding=binding, manifest_binding_ok=binding_ok,
        invalid_run_id_rows=sum(not r.get("run_id", "").strip() for r in measured),
        invalid_trace_index_rows=sum(i <= 0 for i in indices),
        invalid_phase_markers=sum(r.get("warmup") not in ("true", "false") for r in rows),
        warmup_rows_excluded=len(rows)-len(measured), duplicate_local_rows=len(local_keys)-len(set(local_keys)),
        missing_local_identities=len(expected_keys-set(local_keys)), unexpected_local_identities=len(set(local_keys)-expected_keys),
        missing_trace_indices=sorted(expected-set(indices)), unexpected_trace_indices=sorted(set(indices)-expected),
        total_client_attempts=sum(max(n, 0) for n in attempts), multi_attempt_rows=sum(n > 1 for n in attempts),
        attempt_contract="one http.Client.Do per logical request; transport sends/backend attempts remain unknown")
    local["ok"] = (binding_ok and bool(expected_run_id) and not local["invalid_phase_markers"]
        and all(n == 1 for n in attempts) and len(measured) == len(dispatched) == len(ended) == len(expected_indices)
        and len(set(local_keys)) == len(local_keys) and set(local_keys) == expected_keys)
    with_http = [r for r in measured if 100 <= integer(r.get("status_code")) <= 599]
    no_http = [r for r in measured if integer(r.get("status_code")) == 0]
    response = dict(http_response_rows=len(with_http), no_http_response_rows=len(no_http),
        nonempty_response_id_rows=sum(bool(i) for i in ids), unique_nonempty_response_ids=len(nonempty_ids),
        missing_response_id_rows=sum(not i for i in ids),
        http_missing_response_id_rows=sum(not r.get("request_id", "").strip() for r in with_http),
        no_http_missing_response_id_rows=sum(not r.get("request_id", "").strip() for r in no_http),
        duplicate_nonempty_response_id_rows=sum(n-1 for n in nonempty_ids.values()),
        no_http_with_response_id_rows=sum(bool(r.get("request_id", "").strip()) for r in no_http),
        no_http_completed_rows=sum(r.get("request_state") == "completed" for r in no_http),
        invalid_http_status_rows=len(measured)-len(with_http)-len(no_http))
    response["required_on_http"] = require_response_ids
    response["ok"] = (not require_response_ids or not response["http_missing_response_id_rows"]) and not any(response[k] for k in (
        "duplicate_nonempty_response_id_rows", "no_http_with_response_id_rows", "no_http_completed_rows", "invalid_http_status_rows"))
    from diagnose_gateway_runtime import classify_transport_error
    success_objects = {id(r) for r in success}
    performance = dict(successful_complete=len(success), failed_requests=len(measured)-len(success),
        error_rate=(len(measured)-len(success))/len(measured) if measured else None,
        transport_errors=dict(collections.Counter(classify_transport_error(r.get("error", "")) for r in no_http)),
        http_503_rows=sum(r.get("status_code") == "503" for r in measured),
        client_deadline_rows=sum(r.get("request_state") == "request_timeout" for r in measured),
        http_200_incomplete_rows=sum(r.get("status_code") == "200" and id(r) not in success_objects for r in measured))
    performance["zero_failure_pass"] = len(success) == len(expected_indices) and local["ok"]
    result = dict(planned_requests=len(expected_indices), actual_csv_rows=len(measured),
                  actual_dispatched=len(dispatched), terminal_requests=len(ended),
                  successful_complete=len(success), unique_request_ids=len(nonempty_ids),
                  unique_trace_indices=len(set(indices)), missing_trace_indices=sorted(expected-set(indices)),
                  unexpected_trace_indices=sorted(set(indices)-expected),
                  response_complete_rows=sum(r.get("response_complete") == "true" for r in dispatched))
    result.update(contract_version=AUDIT_VERSION, local=local, response_ids=response, performance=performance)
    result["identity_complete"] = local["ok"]  # Compatibility alias; callers gate A/B explicitly.
    result["auditable"] = local["ok"] and response["ok"]
    result["all_successful"] = result["auditable"] and performance["zero_failure_pass"]
    return result


def pair_log_audit(rows, gateway, mocks, warm_ids=(), isolated_trace_scope=False):
    """Response-ID joins first; optional trace joins only inside an isolated measured scope."""
    rows = [r for r in rows if r.get("warmup") != "true"]
    warm_ids = set(warm_ids)
    gateway = [r for r in gateway if r.get("request_id") not in warm_ids and "status" in r]
    by_id, by_trace, mock_ids = collections.defaultdict(list), collections.defaultdict(list), collections.Counter()
    for record in gateway:
        if record.get("request_id"):
            by_id[record["request_id"]].append(record)
        if record.get("trace_index") is not None:
            by_trace[str(record["trace_index"])].append(record)
    for record in mocks:
        if record.get("request_id") not in warm_ids and record.get("event") == "mock_request_stages":
            mock_ids[record.get("request_id")] += 1
    counts = collections.Counter()
    unmatched = []
    for row in rows:
        response_id = row.get("request_id") or ""
        candidates = by_id.get(response_id, []) if response_id else []
        via = "response_id"
        if not response_id and isolated_trace_scope:
            candidates = by_trace.get(str(row.get("trace_index")), [])
            via = "isolated_trace_index"
        matched = candidates[0] if len(candidates) == 1 else None
        if len(candidates) > 1:
            counts["ambiguous_gateway_rows"] += 1
        has_http = row.get("status_code") not in (None, "", "0")
        complete = (row.get("status_code") == "200" and row.get("request_state") == "completed"
                    and row.get("response_complete") == "true")
        if matched:
            counts["gateway_paired"] += 1
            counts["gateway_by_"+via] += 1
            if not has_http:
                counts["status0_with_gateway_evidence"] += 1
            n = mock_ids[matched.get("request_id")]
            if n:
                counts["mock_paired"] += 1
                counts["mock_records_paired"] += n
            elif complete:
                counts["mock_missing_complete_success"] += 1
        else:
            unmatched.append({"run_id": row.get("run_id"), "trace_index": row.get("trace_index"),
                              "status": row.get("status_code"), "reason": "missing_or_ambiguous_gateway_evidence"})
            if has_http:
                counts["gateway_missing_http_response"] += 1
            else:
                counts["status0_gateway_unobserved"] += 1
            if complete:
                counts["mock_missing_complete_success"] += 1
    result = dict(counts)
    result["ok"] = not any(counts[k] for k in ("gateway_missing_http_response",
        "mock_missing_complete_success", "ambiguous_gateway_rows"))
    result["unmatched"] = unmatched
    result["status0_rule"] = "server receipt is unknown without pairing; neither presence nor absence is required"
    return result


def read_command(cmd: list[str], timeout: float = 12) -> dict:
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
        def decode(raw):
            try:
                return raw.decode("utf-8").strip()
            except UnicodeDecodeError:
                return raw.decode("mbcs" if os.name == "nt" else "utf-8", "replace").strip()
        return dict(returncode=proc.returncode, stdout=decode(proc.stdout), stderr=decode(proc.stderr))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"unavailable": type(exc).__name__, "detail": str(exc)}


def tcp_snapshot(gateway_port: int | None = None) -> dict:
    result = read_command(["netstat", "-an", "-p", "tcp"], timeout=6)
    if result.get("returncode") != 0:
        return {"unavailable": result}
    states, local = collections.Counter(), collections.Counter()
    for line in result["stdout"].splitlines():
        fields = line.split()
        if len(fields) >= 4 and fields[0].upper() == "TCP":
            states[fields[-1]] += 1
            if gateway_port and fields[1].endswith(f":{gateway_port}"):
                local[fields[-1]] += 1
    return {"utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "system_states": dict(states), "gateway_local_states": dict(local)}


def host_environment() -> dict:
    script = ("$o=Get-CimInstance Win32_OperatingSystem; "
              "$p=Get-CimInstance Win32_Processor; "
              "[pscustomobject]@{os=$o.Caption;version=$o.Version;build=$o.BuildNumber;"
              "logical_processors=($p|Measure-Object NumberOfLogicalProcessors -Sum).Sum;"
              "free_memory_kib=$o.FreePhysicalMemory;total_memory_kib=$o.TotalVisibleMemorySize;"
              "service_processes=@(Get-Process -ErrorAction SilentlyContinue|Where-Object "
              "{$_.ProcessName -match '^(gateway|mock|loadgen)$'}|Select-Object Id,ProcessName)}"
              "|ConvertTo-Json -Depth 4 -Compress")
    ps = shutil.which("pwsh") or shutil.which("powershell")
    return dict(os_and_resources=read_command([ps, "-NoProfile", "-Command", script]) if ps
                else {"unavailable": "PowerShell not found"},
                logical_processors_python=os.cpu_count(),
                dynamic_ports_ipv4=read_command(["netsh", "int", "ipv4", "show", "dynamicport", "tcp"]),
                dynamic_ports_ipv6=read_command(["netsh", "int", "ipv6", "show", "dynamicport", "tcp"]),
                tcp=tcp_snapshot())


def directory_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def compact_line(raw: bytes, counts, on_gateway=None) -> str:
    """Identical transformation for a live pipe and a closed direct-output file."""
    counts["input_lines"] += 1
    counts["input_bytes"] += len(raw)
    if not raw.endswith(b"\n"):
        counts["partial_lines"] += 1
    line = raw.decode("utf-8", "replace").strip()
    try:
        record = json.loads(line[line.index("{"):])
    except (ValueError, TypeError):
        record = None
        if "{" in line:
            counts["invalid_json_lines"] += 1
    if isinstance(record, dict) and record.get("msg") == "request":
        small = {k: record[k] for k in compact_for_report.KEEP
                 if k in record and k not in ("route_explain", "client_ip")}
        for key in compact_for_report.NESTED_KEEP:
            if isinstance(record.get(key), dict):
                small[key] = record[key]
        small["access_log_bytes"] = len(raw)
        counts["request_rows"] += 1
        if on_gateway:
            on_gateway(small)
    elif isinstance(record, dict) and record.get("event") == "mock_request_stages":
        small = {k: record[k] for k in compact_evidence.MOCK_KEEP if k in record}
        counts["mock_stage_rows"] += 1
    else:
        small = {k: record[k] for k in ("ts", "level", "msg", "event", "status", "code")
                 if k in record} if isinstance(record, dict) else {"non_json_bytes": len(raw)}
    counts["output_lines"] += 1
    return json.dumps(small, ensure_ascii=False, separators=(",", ":")) + "\n"


class CompactProcess:
    """Drain unchanged process stdout into a compact sink; this is an explicit IO variable."""
    def __init__(self, cmd: list[str], path: Path, env: dict, cwd: Path,
                 kind: str, on_gateway=None):
        self.counts = collections.Counter()
        self.error = None
        self.path = path
        self.kind = kind
        self.on_gateway = on_gateway
        self.cpu_seconds = 0.0
        self.proc = subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **env}, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        self.thread = threading.Thread(target=self._drain, daemon=True)
        self.thread.start()

    def _drain(self):
        cpu_start = time.thread_time()
        try:
            with self.path.open("w", encoding="utf-8", newline="\n") as out:
                for raw in iter(self.proc.stdout.readline, b""):
                    out.write(compact_line(raw, self.counts, self.on_gateway))
                    out.flush()
                    self.cpu_seconds = time.thread_time()-cpu_start
        except Exception as exc:
            self.error = repr(exc)
        finally:
            self.cpu_seconds = time.thread_time()-cpu_start
            self.proc.stdout.close()

    def finish(self):
        if self.proc.poll() is None:
            raise RuntimeError("cannot finish output before the producer exits")
        self.thread.join(timeout=15)
        if (self.thread.is_alive() or self.error or self.counts["partial_lines"]
                or self.counts["invalid_json_lines"]):
            raise RuntimeError(f"compact sink incomplete: {self.path.name}: {self.error}")
        return {**dict(self.counts), "receiver_cpu_seconds": self.cpu_seconds,
                "retained_bytes": self.path.stat().st_size, "mode": "pipe", "drained": True,
                "receiver_thread_id": self.thread.native_id, "receiver_error": self.error}


class DirectProcess:
    """Historical direct redirection. Never inspect the file while its producer is alive."""
    def __init__(self, cmd, path, env, cwd, kind="gateway", on_compaction_peak=None):
        self.path, self.kind = path, kind
        self.cpu_seconds = 0.0  # No live receiver thread exists in this arm.
        self.error = None
        self.on_compaction_peak = on_compaction_peak
        self.handle = path.open("wb")
        try:
            self.proc = subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **env}, stdout=self.handle,
                stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        except BaseException:
            self.handle.close()
            raise

    def finish(self):
        if self.proc.poll() is None:
            raise RuntimeError("direct producer must exit before closing/reading its output")
        self.handle.close()
        counts = collections.Counter()
        compact = self.path.with_suffix(".compact-writing")
        cpu_start = time.process_time()
        with self.path.open("rb") as source, compact.open("w", encoding="utf-8", newline="\n") as target:
            for raw in source:
                target.write(compact_line(raw, counts))
        if self.on_compaction_peak:
            self.on_compaction_peak()
        compact.replace(self.path)
        result = {**dict(counts), "retained_bytes": self.path.stat().st_size, "mode": "direct",
                  "drained": True, "receiver_cpu_seconds": 0.0,
                  "post_measurement_compaction_cpu_seconds": time.process_time()-cpu_start,
                  "parent_output_handle_closed": self.handle.closed}
        if counts["partial_lines"] or counts["invalid_json_lines"]:
            self.error = "partial or malformed direct output"
            raise RuntimeError(self.error)
        return result
