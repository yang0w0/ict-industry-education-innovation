"""Measure a brief injected Qdrant read failure through the local C64 gateway."""

import argparse
from collections import Counter
from contextlib import redirect_stderr
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit

import urllib3
import yaml

from mock_joint_ab import HARNESS, load
from replay import sha256


ISSUE_SECONDS = 30
OUTAGE_START_NS = 8_000_000_000
SINGLE_FAULTS = {6: "close_before_headers", 20: "truncate_response_body", 34: "invalid_json"}


class QdrantRelay(ThreadingHTTPServer):
    request_queue_size = 128

    def __init__(self, qdrant_port, inject, outage_ns):
        super().__init__(("127.0.0.1", 0), RelayHandler)
        self.upstream = f"http://127.0.0.1:{qdrant_port}"
        self.pool = urllib3.PoolManager(num_pools=1, maxsize=20, block=True,
                                        retries=False, timeout=urllib3.Timeout(total=5))
        self.inject = inject
        self.outage_end_ns = OUTAGE_START_NS + outage_ns
        self.armed = False
        self.first_query_ns = None
        self.query_count = 0
        self.samples = []
        self.guard = threading.Lock()

    def query(self, now):
        with self.guard:
            if not self.armed:
                return None
            if self.first_query_ns is None:
                self.first_query_ns = now
            self.query_count += 1
            fault = None
            if self.inject:
                fault = SINGLE_FAULTS.get(self.query_count)
                if OUTAGE_START_NS <= now - self.first_query_ns < self.outage_end_ns:
                    fault = "http_503"
            return {"query_ordinal": self.query_count, "arrived_ns": now, "fault": fault}

    def server_close(self):
        super().server_close()
        self.pool.clear()


class RelayHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        pass

    def relay(self):
        local = self.server
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        is_query = self.command == "POST" and urlsplit(self.path).path.endswith("/points/query")
        event = local.query(time.perf_counter_ns()) if is_query else None
        fault = event["fault"] if event else None
        try:
            if fault == "close_before_headers":
                self.close_connection = True
                return
            if fault == "truncate_response_body":
                self.respond(200, b"{", "application/json", length=64, close=True)
                return
            if fault == "invalid_json":
                self.respond(200, b"{invalid", "application/json", close=True)
                return
            if fault == "http_503":
                self.respond(503, b'{"error":"local fault"}', "application/json", close=True)
                return
            response = local.pool.request(self.command, local.upstream + self.path, body=data or None,
                                          headers={"Content-Type": self.headers.get("Content-Type", "application/json")})
            if event is not None:
                event["upstream_status"] = response.status
            self.respond(response.status, response.data, response.headers.get("Content-Type", "application/json"))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError) as exc:
            if event is not None:
                event["client_closed"] = type(exc).__name__
        finally:
            if event is not None:
                event["returned_ns"] = time.perf_counter_ns()
                with local.guard:
                    local.samples.append(event)

    do_GET = do_POST = do_PUT = do_DELETE = relay

    def respond(self, status, body, kind, *, length=None, close=False):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body) if length is None else length))
        if close:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(body)


def measure_arm(root, label, fixture, reporter, seeds, labels, inject, outage_ns, open_ms):
    folder = root / label
    folder.mkdir()
    (folder / "inputs.jsonl").hardlink_to(root / "inputs.jsonl")
    original_config, original_launch = fixture.gateway_config, fixture.fixture.launch
    relay = None
    thread = None

    def configure(path, backends, gateway, qdrant, service):
        nonlocal relay, thread
        original_config(path, backends, gateway, qdrant, service)
        relay = QdrantRelay(qdrant, inject, outage_ns)
        thread = threading.Thread(target=relay.serve_forever, daemon=True)
        thread.start()
        config = yaml.safe_load(path.read_text("utf-8"))
        groups = {node[1]: f"mock-gpu-{i}" for i, node in enumerate(fixture.NODES)}
        config["routing"]["first_token_joint"].update(cold_gpu_groups=groups, steady_gpu_groups=groups, prefill_cohort=False)
        config["cache"]["l3"]["vector_store"]["address"] = f"http://127.0.0.1:{relay.server_port}"
        if open_ms:
            config["cache"]["l3"].setdefault("breaker", {})["open_ms"] = open_ms
        path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")

    def launch(args, *extra):
        if Path(args[0]).resolve() == fixture.AIPERF.resolve():
            with relay.guard:
                relay.armed = True
        return original_launch(args, *extra)

    fixture.gateway_config, fixture.fixture.launch = configure, launch
    try:
        with (folder / "fixture-stderr.txt").open("x", encoding="utf-8") as stderr:
            with redirect_stderr(stderr):
                fixture.run_face(folder, "gateway", 20_000, seeds, ISSUE_SECONDS)
    finally:
        fixture.gateway_config, fixture.fixture.launch = original_config, original_launch
        if relay is not None:
            relay.shutdown()
            relay.server_close()
            thread.join()
            samples = sorted(relay.samples, key=lambda item: item["query_ordinal"])
            fixture.fixture.record_rows(folder / "relay-queries.jsonl", samples)
    rows, native_status = reporter.measure_face(folder / "gateway", labels, None, ISSUE_SECONDS)
    if relay.query_count != len(samples):
        raise ValueError("Relay query records are incomplete")
    events = reporter.access_log(folder / "gateway/gateway.log")
    codes, gates = Counter(), Counter()
    for row in rows.values():
        event = events[row["request"]["request_id"]]
        for stage in event.get("l3_diagnostic", {}).get("stages", []):
            if stage["stage"] == "qdrant" and stage.get("query_failure"):
                failure = stage["query_failure"]
                codes[f"{failure['stage']}/{failure['kind']}"] += 1
            if stage["stage"] == "normal_admission" and not stage["accepted"]:
                gates[(stage.get("admission") or {}).get("subgate") or "unknown"] += 1
    injected = Counter(event["fault"] for event in samples if event["fault"])
    outage_end = relay.first_query_ns + relay.outage_end_ns
    recovered = [event for event in samples if event["arrived_ns"] >= outage_end
                 and event.get("upstream_status") == 200 and "client_closed" not in event]
    first_arrival = min((event["arrived_ns"] for event in recovered), default=None)
    first_response = min((event["returned_ns"] for event in recovered), default=None)
    delay = (first_arrival - outage_end) / 1e6 if first_arrival is not None else None
    recovered_batch = sum(first_arrival <= event["arrived_ns"] < first_response for event in samples) if recovered else 0
    if inject and (not all(injected[item] for item in (*SINGLE_FAULTS.values(), "http_503")) or not gates["breaker_open"]):
        raise ValueError("Failed to exercise the intended injected faults and breaker")
    stats = {"native": native_status, "all": reporter.summarize(list(rows.values())), "configured_open_ms": open_ms or 3000,
             "injected": dict(injected), "classified_query_errors": dict(codes), "rejections": dict(gates),
             "measurement_queries": len(samples), "first_successful_read_after_outage_end_ms": delay,
             "queries_arrived_before_first_recovery_reply": recovered_batch}
    fixture.fixture.write_json(folder / "summary.json", stats)
    return stats, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--outage-seconds", type=int, default=1)
    parser.add_argument("--breaker-open-ms", type=int, nargs="+", help="Run fault windows with explicit cooldowns")
    args = parser.parse_args()
    if not 0 < args.outage_seconds < ISSUE_SECONDS - 12 or any(ms <= 0 for ms in args.breaker_open_ms or []):
        parser.error("Require positive cooldowns and leave room for recovery inside the measurement window")
    if args.breaker_open_ms and len(set(args.breaker_open_ms)) != len(args.breaker_open_ms):
        parser.error("Use distinct cooldowns")
    root = args.out.resolve()
    root.mkdir()
    fixture = load("run", HARNESS / "run.py")
    reporter = load("qdrant_fault_reporter", HARNESS / "report.py")
    fixture.fixture.GATEWAY = args.gateway.resolve(strict=True)
    seeds = fixture.staged_inputs(root, 20_000)
    labels = list(reporter.json_rows(root / "labels.jsonl"))
    stats, rows = {}, {}
    plan = [("control", False, None), ("fault", True, None)]
    if args.breaker_open_ms:
        plan = [(f"open-{ms}", True, ms) for ms in args.breaker_open_ms]
    for label, inject, ms in plan:
        stats[label], rows[label] = measure_arm(root, label, fixture, reporter, seeds, labels, inject,
                                               args.outage_seconds * 1_000_000_000, ms)
    left = next(iter(rows.values()))
    common = sorted(set.intersection(*(set(data) for data in rows.values())))
    if any(left[k]["request"]["payload_sha256"] != data[k]["request"]["payload_sha256"] for data in rows.values() for k in common):
        raise ValueError("Pair does not contain the same input identities")
    summary = {"scope": "local injection, four Mock origins and 30-second C64 AIPerf windows",
               "gateway_sha256": sha256(fixture.fixture.GATEWAY), "input_sha256": sha256(root / "inputs.jsonl"),
               "injected_outage_seconds": args.outage_seconds,
               "relay_listen_backlog": QdrantRelay.request_queue_size,
               "relay_source_sha256": sha256(Path(__file__)), "arms": stats,
               "common": {label: reporter.summarize([data[k] for k in common]) for label, data in rows.items()}}
    fixture.fixture.write_json(root / "summary.json", summary)
    print(root / "summary.json")


if __name__ == "__main__":
    main()
