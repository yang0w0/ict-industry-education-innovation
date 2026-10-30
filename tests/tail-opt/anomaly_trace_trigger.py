"""Client-event trigger and short runtime-trace capture.

This module is the **forensic bridge** between the client's real-time event
stream and the gateway's `/debug/pprof/trace` endpoint.

Two hard rules shape the design:

1. **A trace request cannot retroactively capture anything.**  A trace started
   after a connection refusal is evidence of the *aftermath*, not of the refusal
   instant.  The trigger therefore records, for every event, the wall-clock
   times of: the event, the moment the trigger observed it, the moment the
   trace request was sent, the moment response headers arrived, and the moment
   the download completed.  Coverage is then judged by comparing the trace's
   own recorded interval with the anomaly interval.

2. **"the endpoint returned 200" is not evidence.**  A trace file is only
   usable if it is non-empty, not truncated by the download cap, and its
   recorded interval can be read back.  Every one of those checks is recorded.

The trace is fetched over a **dedicated HTTP connection** so that it never
competes with, or is serialised behind, the measured load.
"""
from __future__ import annotations

import datetime
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time

# Trigger event classes.  A connection refusal is registered on its own and
# is never folded into the generic transport-failure bucket.
TRIGGER_REFUSED = "connection_refused"
TRIGGER_TRANSPORT = "transport_error"
TRIGGER_LONG_WAIT = "long_wait_candidate"

# Transport classes that are *not* a refusal.  They are registered separately
# and must not be reported as refusals.
NON_REFUSAL_TRANSPORT_CLASSES = {
    "connection_reset", "eof", "dial_timeout", "read_timeout",
    "broken_pipe", "connection_closed", "unknown", "empty_error",
}


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def classify_trigger(event: dict) -> tuple[str, str]:
    """Map one diagnostic event to (trigger_kind, reason).

    Returns an empty trigger kind for events that must not trigger anything.
    """
    kind = event.get("event")
    if kind == TRIGGER_LONG_WAIT:
        return TRIGGER_LONG_WAIT, "request written but no first byte within the registered threshold"
    if kind == "transport_error":
        cls = event.get("class") or "unknown"
        if cls == "connection_refused":
            return TRIGGER_REFUSED, "explicit connection refusal"
        return TRIGGER_TRANSPORT, f"transport failure of class {cls}"
    return "", ""


def capture_trace_streaming(port: int, admin_key: str, seconds: float, out: Path,
                            bytes_limit: int, host: str = "127.0.0.1") -> dict:
    """Fetch one short runtime trace over a dedicated connection.

    The body is streamed to disk with a hard byte cap.  A file that hits the
    cap is explicitly marked ``truncated`` and is **not** a valid trace.
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    record: dict = {
        "endpoint": f"/debug/pprof/trace?seconds={seconds}",
        "requested_seconds": seconds,
        "bytes_limit": bytes_limit,
        "requested_unix": time.time(),
        "requested_utc": utc_now(),
    }
    connection = None
    try:
        connection = http.client.HTTPConnection(host, port, timeout=seconds + 60)
        connection.request("GET", record["endpoint"],
                           headers={"Authorization": "Bearer " + admin_key})
        response = connection.getresponse()
        record["headers_unix"] = time.time()
        record["status"] = response.status
        record["content_type"] = response.getheader("Content-Type")
        record["observation_delay_headers_ms"] = round(
            (record["headers_unix"] - record["requested_unix"]) * 1000, 3)
        if response.status != 200:
            body = response.read(4096)
            record["error"] = "non-200 response: " + body.decode("utf-8", "replace")[:400]
            record["valid"] = False
            return record
        written = 0
        truncated = False
        with out.open("wb") as handle:
            while True:
                chunk = response.read(1 << 16)
                if not chunk:
                    break
                if written + len(chunk) > bytes_limit:
                    handle.write(chunk[: bytes_limit - written])
                    written = bytes_limit
                    truncated = True
                    break
                handle.write(chunk)
                written += len(chunk)
        record["download_completed_unix"] = time.time()
        record["bytes"] = written
        record["truncated"] = truncated
        record["wall_seconds"] = round(record["download_completed_unix"] - record["requested_unix"], 3)
        if truncated:
            record["valid"] = False
            record["error"] = f"download exceeded the {bytes_limit} byte cap; not a valid trace"
            return record
        if written == 0:
            record["valid"] = False
            record["error"] = "empty trace body"
            return record
        record["sha256"] = sha256_file(out)
        record["valid"] = True
        return record
    except Exception as exc:  # noqa: BLE001 - every failure mode must be recorded
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["valid"] = False
        return record
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass


TRACE_SYNC_RE = re.compile(rb"Sync Time=(\d+) N=1 Trace=(\d+) Mono=(\d+) Wall=(\S+)")
TRACE_TIME_RE = re.compile(rb"\bTime=(\d+)")


def trace_recorded_interval(trace: Path, go_binary: str | None = None,
                            byte_budget: int = 256 << 20) -> dict:
    """Read the recorded interval back out of a Go runtime trace.

    ``go tool trace -d=parsed`` expands the whole trace into text, which must
    never be materialised for a real capture.  The expansion is therefore
    streamed and only the timestamp extremes and the start clock are kept.

    The trace's own start record (``Sync ... N=1``) carries three clocks:
    the trace's internal time base, the monotonic reading and the **wall
    clock** at the moment recording started.  The last recorded event gives
    the end of the recording.  Together they define the interval that the
    trace can possibly describe.

    A trace whose interval cannot be read back is **not** treated as covering
    anything.
    """
    go = go_binary or os.environ.get("MAAS_GATEWAY_GO_BIN") or "go"
    result: dict = {"source": "go tool trace -d=parsed"}
    try:
        proc = subprocess.Popen([go, "tool", "trace", "-d=parsed", str(trace)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as exc:
        result["error"] = f"cannot run go tool trace: {exc}"
        return result
    start_trace = start_mono = None
    start_wall = None
    max_time = 0
    consumed = 0
    tail = b""
    truncated = False
    try:
        assert proc.stdout is not None
        while True:
            chunk = proc.stdout.read(1 << 20)
            if not chunk:
                break
            consumed += len(chunk)
            if consumed > byte_budget:
                truncated = True
                break
            buffer = tail + chunk
            match = TRACE_SYNC_RE.search(buffer)
            if match:
                start_trace = int(match.group(2))
                start_mono = int(match.group(3))
                start_wall = match.group(4).decode("utf-8", "replace")
            for found in TRACE_TIME_RE.finditer(buffer):
                value = int(found.group(1))
                if value > max_time:
                    max_time = value
            # Keep an overlap so a match split across chunks is still found.
            tail = buffer[-256:]
    finally:
        try:
            if proc.stdout:
                proc.stdout.close()
        except Exception:
            pass
        proc.wait(timeout=300)
    result["expanded_bytes"] = consumed
    result["expansion_truncated"] = truncated
    if start_trace is None or max_time <= 0:
        result["error"] = "no trace start record found in the parsed expansion"
        return result
    span = max_time - start_trace
    result["start_trace_ns"] = start_trace
    result["start_mono_ns"] = start_mono
    result["start_wall_clock"] = start_wall
    result["last_event_trace_ns"] = max_time
    result["recorded_span_ns"] = span
    result["recorded_span_ms"] = round(span / 1e6, 3)
    if start_wall:
        try:
            base_wall = datetime.datetime.fromisoformat(start_wall)
        except ValueError:
            base_wall = None
        if base_wall is not None:
            end_wall = base_wall + datetime.timedelta(microseconds=span / 1000)
            result["start_utc"] = base_wall.astimezone(datetime.timezone.utc).isoformat()
            result["end_utc_estimated"] = end_wall.astimezone(datetime.timezone.utc).isoformat()
            result["start_unix"] = base_wall.timestamp()
            result["end_unix_estimated"] = end_wall.timestamp()
    result["ok"] = True
    return result


class EventTrigger:
    """Watch the client's diagnostic event stream and fire one short trace.

    The trigger is deliberately *bounded*: at most ``max_traces`` captures per
    round, one shared by every event that fires it.  Later events are still
    recorded (they define the anomaly episode) but they do not start a new
    capture.
    """

    def __init__(self, events_path: Path, port: int, admin_key: str, seconds: float,
                 out_dir: Path, max_traces: int = 1, bytes_limit: int = 32 << 20,
                 poll_seconds: float = 0.02):
        self.events_path = Path(events_path)
        self.port = port
        self.admin_key = admin_key
        self.seconds = seconds
        self.out_dir = Path(out_dir)
        self.max_traces = max_traces
        self.bytes_limit = bytes_limit
        self.poll_seconds = poll_seconds
        self.events: list[dict] = []
        self.decisions: list[dict] = []
        self.captures: list[dict] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._offset = 0
        self._thread: threading.Thread | None = None
        self._trace_index = 0

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10)

    # -- internals ---------------------------------------------------------
    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._poll()
            except Exception as exc:  # noqa: BLE001 - a watcher failure must be visible
                with self._lock:
                    self.decisions.append({"at_utc": utc_now(), "error": f"{type(exc).__name__}: {exc}"})
            self._stop.wait(self.poll_seconds)

    def _poll(self) -> None:
        if not self.events_path.exists():
            return
        size = self.events_path.stat().st_size
        if size < self._offset:
            # The file was replaced; restart from the beginning.
            self._offset = 0
        if size == self._offset:
            return
        with self.events_path.open("rb") as handle:
            handle.seek(self._offset)
            chunk = handle.read()
            self._offset += len(chunk)
        for line in chunk.decode("utf-8", "replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            self._handle(event)

    def _handle(self, event: dict) -> None:
        kind, reason = classify_trigger(event)
        observed = time.time()
        record = {
            "observed_unix": observed,
            "observed_utc": utc_now(),
            "event": event,
            "trigger_kind": kind,
            "reason": reason,
        }
        with self._lock:
            self.events.append(record)
        if not kind:
            return
        with self._lock:
            already = len(self.captures)
        if already >= self.max_traces:
            record["decision"] = "not_triggered_trace_budget_exhausted"
            record["traces_already_taken"] = already
            with self._lock:
                self.decisions.append(record)
            return
        self._trace_index += 1
        target = self.out_dir / f"runtime-trace-{self._trace_index}.bin"
        capture = capture_trace_streaming(self.port, self.admin_key, self.seconds,
                                          target, self.bytes_limit)
        capture["trigger_event"] = record
        capture["capture_index"] = self._trace_index
        capture["path"] = str(target)
        capture["bytes_on_disk"] = target.stat().st_size if target.exists() else 0
        with self._lock:
            self.captures.append(capture)
        record["decision"] = "trace_captured" if capture.get("valid") else "trace_failed"
        record["capture_index"] = self._trace_index
        record["trace_valid"] = bool(capture.get("valid"))
        record["trace_requested_unix"] = capture.get("requested_unix")
        record["trace_headers_unix"] = capture.get("headers_unix")
        record["trace_download_completed_unix"] = capture.get("download_completed_unix")
        with self._lock:
            self.decisions.append(record)

    # -- reporting ---------------------------------------------------------
    def report(self) -> dict:
        with self._lock:
            events = list(self.events)
            decisions = list(self.decisions)
            captures = list(self.captures)
        refused = [d for d in decisions if d.get("trigger_kind") == TRIGGER_REFUSED]
        transport = [d for d in decisions if d.get("trigger_kind") == TRIGGER_TRANSPORT]
        long_wait = [d for d in decisions if d.get("trigger_kind") == TRIGGER_LONG_WAIT]
        return {
            "events_observed": len(events),
            "trigger_decisions": len(decisions),
            "refused_events": len(refused),
            "other_transport_events": len(transport),
            "long_wait_candidates": len(long_wait),
            "captures": captures,
            "capture_count": len(captures),
            "valid_capture_count": sum(1 for c in captures if c.get("valid")),
            "decisions": decisions,
            "observation_delay_ms": {
                "max": max((d["observed_unix"] - d["event"].get("event_unix_ns", 0) / 1e9
                            for d in decisions), default=None),
            },
        }
