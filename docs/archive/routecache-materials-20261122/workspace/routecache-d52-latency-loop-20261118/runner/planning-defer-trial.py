"""Stage and run the isolated C64 speculative-rerank deferral short pair."""

import argparse
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from functools import partial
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
TIMING_CANDIDATE = HERE.parent / "candidate/rerank-http-timing/local-verified/gateway-rerank-http-timing"
TIMING_SHA = "56cb0e819d2dafc1834caa7f9442694544d6c25636871f0d728689d488b9aba6"
NO_SPEC_CANDIDATE = HERE.parent / "candidate/rerank-no-speculation/local-verified/gateway-rerank-no-speculation"
NO_SPEC_SHA = "7ff7c98d323bb107b73dfb23948d47216349e97497fe37984723bc01b3e96048"
FLAG = "ROUTECACHE_PLANNING_DEFER_RERANK"
ARMS = {"defer-off": {FLAG: "0"}, "defer-on": {FLAG: "1"}}
UBATCHES = {"ub512": 512, "ub1024": 1024}
NO_SPEC_ARMS = ("no-spec-off", "no-spec-on")
LANES = ("lookup", "background")
SPECULATION = ("speculation_started", "speculation_reused", "speculation_discarded")
MODULES = ("planning_defer_trial.py", "planning_defer_report.py", "planning_defer_contract.safe.json",
           "planning_policy_trial.py", "long_window_summary.py", "run_pair.py", "resident_services.py",
           "seed_protocol.py", "resident_reranker_position_trial.py", "cpu_chain_report.py",
           "extra_reranker.py", "reranker_position_evidence.py", "planning_handoff.py",
           "resident_primary_veto_trial.py", "primary_veto_report.py", "long_stage_detail.py", "cpu_step_report.py")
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


def bundle_spec(observe_http, no_speculation_ab=False):
    if no_speculation_ab:
        return MODULES + ("rerank_http_timing_report.py",), NO_SPEC_CANDIDATE, NO_SPEC_SHA
    if observe_http:
        return MODULES + ("rerank_http_timing_report.py",), TIMING_CANDIDATE, TIMING_SHA
    return MODULES, CANDIDATE, BINARY_SHA


def verify_bundle(root, *, observe_http=False, no_speculation_ab=False):
    name_check(root)
    modules, _, binary_sha = bundle_spec(observe_http, no_speculation_ab)
    manifest = planning.read(root / MANIFEST)
    planning.require(set(manifest) == set(modules) | {"state.py", "candidate.bin"}
                     and manifest["candidate.bin"] == binary_sha, "The staged inventory or binary differs")
    for name, digest in manifest.items():
        path = root / name
        planning.require(path.is_file() and not path.is_symlink() and planning.sha(path) == digest,
                         f"Staged file differs: {name}")
    return len(manifest)


def stage(root, *, observe_http=False, no_speculation_ab=False):
    name_check(root)
    modules, candidate, binary_sha = bundle_spec(observe_http, no_speculation_ab)
    assets = {name: HERE / name for name in modules} | {"state.py": STATE, "candidate.bin": candidate}
    manifest = {name: planning.sha(path) for name, path in assets.items()}
    planning.require(manifest["candidate.bin"] == binary_sha, "The frozen gateway binary differs")
    root.mkdir(mode=0o700)
    for name, source in assets.items():
        shutil.copyfile(source, root / name)
    (root / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return verify_bundle(root, observe_http=observe_http, no_speculation_ab=no_speculation_ab)


def summarize(root, labels, save):
    from planning_defer_report import report

    off = planning.case_path(root, "defer-off")
    on = planning.case_path(root, "defer-on")
    value = report(off, on, labels, {"off": http_attempts(off), "on": http_attempts(on)})
    save("planning-defer-rerank.safe.json", value)


def ubatch_window(*, handoff=None):
    from extra_reranker import temporary_reranker
    from resident_reranker_position_trial import _reranker
    from reranker_position_evidence import compare_scores, monitor_class, probe_payloads, probe_scores, startup

    baseline = {}

    @contextmanager
    def window(campaign, root, source, label, case, config, save, capacity_guard):
        batch = UBATCHES[label]
        ranker = _reranker(config)
        planning.require(not ranker.get("api_key"), "The local reranker probes require the frozen unauthenticated endpoint")
        payloads = list(probe_payloads(root / "inputs/main.jsonl", root / "inputs/main.labels.jsonl", ranker["model"]))
        capacity_guard()
        with temporary_reranker(campaign, job_root=root, expected_root=source, gpu=1, ubatch=batch) as extra:
            extra.drain()
            assets = {key: extra.receipt[key] for key in ("executable_sha256", "model_sha256", "cpu_affinity", "cwd")}
            planning.require(extra.argv[-2:] == ["-ub", str(batch)], "The clone did not select the requested ubatch")
            launch = dict(assets=assets, shared_argv=extra.argv[:-1])
            original_pid = extra.original["pid"]
            original_startup = startup(Path(f"/proc/{original_pid}/fd/1"), batch=512, full=True)
            for payload in payloads:
                probe_scores(campaign.request, ranker["endpoint"], payload)
            extra.drain()
            scores = [probe_scores(campaign.request, ranker["endpoint"], payload) for payload in payloads]
            extra.drain()
            if batch == 512:
                baseline.update(launch=launch, scores=scores, original_pid=original_pid)
            else:
                planning.require(launch == baseline["launch"] and original_pid == baseline["original_pid"],
                                 "The reranker template, affinity, assets, or work root changed across arms")
                pairs = [(("A", "B"), {"A": left, "B": right})
                         for left, right in zip(baseline["scores"], scores, strict=True)]
                parity = compare_scores(payloads, pairs)
                save("reranker-ubatch-score-parity.safe.json", parity)
                planning.require(parity["pass_"] and len(parity["probes"]) == 8,
                                 "The 512 and 1024 clones disagree on the eight score and ordering probes")
            capacity_guard()
            original_drain, original_monitor = campaign.drained, campaign.Monitor

            def drained(*args, **kwargs):
                original_drain(*args, **kwargs)
                extra.drain()

            campaign.drained = drained
            campaign.Monitor = monitor_class(original_monitor, extra_name="reranker-gpu1-ubatch")
            try:
                observe = None
                if handoff is not None:
                    from planning_handoff import capture_handoff

                    observe = partial(capture_handoff, source, extra.runtime, campaign.engines(), case, results=handoff)
                yield observe
                drained()
                _, _, proof = extra.verify(require_drained=True)
            finally:
                campaign.drained, campaign.Monitor = original_drain, original_monitor
        save(f"{case.name}/reranker-ubatch.safe.json",
             dict(ubatch=batch, endpoints=[18192, 18193], original_startup=original_startup, startup=extra.startup,
                  same_model_and_affinity=True, work_root=assets["cwd"], assets=assets, warm_probes=len(payloads),
                  score_probes=len(scores), retained_originals=proof["original_gpu_resident_models"],
                  temporary=proof["extra_reranker"], temporary_released=True))

    return window


def http_observation(cases, attempts, *, pair_verified, binary_sha=TIMING_SHA):
    from rerank_http_timing_report import summarize as read_timing

    reports, passed = {}, {}
    for label, name, case in zip(("A", "B"), ("off", "on"), cases, strict=True):
        detail = read_timing(case, binary_sha)
        cuts = attempts[name]
        matched = (cuts["status"] == "observed" and cuts["attempts"] == detail["expected_actual_attempts"]
                   and cuts["cut_files_sha256"] == detail["counter_cuts"].get("files_sha256")
                   and all(cuts[lane] == detail["lanes"].get(lane, {}).get("expected") for lane in LANES))
        detail["matches_pair_counters"] = matched
        reports[label] = detail
        eligible = (pair_verified and matched and detail["arm"]["timing_env_enabled"] is True
                    and detail["full_attempt_coverage"] is True and detail["full_http_p99_lt_50ms"]["eligible"] is True)
        passed[label] = detail["full_http_p99_lt_50ms"]["passed"] if eligible else None
    reports["p99_lt_50ms"] = passed
    reports["crossed_50ms"] = not passed["A"] and passed["B"] if None not in passed.values() else None
    return reports


def summarize_ubatch(root, labels, save, *, handoff=None, observe_http=False):
    from planning_defer_report import ubatch_report

    cases = [planning.case_path(root, label) for label in UBATCHES]
    verified = all(
        receipt.get("temporary_released") is True and receipt.get("retained_originals") == 6
        and receipt.get("ubatch") == batch and receipt.get("work_root") == str(root)
        and receipt.get("warm_probes") == receipt.get("score_probes") == 8
        and receipt["startup"]["n_batch"] == receipt["startup"]["n_ubatch"] == batch
        and receipt["temporary"]["port"] == 18193 and receipt["temporary"]["gpu_index"] == 1
        for receipt, batch in zip((planning.read(case / "reranker-ubatch.safe.json") for case in cases),
                                  UBATCHES.values(), strict=True)
    ) and planning.read(root / "reranker-ubatch-score-parity.safe.json").get("pass_") is True
    attempts = {name: http_attempts(case) for name, case in zip(("off", "on"), cases, strict=True)}
    if observe_http:
        result = ubatch_report(*cases, labels, attempts, execution_verified=verified,
                               binary_sha=TIMING_SHA, observe_http=True)
    else:
        result = ubatch_report(*cases, labels, attempts, execution_verified=verified)
    add_observations(root, cases, attempts, result, handoff=handoff, http_binary_sha=TIMING_SHA if observe_http else None)
    save("planning-reranker-ubatch.safe.json", result)


def add_observations(root, cases, attempts, result, *, handoff, http_binary_sha):
    if http_binary_sha is not None:
        result["http_observation"] = http_observation(
            cases, attempts, binary_sha=http_binary_sha,
            pair_verified=result["execution_verified"] and all(result["checks"].values()))
    if handoff is not None:
        from primary_veto_report import handoff_window, paired_handoff
        from resident_primary_veto_trial import archived_events

        labels_path = root / "inputs/main.labels.jsonl"
        planning.require(planning.sha(labels_path) == planning.LABELS, "Handoff labels differ from the frozen inputs")
        count, seconds = planning.STAGES["short"]
        arms = []
        for case in cases:
            proof = handoff[case.name]
            planning.require(planning.sha(proof["path"]) == proof["receipt"]["archive_sha256"],
                             "The sealed handoff archive changed before reporting")
            arm = handoff_window(case, labels_path, archived_events(proof["path"]),
                                 secret=proof["secret"], expected_clock=proof["expected_clock"],
                                 count=count, seconds=seconds)
            arm[0]["capture_sha256"] = planning.sha(case / "planning-handoff-capture.safe.json")
            arms.append(arm)
        observed = dict(A=arms[0][0], B=arms[1][0], common_origins=paired_handoff(*arms))
        both = {}
        for label in ("A", "B"):
            rerank = (result["http_observation"]["p99_lt_50ms"][label] if http_binary_sha is not None else
                      result[label]["rerank_caller"]["caller_p99_lt_50ms"]["passed"])
            hq = observed[label]["handoff_to_enqueue_p99_le_50ms"]["passed"]
            both[label] = rerank and hq if rerank is not None and hq is not None else None
        if http_binary_sha is not None:
            observed["rerank_target"] = "full_http_p99_lt_50ms"
        observed["both_50ms_passed"] = both
        result["handoff_observation"] = observed


def summarize_no_speculation(root, labels, save, *, handoff):
    from planning_defer_report import no_speculation_report

    cases = [planning.case_path(root, label) for label in NO_SPEC_ARMS]
    receipts = (planning.read(case / "planning-residents.json") for case in cases)
    verified = all(receipt.get("resident_reranker_port") == 18192 and
                   all(receipt.get(key) is True for key in ("same_residents", "drained_before", "drained_after"))
                   for receipt in receipts)
    attempts = {name: http_attempts(case) for name, case in zip(("off", "on"), cases, strict=True)}
    result = no_speculation_report(*cases, labels, attempts, execution_verified=verified, binary_sha=NO_SPEC_SHA)
    result["resident_reranker_port"] = 18192
    add_observations(root, cases, attempts, result, handoff=handoff, http_binary_sha=NO_SPEC_SHA)
    save("planning-reranker-no-speculation.safe.json", result)


def ubatch_arms(observe_http):
    env = {FLAG: "1"}
    if observe_http:
        from planning_defer_report import TIMING_ENV

        env[TIMING_ENV] = "1"
    return {label: env.copy() for label in UBATCHES}


def no_speculation_arms():
    from planning_defer_report import NO_SPEC_ENV, TIMING_ENV

    return {label: {FLAG: "1", TIMING_ENV: "1", NO_SPEC_ENV: mode}
            for label, mode in zip(NO_SPEC_ARMS, ("0", "1"), strict=True)}


def execute(root, reviewed_policy, *, system_output=False, gpu1_ubatch=False, observe_hq=False, observe_http=False,
            no_speculation_ab=False):
    planning.require(sys.platform == "linux", "Run only in the private staged D52 Linux directory")
    planning.require(reviewed_policy == planning.POLICY, "The reviewed policy SHA256 differs from the frozen cohort")
    planning.require("RC_PRIMARY_VETO_MODE" not in os.environ, "An unrelated routing experiment is armed")
    if no_speculation_ab:
        planning.require(system_output and not gpu1_ubatch, "No-speculation A/B requires system output and resident 18192")
        verify_bundle(root, no_speculation_ab=True)
        handoff = {}
        return planning.run("short", NO_SPEC_SHA, None, None, root, system_output=True, short_handoff=handoff,
                            short_arm_env=no_speculation_arms(), summary=partial(summarize_no_speculation, handoff=handoff))
    planning.require(not gpu1_ubatch or system_output, "The GPU1 ubatch pair requires --system-output")
    planning.require(not observe_hq or gpu1_ubatch, "Handoff observation requires --gpu1-ubatch")
    planning.require(not observe_http or observe_hq, "HTTP observation requires --observe-hq")
    verify_bundle(root, observe_http=observe_http)
    if gpu1_ubatch:
        handoff = {} if observe_hq else None
        summary = partial(summarize_ubatch, handoff=handoff, observe_http=observe_http) if observe_hq else summarize_ubatch
        return planning.run("short", bundle_spec(observe_http)[2], None, None, root, system_output=True,
                            short_arm_env=ubatch_arms(observe_http),
                            summary=summary, short_reranker=ubatch_window(handoff=handoff))
    return planning.run("short", BINARY_SHA, None, None, root, short_arm_env=ARMS, summary=summarize,
                        system_output=system_output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    pack = actions.add_parser("stage")
    pack.add_argument("directory", type=Path)
    pack.add_argument("--observe-http", action="store_true")
    check = actions.add_parser("preflight")
    check.add_argument("directory", nargs="?", type=Path, default=HERE)
    check.add_argument("--observe-http", action="store_true")
    run = actions.add_parser("run")
    run.add_argument("--execute", action="store_true", required=True)
    run.add_argument("--reviewed-policy-sha256", required=True)
    run.add_argument("--system-output", action="store_true")
    run.add_argument("--gpu1-ubatch", action="store_true")
    run.add_argument("--observe-hq", action="store_true")
    run.add_argument("--observe-http", action="store_true")
    for action in (pack, check, run):
        action.add_argument("--no-speculation-ab", action="store_true")
    args = parser.parse_args()
    if args.action == "run":
        return execute(HERE, args.reviewed_policy_sha256, system_output=args.system_output, gpu1_ubatch=args.gpu1_ubatch,
                       observe_hq=args.observe_hq, observe_http=args.observe_http, no_speculation_ab=args.no_speculation_ab)
    inspect = stage if args.action == "stage" else verify_bundle
    files = inspect(args.directory.absolute(), observe_http=args.observe_http, no_speculation_ab=args.no_speculation_ab)
    _, _, binary_sha = bundle_spec(args.observe_http, args.no_speculation_ab)
    arms = no_speculation_arms() if args.no_speculation_ab else ubatch_arms(True) if args.observe_http else ARMS
    print(json.dumps(dict(files=files, gateway_sha256=binary_sha, policy_sha256=planning.POLICY,
                          concurrency=64, count=planning.STAGES["short"][0], arm_env=arms)))


if __name__ == "__main__":
    main()
