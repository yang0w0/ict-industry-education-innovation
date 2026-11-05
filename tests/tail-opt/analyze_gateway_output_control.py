"""Supplement an output-control arm without overriding its frozen validity gate."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import hashlib
from pathlib import Path

import analyze_runtime_reproduction as analysis
import diagnose_gateway_runtime as diag
import runtime_evidence as evidence


def identity_diagnosis(rows):
    observed = Counter(r.get("request_id") for r in rows if r.get("request_id"))
    logical = [(r.get("run_id"), r.get("trace_index")) for r in rows]
    missing = [r for r in rows if not r.get("request_id")]
    return dict(rows=len(rows), observed_request_ids=len(observed),
        missing_request_id_rows=len(missing),
        missing_id_status_counts=dict(Counter(r.get("status_code") for r in missing)),
        missing_id_trace_indices=[r.get("trace_index") for r in missing],
        duplicated_nonempty_request_id_rows=sum(n-1 for n in observed.values()),
        unique_run_trace_identities=len(set(logical)),
        all_local_identity_components_present=all(all(key) for key in logical),
        note="diagnostic only: missing response IDs are not filled or counted as duplicated IDs; original gate remains unchanged")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--review-legacy", action="store_true",
                        help="supplement an older audit version without modifying or accepting its original gate")
    parser.add_argument("--out", type=Path, help="new supplementary output directory; required for legacy review")
    args = parser.parse_args()
    if args.review_legacy and not args.out:
        parser.error("legacy review requires --out; never overwrite old evidence")
    if args.out:
        if args.out.exists():
            parser.error("supplement output already exists")
        args.out.mkdir(parents=True)
    target_root = args.out or args.root
    protocol = json.loads((args.root/"protocol.json").read_text(encoding="utf-8"))
    expected = list(range(1, protocol["count"]+1))
    arms = []
    for folder in sorted(args.root.glob("*-r*-120rps")):
        if not (folder/"measured/requests.csv").exists():
            continue
        rows = diag.load_client_rows(folder)
        records = diag.load_gateway_records(folder)
        meta = json.loads((folder/"run.json").read_text(encoding="utf-8"))
        stats = analysis.analyze(folder, expected, review_legacy=args.review_legacy)
        windows = [diag.client_windows(row) for row in rows]
        local = {name: analysis.quantiles([v[name] for v in windows if v.get(name) is not None])
                 for name in ("prep_ms", "conn_wait_ms", "write_phase_ms", "server_think_ms")}
        measured = [records[row["request_id"]] for row in rows if row.get("request_id") in records]
        accept = {name: analysis.quantiles([r[name]/1e6 for r in measured if r.get(name) is not None])
            for name in ("gateway_accept_wait_ns", "gateway_accept_gap_ns", "gateway_accept_to_connctx_ns",
                         "gateway_accept_return_to_active_ns", "gateway_active_to_handler_ns")}
        artifact = dict(folder=folder.name, original_audit=meta["audit"],
            identity_diagnosis=identity_diagnosis(rows), ledger=stats["ledger"],
            confirmed_long_wait_count=len(stats["confirmed_long_waits"]),
            long_wait_first_connection_count=sum(records[v["request_id"]].get("gateway_accept_return_unix_ns") is not None
                                                 for v in stats["confirmed_long_waits"]),
            client_windows=local, dispatch_lag_ms=analysis.quantiles([float(r["dispatch_lag_ms"]) for r in rows]),
            accept_windows_ms=accept, stats=stats,
            measured_wall_seconds=meta["wall_seconds"], runner_cpu_seconds=meta["runner_cpu_measurement_seconds"],
            gateway_receiver_cpu_seconds=meta["gateway_receiver_cpu_measurement_seconds"],
            finalization=meta["output_finalization"])
        target = target_root/folder.name if args.out else folder
        target.mkdir(parents=True, exist_ok=True)
        (target/"supplemental-analysis.json").write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")
        arms.append({"folder": folder.name, "identity_diagnosis": artifact["identity_diagnosis"],
                     "confirmed_long_wait_count": artifact["confirmed_long_wait_count"]})
        print(json.dumps({key: artifact[key] for key in ("folder", "confirmed_long_wait_count", "long_wait_first_connection_count",
            "client_windows", "dispatch_lag_ms", "accept_windows_ms", "runner_cpu_seconds", "gateway_receiver_cpu_seconds")}, ensure_ascii=False))
    summary = dict(arms=arms, contract_version=evidence.AUDIT_VERSION,
                   analyzer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                   interpretation="legacy gate unchanged; supplementary audit never retroactively creates a completed A/B pair",
                   retained_bytes=evidence.directory_bytes(args.root))
    (target_root/"diagnostic-outcome.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
