"""Run the locked D52 GPU1 512 reranker control and CUPTI observation pair."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import sys

import planning_defer_trial as defer
import planning_policy_trial as planning
from planning_defer_report import NO_SPEC_ENV, TIMING_ENV


ROOT = Path(__file__).resolve().parent
ARMS = {label: {defer.FLAG: "1", TIMING_ENV: "1", NO_SPEC_ENV: "0"}
        for label in ("control", "observed")}
TRACE = "cupti.jsonl"
LIBRARY = "reranker-cupti.so"
SERVER_ARTIFACTS = tuple("extra-reranker-gpu1-512" + suffix
                         for suffix in (".log", "-attempt.json", "-cache"))


def window():
    from psutil import Process

    from extra_reranker import (CUPTI_EXECUTABLE_SHA, CUPTI_MODEL_SHA, CuptiTrace, temporary_reranker)
    from resident_reranker_position_trial import _reranker
    from reranker_position_evidence import compare_scores, monitor_class, probe_payloads, probe_scores
    from scope import capture_scope

    control = {}

    @contextmanager
    def ranker(campaign, root, source, label, case, config, save, capacity_guard, *, lock):
        endpoint = _reranker(config)
        planning.require(not endpoint.get("api_key"), "Expected private unauthenticated rerank probes")
        payloads = list(probe_payloads(root / "inputs/main.jsonl", root / "inputs/main.labels.jsonl", endpoint["model"]))
        planning.require(len(payloads) == 8, "Expected eight frozen rerank probes")
        tracing = label == "observed"
        trace = CuptiTrace(root / LIBRARY, root / TRACE, secrets.token_hex(16)) if tracing else None
        capacity_guard()
        with temporary_reranker(campaign, job_root=root, expected_root=source, gpu=1, ubatch=512, cupti=trace) as extra:
            assets = {key: extra.receipt[key] for key in ("executable_sha256", "model_sha256", "cpu_affinity", "cwd")}
            planning.require(assets["executable_sha256"] == CUPTI_EXECUTABLE_SHA and
                             assets["model_sha256"] == CUPTI_MODEL_SHA,
                             "The trial executable or model differs from the frozen reranker")
            if not tracing:
                environment = Process(extra.receipt["pid"]).environ()
                planning.require(not any(key.startswith(("CUDA_INJECTION", "NV_INJECTION", "ROUTECACHE_CUPTI_"))
                                         for key in environment), "Unexpected profiling in the native control")
            identity = (assets, extra.argv, extra.original["pid"])
            for payload in payloads:
                extra.drain()
                probe_scores(campaign.request, endpoint["endpoint"], payload)
            scores = []
            for payload in payloads:
                extra.drain()
                scores.append(probe_scores(campaign.request, endpoint["endpoint"], payload))
            extra.drain()
            if tracing:
                planning.require(control["identity"] == identity, "The two 512 clone templates differ")
                pairs = [(('A', 'B'), {'A': a, 'B': b}) for a, b in zip(control["scores"], scores, strict=True)]
                parity = compare_scores(payloads, pairs)
                save("reranker-cupti-score-parity.safe.json", parity)
                planning.require(parity["pass_"] is True, "CUPTI changed the eight probe scores or ordering")
            else:
                control.update(identity=identity, scores=scores)
            capacity_guard()
            original_drain, original_monitor = campaign.drained, campaign.Monitor

            def drained(*args, **kwargs):
                original_drain(*args, **kwargs)
                extra.drain()

            @contextmanager
            def observe(_seconds, guard):
                with capture_scope(campaign, extra, case, lock=lock, ingress_exclusive=True):
                    yield guard

            campaign.drained = drained
            campaign.Monitor = monitor_class(original_monitor, extra_name="reranker-gpu1-ubatch")
            try:
                yield observe if tracing else None
                drained()
                _, _, proof = extra.verify(require_drained=True)
            finally:
                campaign.drained, campaign.Monitor = original_drain, original_monitor
        # The transient registration has been removed and the owned process has exited.
        # Save each arm's fresh launcher files before the next identical 512 launch.
        for name in SERVER_ARTIFACTS:
            path, target = root / name, case / name
            planning.require(path.exists() and not path.is_symlink() and not os.path.lexists(target),
                             "The owned clone launcher artifacts changed")
            path.rename(target)
        save(f"{case.name}/reranker-cupti-lifecycle.safe.json",
             dict(tracing=tracing, startup=extra.startup, assets=assets, temporary=proof["extra_reranker"],
                  warm_probes=len(payloads), score_probes=len(scores), temporary_released=True,
                  retained_originals=proof["original_gpu_resident_models"], launcher_artifacts=list(SERVER_ARTIFACTS)))

    return ranker


def summarize(root, _labels, save):
    from cupti_report import report
    from rerank_http_timing_report import summarize as report_http

    control, observed = [planning.case_path(root, label) for label in ARMS]
    http = {label: report_http(case, defer.NO_SPEC_SHA)
            for label, case in zip(ARMS, (control, observed), strict=True)}
    for label, case in zip(ARMS, (control, observed), strict=True):
        save(f"{case.name}/reranker-http-timing.safe.json", http[label])
    alignment = report(observed, root / TRACE, observed / "scope.json")
    save("reranker-cupti-alignment.safe.json", alignment)
    keys = ("expected_actual_attempts", "full_attempt_coverage", "http_ms_observed", "observed_terminal_status",
            "full_http_p99_lt_50ms", "admission_queue_to_submit_ms_observed")
    thresholds = [arm["full_http_p99_lt_50ms"] for arm in http.values()]
    delta = (thresholds[1]["p99_ms"] - thresholds[0]["p99_ms"]
             if all(value["eligible"] for value in thresholds) else None)
    save("reranker-cupti-trial.safe.json",
         dict(schema="routecache.reranker-cupti-trial.v1", order=list(ARMS), gateway_sha256=defer.NO_SPEC_SHA,
              native_count=planning.STAGES["short"][0], concurrency=64, port=18193, batch=512, ubatch=512,
              arms={label: {key: arm[key] for key in keys} for label, arm in http.items()},
              observed_minus_control_http_p99_ms=delta, repeated=False,
              alignment_checks=alignment["checks"], attribution_counts=alignment["attribution_counts"],
              trace_integrity=alignment["integrity"], trace_footer=alignment["activity_footer"],
              formal_acceptance=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewed-policy-sha256", required=True)
    parser.add_argument("--library-sha256", required=True)
    parser.add_argument("--confirm-exclusive-ingress", action="store_true", required=True)
    args = parser.parse_args()
    planning.require(sys.platform == "linux" and args.reviewed_policy_sha256 == planning.POLICY,
                     "Execute on D52 only with the frozen reviewed policy")
    planning.require("RC_PRIMARY_VETO_MODE" not in os.environ and not os.path.lexists(ROOT / TRACE),
                     "The job or routing environment is not fresh")
    library = ROOT / LIBRARY
    planning.require(library.resolve(strict=True) == library and library.is_file() and
                     planning.sha(library) == args.library_sha256, "The built CUPTI library differs")
    defer.verify_bundle(ROOT, no_speculation_ab=True)
    planning.run("short", defer.NO_SPEC_SHA, None, None, ROOT, system_output=True, short_arm_env=ARMS,
                 short_reranker=window(), short_reranker_lock=True, summary=summarize)


if __name__ == "__main__":
    main()
