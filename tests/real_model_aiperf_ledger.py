#!/usr/bin/env python3
"""Reconcile an already sealed AIPerf arm into a real-model first-pass ledger."""
from __future__ import annotations

import argparse
import hashlib
import json
import tarfile
from pathlib import Path, PurePosixPath

from real_model_pair_gate import (
    INPUT_HASHES,
    METRICS,
    PLAN_SCHEMA,
    PROTOCOL,
    parse_json,
    pinned_bytes,
    require,
)


def json_bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def stream_observation(raw):
    start = raw.get("start_perf_ns")
    text = []
    visible_times = []
    finish_reasons = []
    output_tokens = None
    done = False
    for frame in raw.get("responses") or ():
        observed = frame["perf_ns"]
        for packet in frame["packets"]:
            if done:
                return None
            if packet["value"] == "[DONE]":
                done = True
                continue
            try:
                body = parse_json(packet["value"], parse_float=float)
            except (TypeError, ValueError):
                return None
            if body.get("error") is not None:
                return None
            usage = body.get("usage")
            if usage is not None and not isinstance(usage, dict):
                return None
            if usage and "completion_tokens" in usage:
                count = usage["completion_tokens"]
                if type(count) is not int or count < 0 or output_tokens not in (None, count):
                    return None
                output_tokens = count
            choices = body.get("choices", [])
            if not isinstance(choices, list) or len(choices) > 1:
                return None
            for choice in choices:
                if not isinstance(choice, dict):
                    return None
                delta = choice.get("delta")
                if delta is not None and not isinstance(delta, dict):
                    return None
                content = (delta or {}).get("content")
                if content is not None and not isinstance(content, str):
                    return None
                if content:
                    if (finish_reasons or type(start) is not int or type(observed) is not int
                            or observed < (visible_times[-1] if visible_times else start)):
                        return None
                    text.append(content)
                    visible_times.append(observed)
                finish = choice.get("finish_reason")
                if finish:
                    finish_reasons.append(finish)
    answer = "".join(text).strip()
    if not done or finish_reasons != ["stop"] or not visible_times or not answer:
        return None
    ttft_ms = (visible_times[0] - start) / 1_000_000
    tpot_ms = None
    if output_tokens is not None and output_tokens > 1:
        tpot_ms = (visible_times[-1] - visible_times[0]) / (output_tokens - 1) / 1_000_000
    return answer, output_tokens, ttft_ms, tpot_ms


def profile_rows(lines):
    seen = set()
    for line in lines:
        row = parse_json(line, parse_float=float)
        metadata = row["metadata"]
        if metadata.get("benchmark_phase") != "profiling":
            continue
        request_id = metadata.get("x_request_id")
        require(isinstance(request_id, str) and request_id and request_id not in seen,
                "missing or duplicate native request ID")
        seen.add(request_id)
        yield request_id, row


def reconcile_data(workload, labels):
    require(len(workload) == len(labels) and workload, "frozen input and label counts differ")
    frozen = {}
    for sequence, (request, label) in enumerate(zip(workload, labels, strict=True)):
        session = request["session_id"]
        require(isinstance(session, str) and session and session not in frozen and session == label["session_id"]
                and type(label["sequence"]) is int and label["sequence"] == sequence
                and label["cohort"] in ("NEW", "REPEAT") and isinstance(label["expected"], str),
                f"invalid frozen label at sequence {sequence}")
        frozen[session] = label, json_bytes(request["payload"])
    return frozen


def reconcile_archive(archive, prefix, arm, frozen):
    parts = PurePosixPath(prefix)
    require(parts.parts and not parts.is_absolute() and ".." not in parts.parts and parts.name == arm,
            "invalid archive arm prefix")
    names = {
        str(parts / "receipt.json"),
        *(str(parts / "aiperf" / name) for name in
          ("profile_export.jsonl", "profile_export_raw.jsonl", "profile_export_aiperf.json")),
    }
    found = [m for m in archive.getmembers() if m.name in names]
    require(len(found) == len(names) and {m.name for m in found} == names and all(m.isfile() for m in found),
            "missing, repeated or non-file native archive member")
    with archive.extractfile(str(parts / "receipt.json")) as file:
        receipt = parse_json(file.read(), parse_float=float)
    require(receipt.get("arm") == arm and type(receipt.get("exit_code")) is int and receipt["exit_code"] == 0,
            "native AIPerf run did not succeed")
    with archive.extractfile(str(parts / "aiperf/profile_export_aiperf.json")) as file:
        native = parse_json(file.read(), parse_float=float)
    require(native.get("is_complete") is True, "native export is incomplete")
    with archive.extractfile(str(parts / "aiperf/profile_export.jsonl")) as file:
        processed = dict(profile_rows(file))
    rows = []
    with archive.extractfile(str(parts / "aiperf/profile_export_raw.jsonl")) as file:
        for request_id, raw in profile_rows(file):
            metadata = raw["metadata"]
            session = metadata["conversation_id"]
            matched = processed.pop(request_id, None)
            require(matched is not None and matched["metadata"]["conversation_id"] == session
                    and session in frozen, "native raw, processed or frozen identity mismatch")
            label, expected_payload = frozen[session]
            require(json_bytes(raw.get("payload")) == expected_payload,
                    f"native payload differs at frozen sequence {label['sequence']}")
            trace = matched.get("trace_data") or {}
            headers = {key.lower(): value for key, value in (trace.get("response_headers") or {}).items()}
            for fields in (trace.get("request_headers") or {}, raw.get("request_headers") or {}, headers):
                require(not any(v for k, v in fields.items()
                                if k.lower() in ("authorization", "proxy-authorization", "x-api-key", "cookie", "set-cookie")),
                        "native export contains authentication headers")
            stream = stream_observation(raw)
            success = (stream is not None and raw.get("status") == 200 and trace.get("response_status_code") == 200
                       and not raw.get("error") and not matched.get("error")
                       and not metadata.get("was_cancelled") and not matched["metadata"].get("was_cancelled"))
            status = headers.get("x-cache-status")
            origin = arm == "D" or status in ("MISS", "BYPASS", "DISABLED", "ERROR") and bool(headers.get("x-backend-id"))
            if arm == "G" and success:
                require(origin or status in ("HIT", "MERGED"), "cannot attribute a successful gateway response")
            text, tokens, ttft, tpot = stream if success else (None, None, None, None)
            rows.append({
                "sequence": label["sequence"], "session_id": session, "cohort": label["cohort"],
                "payload_sha256": hashlib.sha256(expected_payload).hexdigest(), "origin": origin,
                "success": success, "exact_integer": success and text == label["expected"],
                "output_tokens": tokens, "ttft_ms": ttft, "tpot_ms": tpot,
            })
    rows.sort(key=lambda row: row["sequence"])
    require(not processed and rows and native.get("request_count", {}).get("avg") == len(rows)
            and all(row["sequence"] == i for i, row in enumerate(rows)), "native first-pass accounting is incomplete")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("plan", "workload", "labels", "archive", "output-dir"):
        parser.add_argument(f"--{arg}", type=Path, required=True)
    for arg in ("plan-sha256", "archive-sha256", "prefix"):
        parser.add_argument(f"--{arg}", required=True)
    parser.add_argument("--arm", choices=("D", "G"), required=True)
    args = parser.parse_args()
    try:
        plan = parse_json(pinned_bytes(args.plan, args.plan_sha256))
        require(plan.get("schema") == PLAN_SCHEMA and plan.get("protocol") == PROTOCOL
                and plan.get("metrics") == METRICS, "invalid frozen 30/20 plan")
        workload = pinned_bytes(args.workload, plan.get("workload_sha256")).splitlines()
        labels = pinned_bytes(args.labels, plan.get("labels_sha256")).splitlines()
        frozen = reconcile_data([parse_json(line, parse_float=float) for line in workload],
                                [parse_json(line, parse_float=float) for line in labels])
        require(args.archive.is_absolute() and args.output_dir.is_absolute(), "absolute archive and output paths required")
        with args.archive.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
            require(digest == args.archive_sha256, "native archive SHA-256 mismatch")
            source.seek(0)
            with tarfile.open(fileobj=source, mode="r:*") as archive:
                rows = reconcile_archive(archive, args.prefix, args.arm, frozen)
        ledger = b"".join(json_bytes(row) + b"\n" for row in rows)
        args.output_dir.mkdir()
        (args.output_dir / "requests.jsonl").write_bytes(ledger)
        receipt = {
            "arm": args.arm, "plan_sha256": args.plan_sha256, **{key: plan[key] for key in INPUT_HASHES},
            "source_archive_sha256": digest, "requests": "requests.jsonl",
            "requests_sha256": hashlib.sha256(ledger).hexdigest(), "raw_audit_passed": True,
        }
        (args.output_dir / "receipt.json").write_bytes(json_bytes(receipt) + b"\n")
        print(json.dumps({"rows": len(rows), "success": sum(row["success"] for row in rows),
                          "exact_integer": sum(row["exact_integer"] for row in rows)}))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, tarfile.TarError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
