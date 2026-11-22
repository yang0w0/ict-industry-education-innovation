"""Read native AIPerf HTTP traces and Gateway access records; no networking."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path


HEADERS = {"x-request-id", "x-cache-status", "x-cache-layer", "x-cache-outcome",
           "x-singleflight-delivery-mode", "x-backend-id", "x-semantic-query-ms"}


def json_lines(path):
    from evidence_io import open_text
    with open_text(path) as stream:
        for number, line in enumerate(stream, 1):
            if line.strip():
                yield number, json.loads(line)


def trace_index(batch):
    path = batch / "artifacts/profile_export.jsonl"
    clients, sessions, counts = {}, {}, Counter()
    if not path.is_file() and not path.with_name(path.name + '.gz').is_file():
        return {"clients": clients, "sessions": sessions, "counts": {}, "available": False}
    for number, record in json_lines(path):
        meta = record.get("metadata", {})
        if meta.get("benchmark_phase", "profiling") != "profiling":
            continue
        counts["records"] += 1
        trace = record.get("trace_data") or {}
        headers = {str(key).lower(): value for key, value in (trace.get("response_headers") or {}).items()
                   if str(key).lower() in HEADERS}
        counts["with_trace_data"] += bool(trace)
        counts["with_response_headers"] += bool(trace.get("response_headers"))
        counts["with_gateway_response_id"] += bool(headers.get("x-request-id"))
        client, session = meta.get("x_request_id"), meta.get("conversation_id")
        item = {"line": number, "client_id": client, "session_id": session, "headers": headers,
                "status": trace.get("response_status_code"), "error": record.get("error"),
                "native_metrics": {key: value.get("value") for key, value in record.get("metrics", {}).items()}}
        if client:
            counts["duplicate_client_ids"] += client in clients
            clients[client] = item
        if session:
            counts["duplicate_session_ids"] += session in sessions
            sessions[session] = item
    return {"clients": clients, "sessions": sessions, "counts": dict(counts), "available": True}


def match_trace(meta, index):
    client, session = meta.get("x_request_id"), meta.get("conversation_id")
    if client in index["clients"]:
        return index["clients"][client], "client_id"
    if session in index["sessions"]:
        return index["sessions"][session], "session_id_fallback"
    return {}, "unmatched"


def access_index(batch, expected_ids):
    path = batch / "native/gateway.stdout.log"
    if not path.is_file() and path.with_suffix(path.suffix + '.gz').is_file():
        path = path.with_suffix(path.suffix + '.gz')
    records, counts = {}, Counter()
    if not path.is_file():
        return {"records": records, "counts": {}, "available": False}
    import gzip
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt', encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            try:
                item = json.loads(line)
            except ValueError:
                counts["non_json_lines"] += 1
                continue
            if item.get("msg") != "request":
                continue
            identity = item.get("request_id")
            if identity not in expected_ids:
                counts["unselected_access_records"] += 1
                continue
            counts["matched_records"] += 1
            counts["duplicate_ids"] += identity in records
            records[identity] = {"line": number, **{key: item.get(key) for key in
                ("request_id", "status", "cache_status", "cache_layer", "cache_outcome",
                 "delivery_mode", "semantic_reason", "delivery_complete")}}
    return {"records": records, "counts": dict(counts), "available": True}


def mock_index(batch, priming_requests=4):
    path = batch / "native/mock.stderr.log"
    if not path.is_file() and path.with_suffix(path.suffix + '.gz').is_file():
        path = path.with_suffix(path.suffix + '.gz')
    records, counts, seen = {}, Counter(), 0
    if not path.is_file():
        return {"records": records, "counts": {}, "available": False}
    prime = batch / "native/prime/result.json"
    if prime.is_file():
        priming_requests = json.loads(prime.read_text(encoding="utf-8-sig")).get("source_requests", priming_requests)
    import gzip
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt', encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            offset = line.find("{")
            if offset < 0:
                continue
            try:
                item = json.loads(line[offset:])
            except ValueError:
                counts["non_json_lines"] += 1
                continue
            if item.get("event") != "mock_request_stages":
                continue
            seen += 1
            if seen <= priming_requests:
                continue
            counts[str(item.get("status"))] += 1
            identity = item.get("request_id")
            if not identity:
                counts["missing_request_id"] += 1
                continue
            counts["duplicate_request_ids"] += identity in records
            records[identity] = {"line": number, **{key: item.get(key) for key in
                ("status", "output_work_units", "decode_wall_ms", "queue_rule_ms",
                 "queue_wall_ms", "prefill_wall_ms", "first_content_elapsed_ms", "max_queue_delay_ms")}}
    return {"records": records, "counts": dict(counts), "available": True}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    args = parser.parse_args()
    index = trace_index(args.batch)
    samples = [{key: value for key, value in item.items() if key != "native_metrics"}
               for item in list(index["clients"].values())[:4]]
    print(json.dumps({"available": index["available"], "counts": index["counts"], "samples": samples}, ensure_ascii=False))
