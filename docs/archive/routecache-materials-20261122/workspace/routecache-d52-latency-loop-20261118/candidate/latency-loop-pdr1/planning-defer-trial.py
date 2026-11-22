"""Stage and run the isolated C64 speculative-rerank deferral short pair."""

import argparse
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import shutil
import sys

import planning_policy_trial as planning


HERE = Path(__file__).resolve().parent
STATE = HERE.parents[1] / "routecache-d52-opening-live-20261118/state.py"
CANDIDATE = HERE.parent / "candidate/planning-defer-rerank/local-verified/gateway-planning-defer-rerank"
BINARY_SHA = "935ebf449f831a7e0d9921ee57759703687031553bd634096e55f07b00c623a9"
FLAG = "ROUTECACHE_PLANNING_DEFER_RERANK"
ARMS = {"defer-off": {FLAG: "0"}, "defer-on": {FLAG: "1"}}
LANES = ("lookup", "background")
SPECULATION = ("speculation_started", "speculation_reused", "speculation_discarded")
MODULES = ("planning_defer_trial.py", "planning_defer_report.py", "planning_defer_contract.safe.json",
           "planning_policy_trial.py", "long_window_summary.py", "run_pair.py", "resident_services.py",
           "seed_protocol.py", "resident_reranker_position_trial.py", "cpu_chain_report.py")
MANIFEST = "upload-sha256.json"


def counters(case, cut):
    diag = case / "diagnostics"
    cache_path = diag / f"{cut}-cache.json"
    prom_path = case / "prometheus" / f"{cut}-gateway.prom"
    status_path = diag / f"{cut}-collection-status.json"
    status = planning.read(status_path)
    for source, path in (("cache", cache_path), ("gateway", prom_path)):
        entries = [row for row in status if row.get("name") == source]
        planning.require(len(entries) == 1 and entries[0].get("status") == 200
                         and entries[0].get("bytes") == path.stat().st_size, f"{source} scrape is incomplete")
    starts = [line.split()[1] for line in prom_path.read_text(encoding="utf-8").splitlines()
              if line.startswith("process_start_time_seconds ") and len(line.split()) == 2]
    planning.require(len(starts) == 1, "Gateway process start is missing or ambiguous")
    start = Decimal(starts[0])
    planning.require(start.is_finite() and start > 0, "Gateway process start is invalid")
    l3 = planning.read(cache_path)["semantic_l3"]
    attempts = {key: l3["rpc"][key]["rerank"] for key in LANES}
    planning.require(all(type(value) is int and value >= 0 for value in attempts.values()),
                     "Rerank attempt counters have invalid values")
    stage = l3.get("stage", {})
    speculation = {key: stage[key] for key in SPECULATION if type(stage.get(key)) is int and stage[key] >= 0}
    memo = l3.get("computation_memo", {}).get("rerank", {})
    pending = {key: memo.get(key) for key in ("flights", "waiters")}
    return start, attempts, speculation, pending, {path.name: planning.sha(path) for path in (status_path, cache_path, prom_path)}


def http_attempts(case):
    try:
        before, after = (counters(case, key) for key in ("before", "after"))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, InvalidOperation) as exc:
        return dict(attempts=None, status="unmeasured", error_type=type(exc).__name__)
    if before[0] != after[0]:
        return dict(attempts=None, status="gateway_process_changed")
    delta = {key: after[1][key] - before[1][key] for key in LANES}
    if min(delta.values()) < 0:
        return dict(attempts=None, status="counter_regressed")
    stage = {key: after[2][key] - before[2][key] for key in before[2].keys() & after[2].keys()
             if after[2][key] >= before[2][key]}
    empty = all(type(value) is int and value == 0 for cut in (before, after) for value in cut[3].values())
    total = sum(delta.values())
    return dict(attempts=total if empty else None, observed_cut_attempts=total, **delta,
                status="observed" if empty else "rerank_drain_unproved", same_gateway_process=True,
                scope="after_prime_before_native_to_after_native_and_backend_drain", speculation_stage_delta=stage,
                memo_idle_at_both_cuts=empty, memo_before=before[3], memo_after=after[3],
                cut_files_sha256={**before[4], **after[4]})


def name_check(root):
    planning.require(re.fullmatch(r"latency-loop-[a-z0-9][a-z0-9-]{0,44}", root.name),
                     "Use a private latency-loop-<id> job directory")


def verify_bundle(root):
    name_check(root)
    manifest = planning.read(root / MANIFEST)
    planning.require(set(manifest) == set(MODULES) | {"state.py", "candidate.bin"}
                     and manifest["candidate.bin"] == BINARY_SHA, "The staged inventory or binary differs")
    for name, digest in manifest.items():
        path = root / name
        planning.require(path.is_file() and not path.is_symlink() and planning.sha(path) == digest,
                         f"Staged file differs: {name}")
    return len(manifest)


def stage(root):
    name_check(root)
    assets = {name: HERE / name for name in MODULES} | {"state.py": STATE, "candidate.bin": CANDIDATE}
    manifest = {name: planning.sha(path) for name, path in assets.items()}
    planning.require(manifest["candidate.bin"] == BINARY_SHA, "The frozen deferral binary differs")
    root.mkdir(mode=0o700)
    for name, source in assets.items():
        shutil.copyfile(source, root / name)
    (root / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return verify_bundle(root)


def summarize(root, labels, save):
    from planning_defer_report import report

    off = planning.case_path(root, "defer-off")
    on = planning.case_path(root, "defer-on")
    value = report(off, on, labels, {"off": http_attempts(off), "on": http_attempts(on)})
    save("planning-defer-rerank.safe.json", value)


def execute(root, reviewed_policy, *, system_output=False):
    planning.require(sys.platform == "linux", "Run only in the private staged D52 Linux directory")
    planning.require(reviewed_policy == planning.POLICY, "The reviewed policy SHA256 differs from the frozen cohort")
    planning.require("RC_PRIMARY_VETO_MODE" not in os.environ, "An unrelated routing experiment is armed")
    verify_bundle(root)
    return planning.run("short", BINARY_SHA, None, None, root, short_arm_env=ARMS, summary=summarize,
                        system_output=system_output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("stage").add_argument("directory", type=Path)
    actions.add_parser("preflight").add_argument("directory", nargs="?", type=Path, default=HERE)
    run = actions.add_parser("run")
    run.add_argument("--execute", action="store_true", required=True)
    run.add_argument("--reviewed-policy-sha256", required=True)
    run.add_argument("--system-output", action="store_true")
    args = parser.parse_args()
    if args.action == "run":
        return execute(HERE, args.reviewed_policy_sha256, system_output=args.system_output)
    files = stage(args.directory.absolute()) if args.action == "stage" else verify_bundle(args.directory)
    print(json.dumps(dict(files=files, gateway_sha256=BINARY_SHA, policy_sha256=planning.POLICY,
                          concurrency=64, count=planning.STAGES["short"][0], arm_env=ARMS)))


if __name__ == "__main__":
    main()
