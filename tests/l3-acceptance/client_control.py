"""M16 parent-pipe lifecycle for the M14 trace client; no service dependency."""
from __future__ import annotations

import collections
import csv
import json
import os
from pathlib import Path
import subprocess
import threading
import time

REPO = Path(__file__).resolve().parents[2]


def save(path, value):
    with Path(path).open("w", encoding="utf-8") as out:
        json.dump(value, out, ensure_ascii=False, indent=2)


class BudgetAbort:
    """A one-shot handoff: sampling threads never stop services or the client."""
    def __init__(self):
        self.event = threading.Event()
        self.lock = threading.Lock()
        self.trigger = None

    def request(self, reason, sample, *, test_event=False):
        with self.lock:
            if self.trigger is None:
                self.trigger = dict(reason=reason, sample=sample, test_event=test_event,
                                    wall_unix_ns=time.time_ns(), monotonic_ns=time.monotonic_ns(),
                                    clock="runner process", pid=os.getpid())
                self.event.set()


class ControlledRunError(RuntimeError):
    def __init__(self, result):
        self.result = result
        super().__init__(f"controlled client: {result['outcome']}; performance result invalid")


class ControlledClient:
    def __init__(self, command, folder, trace, *, env=None, ack_timeout=2.0,
                 drain_seconds=5.0, finalize_grace=5.0, fallback_timeout=2.0, on_ack=None):
        if min(ack_timeout, drain_seconds, finalize_grace, fallback_timeout) <= 0:
            raise ValueError("all control deadlines must be positive")
        self.folder, self.trace = Path(folder), Path(trace)
        self.ack_timeout, self.drain_seconds = ack_timeout, drain_seconds
        self.finalize_grace, self.fallback_timeout = finalize_grace, fallback_timeout
        self.on_ack = on_ack
        self.cv, self.send_lock = threading.Condition(), threading.Lock()
        self.events, self.errors, self.journal = [], [], []
        self.forced, self.fallback_used = False, False
        self.result = None
        self.folder.mkdir(parents=True, exist_ok=True)
        # Exclusive logs prevent silently replacing a failed run.
        self.log = (self.folder / "client-control.jsonl").open("x", encoding="utf-8")
        try:
            self.journal_path = self.folder / "runner-lifecycle.jsonl"
            self.journal_path.open("x", encoding="utf-8").close()
            self.proc = subprocess.Popen(command, cwd=REPO, env={**os.environ, **(env or {})},
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)
        except BaseException:
            self.log.close()
            raise
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def record(self, event, **data):
        item = dict(event=event, wall_unix_ns=time.time_ns(), monotonic_ns=time.monotonic_ns(),
                    clock="runner process", pid=os.getpid(), **data)
        self.journal.append(item)
        try:
            with self.journal_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps(item) + "\n")
                out.flush()
        except OSError:
            self.errors.append("runner_event_write_failed")
        return item

    def _read(self):
        size = 0
        try:
            for raw in iter(lambda: self.proc.stdout.readline(65537), b""):
                size += len(raw)
                if size > 1048576 or len(raw) > 65536:
                    raise RuntimeError("control output exceeded 1 MiB or line limit")
                text = raw.decode("utf-8", "replace")
                self.log.write(text)
                self.log.flush()
                try:
                    value = json.loads(text)
                except ValueError:
                    continue
                if value.get("control_event"):
                    with self.cv:
                        if value.get("control", {}).get("pid") != self.proc.pid:
                            raise RuntimeError("control PID mismatch")
                        self.events.append(value)
                        self.cv.notify_all()
        except Exception as exc:
            self.errors.append(type(exc).__name__ + ": " + str(exc))
        finally:
            self.proc.stdout.close()
            self.log.close()
            with self.cv:
                self.cv.notify_all()

    def send(self, op, reason):
        with self.send_lock:
            self.proc.stdin.write((json.dumps(dict(op=op, reason=reason)) + "\n").encode())
            self.proc.stdin.flush()

    def await_event(self, name, timeout):
        deadline = time.monotonic() + timeout
        with self.cv:
            while True:
                found = next((e for e in self.events if e["control_event"] == name), None)
                if found:
                    return found
                remaining = deadline - time.monotonic()
                if remaining <= 0 or self.errors or self.proc.poll() is not None:
                    raise RuntimeError(f"missing client {name}")
                self.cv.wait(min(remaining, .02))

    def _fallback(self, reason):
        self.fallback_used = True
        self.errors.append(reason)
        self.record("CONTROL_FALLBACK", reason=reason)
        try:
            if self.proc.poll() is None:
                self.send("cancel", "runner_fallback")
                self.proc.wait(timeout=self.fallback_timeout)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            if self.proc.poll() is None:
                self.forced = True
                self.record("CLIENT_FORCE_KILL", evidence_may_be_missing=True)
                try:
                    self.proc.kill()
                    self.proc.wait(timeout=self.fallback_timeout)
                except (OSError, subprocess.TimeoutExpired):
                    self.errors.append("client_force_kill_unconfirmed")

    def wait(self, abort=None, *, timeout=425.0):
        deadline = time.monotonic() + timeout
        try:
            while self.proc.poll() is None:
                if self.errors:
                    raise RuntimeError("control reader failed")
                if abort and abort.event.is_set():
                    self.record("BUDGET_TRIGGER", trigger=abort.trigger)
                    self.record("STOP_REQUESTED", reason=abort.trigger["reason"])
                    self.send("stop", abort.trigger["reason"])
                    ack = self.await_event("DISPATCH_STOPPED", self.ack_timeout)
                    self.record("STOP_ACKNOWLEDGED", client_ack=ack["control"]["stop_acknowledged"],
                                granted=ack["control"]["granted_at_stop"])
                    if self.on_ack:
                        self.on_ack(ack)
                    self.proc.wait(timeout=self.drain_seconds + self.finalize_grace)
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError("runner client deadline")
                with self.cv:
                    self.cv.wait(min(remaining, .02))
        except Exception as exc:
            self._fallback(str(exc))
        except BaseException:
            self._fallback("runner_interrupted")
        finally:
            if self.proc.poll() is None:
                self._fallback("client_still_running")
            if self.proc.stdin:
                try:
                    self.proc.stdin.close()
                except OSError:
                    self.errors.append("control_input_close_failed")
            self.reader.join(timeout=self.fallback_timeout)
        if self.reader.is_alive():
            self.errors.append("control_reader_not_flushed")
        return self._collect(abort)

    def _collect(self, abort):
        report, rows = {}, []
        try:
            report = json.loads((self.folder / "requests_control.json").read_text(encoding="utf-8"))
            with (self.folder / "requests.csv").open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            planned = [json.loads(x)["i"] for x in self.trace.read_text(encoding="utf-8").splitlines() if x.strip()]
            granted = [r for r in rows if r["dispatch_granted"] == "true"]
            counts = collections.Counter(r["terminal_class"] for r in granted)
            terminal_ids = [int(r["trace_index"]) for r in rows]
            stop = report["stop_acknowledged"]["elapsed_ns"]
            after = sum(int(r["dispatch_granted_elapsed_ns"]) > stop for r in granted)
            finals = [e for e in self.events if e["control_event"] == "FINALIZED"]
            summary = json.loads((self.folder / "requests_summary.json").read_text(encoding="utf-8"))
            live = [json.loads(x) for x in (self.folder / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
            live_ledger = {(x["run_id"], x["trace_index"]): (x["dispatch_granted"], x["terminal_class"]) for x in live}
            csv_ledger = {(x["run_id"], int(x["trace_index"])): (x["dispatch_granted"] == "true", x["terminal_class"]) for x in rows}
            diagnostics = json.loads((self.folder / "diagnostics.jsonl.summary.json").read_text(encoding="utf-8"))
            diagnostic_lines = (self.folder / "diagnostics.jsonl").read_text(encoding="utf-8").splitlines()
            for line in diagnostic_lines:
                json.loads(line)
            runs = {r["run_id"] for r in rows}
            if len(runs) != 1 or not next(iter(runs)):
                raise RuntimeError("missing or inconsistent run identity")
            live_by_id = {(r["run_id"], r["trace_index"]): r for r in live}
            for row in rows:
                if row["dispatch_granted"] not in ("true", "false"):
                    raise RuntimeError("invalid dispatch qualification")
                if row["dispatch_granted"] == "false":
                    if row["terminal_class"] != "not_dispatched" or any(row[k] for k in
                            ("dispatch_granted_at", "dispatch_granted_elapsed_ns", "http_started_at", "terminal_at", "terminal_elapsed_ns")):
                        raise RuntimeError("undispatched identity has a request terminal")
                    continue
                if (not row["terminal_at"] or int(row["terminal_elapsed_ns"]) < int(row["dispatch_granted_elapsed_ns"])
                        or row["terminal_class"] not in ("success", "http_error", "transport_failure", "http_200_incomplete",
                            "cancelled_before_send", "drain_cancelled", "control_cancelled")):
                    raise RuntimeError("invalid request terminal")
                sample = live_by_id[(row["run_id"], int(row["trace_index"]))]
                if (int(sample["status"] or 0) != int(row["status_code"] or 0)
                        or sample["complete"] != (row["response_complete"] == "true")
                        or sample["output_valid"] != (row["output_units_valid"] == "true")):
                    raise RuntimeError("CSV/live response evidence mismatch")
                if row["terminal_class"] == "success" and not (row["status_code"] == "200"
                        and row["response_complete"] == row["output_units_valid"] == "true"
                        and not row["error"] and not sample["failed"]):
                    raise RuntimeError("HTTP 200 success lacks complete valid output")
            if not (sorted(planned) == sorted(terminal_ids) and len(set(terminal_ids)) == len(planned)
                    and report["planned"] == len(planned) == len(rows)
                    and report["granted"] == len(granted) == report["terminal_count"]
                    and report["not_dispatched"] == len(rows)-len(granted)
                    and dict(counts) == report["terminals"] and after == report["granted_after_stop"] == 0
                    and report["accounting_complete"] and report["outputs_flushed"]
                    and report["control_accepted"] and finals and finals[-1]["control"] == report
                    and report["pid"] == self.proc.pid and len(live) == len(rows)
                    and sorted(x["trace_index"] for x in live) == sorted(planned)
                    and live_ledger == csv_ledger and not diagnostics.get("write_error")
                    and diagnostics["write_errors"] == diagnostics["events_dropped"] == 0
                    and diagnostics["events_written"] == len(diagnostic_lines) and diagnostics["closed_unix_ns"] > 0
                    and summary.get("performance_valid") == report["performance_valid"]):
                raise RuntimeError("client accounting/flush/finalization mismatch")
            if report["performance_valid"] != (report["outcome"] == "completed") or (
                    report["outcome"] == "completed" and counts != {"success": len(granted)}):
                raise RuntimeError("aborted, incomplete or failed run marked performance-valid")
            if abort and abort.event.is_set() and report["outcome"] == "completed":
                raise RuntimeError("budget abort reported normal completion")
            expected_code = {"completed": 0, "completed_with_failures": 1, "aborted": 2,
                             "drain_timeout": 3, "control_failed": 4}[report["outcome"]]
            if self.proc.returncode != expected_code:
                raise RuntimeError("client exit code/outcome mismatch")
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
            self.errors.append(str(exc))
        accepted = bool(report.get("control_accepted")) and not self.errors and not self.fallback_used
        self.record("CLIENT_COLLECTED", control_accepted=accepted, returncode=self.proc.returncode)
        accepted = accepted and not self.errors
        self.result = dict(outcome=report.get("outcome", "control_failed") if accepted else "control_failed",
            control_accepted=accepted, performance_valid=accepted and report.get("performance_valid", False),
            client_finished=self.proc.poll() is not None, forced=self.forced, fallback_used=self.fallback_used,
            evidence_may_be_missing=not accepted, child_returncode=self.proc.returncode,
            client_pid=self.proc.pid, runner_pid=os.getpid(),
            errors=self.errors, client=report, journal=self.journal)
        save(self.folder / "runner-result.json", self.result)
        return self.result


def stop_owned_services(services, folder, client_result):
    """Callbacks own only their service; completion is recorded after actual stop."""
    if not client_result.get("client_finished"):
        raise RuntimeError("cannot stop services before client exit")
    path = Path(folder) / "service-lifecycle.jsonl"
    with path.open("a", encoding="utf-8") as out:
        for name, stop in services:
            for event in ("SERVICE_STOP_REQUESTED", "SERVICE_STOPPED"):
                if event == "SERVICE_STOPPED":
                    stop()
                out.write(json.dumps(dict(event=event, service=name, clock="runner process",
                    pid=os.getpid(), wall_unix_ns=time.time_ns(), monotonic_ns=time.monotonic_ns(),
                    client_control_accepted=client_result.get("control_accepted", False))) + "\n")
                out.flush()
