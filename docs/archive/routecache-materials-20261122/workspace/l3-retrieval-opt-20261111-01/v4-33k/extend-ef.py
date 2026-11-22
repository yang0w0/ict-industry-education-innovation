"""Read-only, bounded EF follow-up; retain the original AUTO failure."""
import argparse
import csv
import datetime
import hashlib
import http.client
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

OUT = Path(__file__).resolve().parent
TARGET = "opt_n11000_v4"
EFS = (128, 256, 512)
SHA = "a95979435badf2cd952810796c8ef62f012e7257c28dfe3e1f9cf51df2100971"


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def signature(info):
    return {key: info.get(key) for key in ("points_count", "indexed_vectors_count", "segments_count", "status", "optimizer_status", "config")}


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    original = Path(json.loads((OUT / "latest-result.json").read_text(encoding="utf-8"))["attempt"])
    original_summary = json.loads((original / "summary.json").read_text(encoding="utf-8"))
    if sha(original / "queries.vectors.jsonl") != SHA:
        raise ValueError("frozen old calibration input changed")
    plan = {"original_auto_attempt": str(original), "query_sha256": SHA, "collection": TARGET,
            "efs": list(EFS), "requests_per_ef": 64, "concurrency": 64, "top_k": 20,
            "technical_recall_gate": 0.99, "rerun_auto": False, "new_embeddings": 0,
            "fresh_v4_files_read": False, "answers_read": False, "heldout_files_read": False,
            "mutations": 0, "proxy_policy": "http.client direct, no environment proxy"}
    if not args.run:
        write(OUT / "ef-followup-plan.json", {**plan, "http_requests": 0})
        print(json.dumps({"mode": "OFFLINE_PREPARED", "efs": EFS, "http_requests": 0}))
        return 0
    attempt = OUT / ("ef-attempt-" + datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir(parents=True, exist_ok=False)
    for source, name in ((Path(__file__), "extend_ef.executed-source.py"),
                         (original / "microbench.executed-source.py", "microbench.executed-source.py"),
                         (original / "queries.vectors.jsonl", "queries.vectors.jsonl"),
                         (original / "oracle.jsonl", "oracle.jsonl")):
        shutil.copyfile(source, attempt / name)
    receipt = {**plan, "attempt": str(attempt), "status": "RUNNING", "started_unix": time.time(), "commands": [],
               "original_exact_oracle_sha256": sha(original / "oracle.jsonl"), "new_exact_oracle_required": False}
    write(attempt / "plan.json", plan)

    def metadata(stage):
        conn = http.client.HTTPConnection("127.0.0.1", 28333, timeout=30)
        before = time.perf_counter()
        try:
            conn.request("GET", "/collections/" + TARGET)
            response = conn.getresponse()
            raw = response.read(4 * 1024 * 1024 + 1)
            if response.status != 200 or len(raw) > 4 * 1024 * 1024:
                raise RuntimeError("collection metadata failed")
            body = json.loads(raw)
            if body.get("status") != "ok":
                raise RuntimeError("collection metadata non-ok")
            info = body["result"]
            write(attempt / (stage + ".json"), {"time_unix": time.time(), "elapsed_seconds": time.perf_counter() - before, "result": info})
            return info
        finally:
            conn.close()

    def execute(mode, params=None, exact=False):
        command = [sys.executable, "-u", str(attempt / "microbench.executed-source.py"), "--queries", str(attempt / "queries.vectors.jsonl"),
                   "--collection", TARGET, "--base-url", "http://127.0.0.1:28333", "--top-k", "20", "--requests", "64",
                   "--concurrency", "1" if exact else "64", "--timeout", "30", "--output", str(attempt / mode), "--run"]
        if exact:
            command += ["--oracle-out", str(attempt / "oracle.jsonl")]
        else:
            command += ["--oracle", str(attempt / "oracle.jsonl"), "--params", json.dumps(params, separators=(",", ":"))]
        row = {"mode": mode, "argv": command, "started_unix": time.time()}
        with (attempt / (mode + ".stdout.log")).open("w", encoding="utf-8") as stream:
            result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=False)
        row.update(exit_code=result.returncode, finished_unix=time.time())
        receipt["commands"].append(row)
        if result.returncode:
            raise RuntimeError(mode + " failed; no retry")
        return json.loads((attempt / mode / "summary.json").read_text(encoding="utf-8"))

    try:
        deadline, repeats, last = time.monotonic() + 600, 0, None
        observed_building = False
        for number in range(601):
            info = metadata("settle-" + str(number))
            if info.get("points_count") != 33000:
                raise ValueError("frozen collection point count changed")
            settled = info.get("status") == "green" and info.get("optimizer_status") == "ok"
            observed_building |= not settled
            current = signature(info)
            repeats = repeats + 1 if settled and current == last else 1 if settled else 0
            if repeats == 3:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError("collection did not settle within 600 seconds")
            last = current
            time.sleep(1)
        frozen = signature(info)
        oracle_summary = original_summary["exact"]
        receipt["new_exact_oracle_required"] = observed_building or frozen != signature(original_summary["auto"]["collection_info_final"])
        if receipt["new_exact_oracle_required"]:
            oracle_summary = execute("exact-current-layout", exact=True)
            if any(signature(oracle_summary[key]) != frozen for key in ("collection_info_initial", "collection_info_final")):
                raise ValueError("layout changed during new exact oracle; preserve attempt and stop")
            exact_records = records(attempt / "exact-current-layout" / "requests.csv")
        else:
            exact_records = records(original / "exact" / "requests.csv")
        exact_gold = {row["query_id"] for row in exact_records if row["gold_hit_at_k"] == "True"}
        output = {"plan": plan, "original_auto_failure_preserved": True, "frozen_layout": frozen,
                  "oracle_recomputed_for_layout": receipt["new_exact_oracle_required"], "candidates": []}
        for ef in EFS:
            mode = "ef" + str(ef)
            before = metadata(mode + "-before")
            if signature(before) != frozen:
                raise ValueError("layout changed before " + mode + "; preserve attempt and stop")
            summary = execute(mode, {"hnsw_ef": ef})
            after = metadata(mode + "-after")
            stable = signature(after) == frozen and all(signature(summary[key]) == frozen for key in ("collection_info_initial", "collection_info_final"))
            data = records(attempt / mode / "requests.csv")
            gold = {row["query_id"] for row in data if row["gold_hit_at_k"] == "True"}
            safe = stable and summary["success"] == 64 and summary["errors"] == 0 and summary["fence_violations"] == 0
            row = {"ef": ef, "requests": summary["requests"], "success": summary["success"], "errors": summary["errors"],
                   "scope_violations": summary["fence_violations"], "mean_recall_at_20": summary["recall_at_k"]["avg"],
                   "worst_query_recall_at_20": min(float(value["recall_at_k"]) for value in data),
                   "exact_gold_intents": len(exact_gold), "candidate_gold_intents": len(gold),
                   "bank_competition_gold_absent_even_in_exact": sorted({value["query_id"] for value in exact_records} - exact_gold),
                   "additional_ann_gold_loss": sorted(exact_gold - gold), "gold_covered_outside_exact_k20": sorted(gold - exact_gold),
                   "layout_stable": stable, "gate_pass": safe and summary["recall_at_k"]["avg"] >= 0.99,
                   "client_rpc_ms": summary["client_rpc_ms"], "observed_concurrency": summary["observed_peak_client_rpc_concurrency"],
                   "metadata_before": signature(before), "metadata_after": signature(after)}
            output["candidates"].append(row)
            print(json.dumps({key: row[key] for key in ("ef", "mean_recall_at_20", "worst_query_recall_at_20", "candidate_gold_intents", "additional_ann_gold_loss", "gate_pass")}), flush=True)
            write(attempt / "summary.json", output)
            if not stable:
                raise ValueError("layout changed during " + mode + "; preserve attempt and stop")
        passed = [row["ef"] for row in output["candidates"] if row["gate_pass"]]
        output["lowest_tested_ef_passing_technical_gate"] = min(passed) if passed else None
        output["limitation"] = "Only 64 old calibration native vector searches per candidate; no fresh/heldout or full pipeline quality, no stable performance conclusion."
        write(attempt / "summary.json", output)
        report = ["# V4 33k bounded EF follow-up", "", "Original AUTO failure is preserved. Same frozen 64 old calibration vectors; no fresh-v4/answers/heldout reads, embeddings, collection writes, or AUTO rerun.", "", "| EF | Mean Recall@20 | Worst | Gold intents | Extra ANN gold loss | >=0.99 gate |", "|---:|---:|---:|---:|---:|:---| "]
        for row in output["candidates"]:
            report.append(f"| {row['ef']} | {row['mean_recall_at_20']:.8f} | {row['worst_query_recall_at_20']:.8f} | {row['candidate_gold_intents']}/64 | {len(row['additional_ann_gold_loss'])} | {'PASS' if row['gate_pass'] else 'FAIL'} |")
        report += ["", f"Exact covers {len(exact_gold)}/64 old gold intents; misses in exact are bank competition separately from ANN loss. Layout signatures and before/after status are recorded per phase. Oracle recomputed for changed/building layout: {receipt['new_exact_oracle_required']}.", "", "These are narrow correctness checks; recorded RPC timings do not establish stable latency, throughput, or final L3 replay quality."]
        (attempt / "REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
        receipt.update(status="COMPLETE", lowest_tested_ef_passing_technical_gate=min(passed) if passed else None,
                       search_requests=192 + (64 if receipt["new_exact_oracle_required"] else 0),
                       executed_helper_sha256=sha(attempt / "microbench.executed-source.py"), actual_oracle_sha256=sha(attempt / "oracle.jsonl"))
        write(OUT / "latest-ef-result.json", {"attempt": str(attempt), "receipt": str(attempt / "receipt.json")})
        selected = next((row for row in output["candidates"] if row["ef"] == min(passed)), None) if passed else None
        write(OUT / "selection.json", {"collection": TARGET, "hnsw_ef": selected["ef"] if selected else None,
                                       "quality_gate_passed": bool(selected),
                                       "mean_recall_at20": selected["mean_recall_at_20"] if selected else max(row["mean_recall_at_20"] for row in output["candidates"]),
                                       "source_attempt": str(attempt), "source_summary_sha256": sha(attempt / "summary.json"),
                                       "query_sha256": SHA, "threshold": 0.99,
                                       "scope": "64 exposed calibration vectors; eight scopes/no has_id; native ANN only; smallest tested passing positive EF, not fastest or final pipeline quality",
                                       "selection_rule": "minimum positive tested EF with unrounded mean Recall@20 >=0.99, zero errors/scope violations and stable frozen layout"})
        return 0
    except Exception as error:
        receipt.update(status="FAILED", error_type=type(error).__name__, error=str(error))
        write(attempt / "failure.json", {**receipt, "traceback": traceback.format_exc()})
        print(json.dumps({"status": "FAILED", "error": str(error)}), flush=True)
        return 1
    finally:
        receipt["finished_unix"] = time.time()
        receipt["elapsed_seconds"] = receipt["finished_unix"] - receipt["started_unix"]
        write(attempt / "receipt.json", receipt)


if __name__ == "__main__":
    raise SystemExit(main())
