"""Sequential read-only raw/native/physical review; main serializes execution."""
import argparse
import base64
from collections import Counter
import gzip
import json
from pathlib import Path
import time
import traceback

import audit_formal_raw as raw_audit
import audit_native_sources as native_audit
from audit_direct_raw import canon, decode_stream, digest, require


def identity(path):
    data = path.read_bytes()
    return dict(path=str(path), bytes=len(data), sha256=digest(data))


def physical_audit(batch, plan, summary):
    """Join actual O request IDs/units; preserve direct's absent-ID limitation."""
    arm = plan.get("arm", "D")
    log = batch / ("mock.log" if arm == "D" else "runtime/logs/mock.log")
    before = log.stat()
    data = log.read_bytes()
    statuses, physical_units, actual, missing_log_ids = Counter(), Counter(), {}, 0
    completed = 0
    for line in data.splitlines():
        at = line.find(b'{"event":"mock_request_stages"')
        if at < 0:
            continue
        row = json.loads(line[at:])
        statuses[row["status"]] += 1
        if row["status"] != "completed":
            continue
        require(row["stream"] is True and row["output_unit"] == "mock_output_work_unit",
                "physical output contract differs")
        units = row["output_work_units"]
        require(type(units) is int and 20 <= units <= 80, "physical units differ from original20-80")
        completed += 1
        physical_units[units] += 1
        request_id = row.get("request_id")
        if request_id is None:
            missing_log_ids += 1
        else:
            require(isinstance(request_id, str) and request_id and request_id not in actual,
                    "physical duplicate/invalid request ID")
            actual[request_id] = units
    expected, expected_units, client_states, missing_client_ids = {}, Counter(), Counter(), 0
    generated, raw_seen, by_phase = 0, set(), {}
    for phase in plan["phases"]:
        phase_counts = Counter()
        path = batch / phase["name"] / "responses.jsonl.gz"
        if not path.exists():
            by_phase[phase["name"]] = dict(raw=0, own_generation=0, evidence_missing=True)
            continue
        with gzip.open(path, "rb") as source:
            for line in source:
                record = json.loads(line)
                key = (record["run_id"], record["trace_index"])
                require(key not in raw_seen, "physical join duplicate client identity")
                raw_seen.add(key)
                phase_counts["raw"] += 1
                state = raw_audit.header(record["response_headers_redacted"], "x-cache-status")
                client_states[str(state)] += 1
                if record["response_status"] != 200:
                    phase_counts["non200"] += 1
                    continue
                generates = arm == "D" or state in ("MISS", "BYPASS", "DISABLED")
                if not generates:
                    continue
                parsed = decode_stream(base64.b64decode(record["response_entity_base64"], validate=True))
                units = parsed["usage"]["completion_tokens"]
                require(type(units) is int and 20 <= units <= 80, "client generation units invalid")
                generated += 1
                phase_counts["own_generation"] += 1
                expected_units[units] += 1
                request_id = raw_audit.header(record["response_headers_redacted"], "x-request-id")
                if arm == "D" and request_id is None:
                    request_id = raw_audit.header(record["request_headers_redacted"], "x-request-id")
                if request_id is None:
                    missing_client_ids += 1
                else:
                    require(isinstance(request_id, str) and request_id and request_id not in expected,
                            "client duplicate/invalid generation request ID")
                    expected[request_id] = units
        by_phase[phase["name"]] = dict(phase_counts)
    per_id = missing_log_ids == missing_client_ids == 0
    count_match = completed == generated
    histogram_match = physical_units == expected_units
    missing, extra = sorted(set(expected) - set(actual)), sorted(set(actual) - set(expected))
    mismatched = [dict(request_id=k, client_units=expected[k], physical_units=actual[k])
                  for k in sorted(set(expected) & set(actual)) if expected[k] != actual[k]]
    # All-ID absence is the original direct observation boundary, never invented proof.
    known_D_absence = (arm == "D" and missing_log_ids == completed and missing_client_ids == generated
                       and not actual and not expected)
    identity_valid = (per_id and not missing and not extra and not mismatched) or known_D_absence
    exits = [p for p in summary.get("process_exit_evidence", []) if p["label"] in ("mock", "mock-direct")]
    original_exit = (len(exits) == 1 and exits[0].get("exit_code") == 0 and exits[0].get("forced") is False
                     and type(exits[0].get("creation_filetime")) is int)
    after = log.stat()
    require((before.st_ino, before.st_size, before.st_mtime_ns) ==
            (after.st_ino, after.st_size, after.st_mtime_ns) and digest(log.read_bytes()) == digest(data),
            "closed original physical log changed during independent read")
    status_complete = statuses == {"completed": completed} and completed > 0
    passed = count_match and histogram_match and identity_valid and original_exit and status_complete
    return dict(schema="pd31_C_physical_completed_generation_v2", run_id=plan["run_id"], arm=arm,
                passed=passed, physical_log=dict(path=str(log), bytes=len(data), sha256=digest(data)),
                original_Mock_exit_evidence=exits, original_Mock_exit0_unforced_confirmed=original_exit,
                actual_status_counts=dict(statuses), actual_Mock_completed=completed,
                client_own_generation=generated, client_raw_count=len(raw_seen), client_cache_states=dict(client_states),
                phases=by_phase, full_count_match=count_match, full_workunit_histogram_match=histogram_match,
                client_workunit_histogram=dict(expected_units), physical_workunit_histogram=dict(physical_units),
                physical_request_IDs_missing=missing_log_ids, client_request_IDs_missing=missing_client_ids,
                full_actual_ID_and_unit_match=(identity_valid if per_id else None),
                per_ID_proof_available=per_id, direct_original_ID_absence=known_D_absence,
                missing_physical_IDs=missing, unexpected_physical_IDs=extra, per_ID_unit_mismatches=mismatched,
                expected_ID_units_sha256=digest(canon(sorted(expected.items()))) if per_id else None,
                actual_ID_units_sha256=digest(canon(sorted(actual.items()))) if per_id else None,
                scope="Physical completed-generation diagnostics only; HTTP attempts are not inferred; HIT/MERGED do not generate.",
                direct_boundary="Legacy direct Mock omitted request_id; matched full count and histogram are not per-request provenance.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--out-prefix", type=Path, required=True)
    parser.add_argument("--output-limit-bytes", type=int, default=16777216)
    args = parser.parse_args()
    owned = Path(__file__).resolve().parent
    prefix = args.out_prefix.absolute()
    require(prefix.parent.resolve() == owned and not prefix.name.startswith("."), "output outside C owner root")
    require(args.output_limit_bytes in (16777216, 33554432), "unregistered output cap")
    paths = {name: Path(str(prefix) + suffix) for name, suffix in
             (("raw", "-raw.json.gz"), ("native", "-native.json.gz"),
              ("physical", "-physical.json.gz"), ("summary", "-summary.json"))}
    require(not any(p.exists() for p in paths.values()), "independent output already exists; use a new prefix")
    used = sum(p.stat().st_size for p in owned.rglob("*") if p.is_file())
    require(used + args.output_limit_bytes + 65536 <= 268435456, "C256MiB central quota precheck")
    batch = args.batch.absolute()
    plan = json.loads((batch / "frozen-plan.json").read_bytes())
    summary = json.loads((batch / "summary.json").read_bytes())
    modules = [Path(__file__), Path(raw_audit.__file__), Path(native_audit.__file__),
               owned / "audit_direct_raw.py", batch / "frozen-plan.json", batch / "summary.json"]
    before = [identity(p) for p in modules]
    report = dict(schema="pd31_C_sequential_independent_review_v1", run_id=plan["run_id"],
                  arm=plan.get("arm", "D"), planned=plan["business_chat_cap"],
                  started_unix_ns=time.time_ns(), stages={}, errors=[], source_before=before,
                  output_limit_bytes=args.output_limit_bytes, formal_performance_admission=False,
                  boundary="Independent evidence review only; main retains frozen-series and performance-target adjudication.")
    total_written = 0

    def run(name, callback):
        nonlocal total_written
        started, cpu = time.monotonic_ns(), time.process_time_ns()
        try:
            result = callback()
            encoded = canon(result) + b"\n"
            require(total_written + len(encoded) <= args.output_limit_bytes,
                    "uncompressed reports exceed registered conservative action bound")
            with paths[name].open("xb") as dest, gzip.GzipFile(filename="", fileobj=dest, mode="wb", mtime=0) as output:
                output.write(encoded)
            with gzip.open(paths[name], "rb") as decoded:
                require(decoded.read() == encoded, "audit report gzip roundtrip differs")
            total_written += len(encoded)
            ok = result.get("passed", result.get("raw_evidence_valid", False))
            if name == "raw":
                ok = ok and result["actual_raw"] == result["planned"] and all(p["complete_success"] for p in result["phases"].values())
                report["actual_raw"] = result["actual_raw"]
                report["phases"] = result["phases"]
                report["raw_evidence_errors"] = result["raw_evidence_errors"]
            if name == "native":
                report["independently_verified_L3_hits"] = result["independently_verified_L3_hits"]
                report["gateway_log_representation"] = result["gateway_log_representation"]
            if name == "physical":
                report["physical_completed"] = result["actual_Mock_completed"]
                report["physical_per_ID_proof_available"] = result["per_ID_proof_available"]
            report["stages"][name] = dict(passed=bool(ok), output=identity(paths[name]), decoded_bytes=len(encoded), decoded_sha256=digest(encoded))
            del result, encoded
        except Exception as exc:
            report["stages"][name] = dict(passed=False)
            report["errors"].append(dict(stage=name, type=type(exc).__name__, message=str(exc), traceback=traceback.format_exc()))
        finally:
            report["stages"][name].update(wall_ns=time.monotonic_ns()-started, cpu_ns=time.process_time_ns()-cpu)

    run("raw", lambda: raw_audit.audit(batch))
    if plan.get("arm", "D") == "O":
        run("native", lambda: native_audit.audit(batch))
    else:
        report["stages"]["native"] = dict(passed=True, not_applicable=True, reason="D direct/G cache disabled; no claimed native reuse")
    run("physical", lambda: physical_audit(batch, plan, summary))
    report["source_after"] = [identity(p) for p in modules]
    report["source_unchanged"] = before == report["source_after"]
    report["batch_first_failure"] = summary.get("first_failure")
    report["batch_complete"] = summary.get("complete", summary.get("exploration_complete", False))
    report["passed"] = (report["source_unchanged"] and report["batch_first_failure"] is None and report["batch_complete"]
                        and not report["errors"] and all(s["passed"] for s in report["stages"].values()))
    report["finished_unix_ns"] = time.time_ns()
    with paths["summary"].open("xb") as output:
        output.write(canon(report) + b"\n")
    print(json.dumps({k: report.get(k) for k in ("run_id", "passed", "planned", "actual_raw", "physical_completed", "physical_per_ID_proof_available", "independently_verified_L3_hits", "formal_performance_admission")}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
