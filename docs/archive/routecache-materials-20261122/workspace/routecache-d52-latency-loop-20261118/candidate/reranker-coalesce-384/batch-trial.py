"""Run a locked C64 pair with identical native 512/512 and one coalescing switch."""

import argparse
from contextlib import contextmanager
from functools import partial
import os
from pathlib import Path
import secrets
import sys

from batch_stage import D52_JOB, GATEWAY_SHA, SCORE_REF, stage, verify
import planning_defer_trial as defer
import planning_policy_trial as planning
from planning_defer_report import NO_SPEC_ENV, TIMING_ENV


HERE = Path(__file__).resolve().parent
ARMS = {label: {defer.FLAG: "1", TIMING_ENV: "1", NO_SPEC_ENV: "0"} for label in ("a", "b")}
GATE = "reranker-batch-384-probes.safe.json"


def compare_warm(payloads, frozen, scores):
    from reranker_position_evidence import compare_scores

    if len(payloads) != len(frozen) or len(scores) != len(frozen):
        return {"pass_": False, "probes": []}
    paired = [(("A", "B"), {"A": old["responses"]["A"], "B": actual}) for old, actual in zip(frozen, scores, strict=True)]
    proof = compare_scores(payloads, paired)
    proof["pass_"] &= [row["payload_sha256"] for row in proof["probes"]] == [row["payload_sha256"] for row in frozen]
    return proof


def warm_measured(campaign, extra, endpoint, payloads, capacity_guard):
    from reranker_position_evidence import probe_scores

    for _ in range(2):
        scores = []
        for payload in payloads:
            capacity_guard()
            extra.drain()
            scores.append(probe_scores(campaign.request, endpoint, payload))
    extra.drain()
    return scores


def probe_before_pressure(root, endpoint, payloads, frozen, save, capacity_guard, launch, snapshot):
    from batch_probe import compare_probes, run_probes
    from batch_runtime import preserve_launch, split_witness

    evidence = {}
    for label in ARMS:
        mode = label == "b"
        destination = root / f"rb1-precheck-{label}"
        destination.mkdir(mode=0o700)
        capacity_guard()
        with launch(mode) as extra:
            before = snapshot(extra, enabled=mode)
            samples = run_probes(extra.campaign, extra, endpoint, payloads, capacity_guard)
            after = snapshot(extra, enabled=mode)
            split = split_witness(extra.log.read_bytes(), enabled=mode)
            reference = compare_warm(payloads, frozen, [row["scores"] for row in samples["warm"]])
        preserve_launch(root, destination)
        evidence[label] = dict(samples=samples, original_warm=reference, split=split,
                               launch=before, launch_retained=before == after, temporary_released=True)
        save(f"{destination.name}/probe.safe.json", evidence[label])
    parity = compare_probes(*(evidence[label]["samples"] for label in ARMS))
    a, b = (evidence[label] for label in ARMS)
    passed = (parity["passed"] is True and a["launch"]["identity"] == b["launch"]["identity"]
              and a["split"] is None and isinstance(b["split"], dict)
              and all(row["original_warm"]["pass_"] is True and row["launch_retained"] is True for row in evidence.values()))
    report = dict(schema="routecache.reranker-coalesce-384.probes.v1", passed=passed, parity=parity, arms=evidence)
    save(GATE, report)
    planning.require(passed, "Warm, complete long-input, first-cut or clone parity failed before either C64 window")
    return a["launch"]["identity"]


def trial_window(comparison, server_sha, proof):
    from batch_domain import audit_log
    from batch_runtime import preserve_launch, snapshot
    from extra_reranker import temporary_reranker
    from reranker_launch_trial import verify_ipc_path
    from reranker_position_evidence import monitor_class, probe_payloads
    from resident_reranker_position_trial import _reranker

    comparison_key = secrets.token_bytes(32)

    @contextmanager
    def window(campaign, root, source, label, case, config, save, capacity_guard):
        verify_ipc_path(root, case, save)
        endpoint = _reranker(config)
        planning.require(not endpoint.get("api_key") and endpoint["endpoint"].startswith("http://127.0.0.1:18193/"),
                         "Expected the owned unauthenticated loopback reranker")
        inputs = root / "inputs"
        payloads = list(probe_payloads(inputs / "main.jsonl", inputs / "main.labels.jsonl", endpoint["model"]))
        frozen = planning.read(root / SCORE_REF)["probes"]
        planning.require(len(payloads) == len(frozen) == 8, "Expected the eight frozen score groups")

        def launch(mode):
            return temporary_reranker(campaign, job_root=root, expected_root=source, gpu=1, ubatch=512,
                                      rb1=dict(enabled=mode, binary_sha256=server_sha))

        observe_clone = partial(snapshot, proof=proof, comparison_key=comparison_key)
        if label == "a":
            comparison["identity"] = probe_before_pressure(root, endpoint["endpoint"], payloads, frozen, save,
                                                           capacity_guard, launch, observe_clone)
            comparison["probe_verified"] = True
        enabled = label == "b"
        capacity_guard()
        with launch(enabled) as extra:
            started = observe_clone(extra, enabled=enabled)
            planning.require(started["identity"] == comparison["identity"], "Native clone differs from the probed template")
            warmed = warm_measured(campaign, extra, endpoint["endpoint"], payloads, capacity_guard)
            scores = compare_warm(payloads, frozen, warmed)
            save(f"{case.name}-warm.safe.json", scores)
            planning.require(scores["pass_"] is True, "Native clone warm scoring or ordering differs")
            original_drain, original_monitor = campaign.drained, campaign.Monitor
            offset = []

            def drained(*args, **kwargs):
                original_drain(*args, **kwargs)
                extra.drain()

            @contextmanager
            def observe_native(_seconds, guard):
                planning.require(not offset, "Expected exactly one native invocation per arm")
                drained()
                offset.append(extra.log.stat().st_size)
                yield guard

            campaign.drained = drained
            campaign.Monitor = monitor_class(original_monitor, extra_name="reranker-gpu1-rb1")
            try:
                yield observe_native
                drained()
                finished = observe_clone(extra, enabled=enabled)
                planning.require(started == finished and len(offset) == 1, "Native clone or clock cut changed")
                domain = audit_log(extra.log, offset[0], extra.log.stat().st_size)
                http = defer.http_attempts(case)
                reconciled = (domain["passed"] is True and http["status"] == "observed"
                              and domain["rerank_http_rows"] == http["attempts"])
                domain.update(counter_cut=http, all_observed_server_http_rows_reconciled=reconciled)
            finally:
                campaign.drained, campaign.Monitor = original_drain, original_monitor
        preserve_launch(root, case)
        save(f"{case.name}/reranker-rb1-lifecycle.safe.json",
             dict(launch=started, warm_groups=8, warm_parity=True, temporary_released=True, input_domain=domain))
        comparison.setdefault("domain_verified", {})[label.upper()] = reconciled
        planning.require(domain["passed"] is True, "Owned reranker log shows an invalid or unproved input lifecycle")

    return window


def summarize(root, labels, save, *, comparison):
    from batch_report import report

    cases = [planning.case_path(root, label) for label in ARMS]
    verified = True
    for case, label in zip(cases, ARMS, strict=True):
        receipt = planning.read(case / "reranker-rb1-lifecycle.safe.json")
        verified &= (receipt["temporary_released"] is True and receipt["warm_parity"] is True
                     and receipt["launch"]["identity"] == comparison["identity"]
                     and receipt["launch"]["startup"]["enabled"] is (label == "b"))
    value = report(*cases, labels, execution_verified=verified, probe_verified=comparison.get("probe_verified") is True,
                   domain_verified=comparison.get("domain_verified"))
    save("reranker-batch-384.safe.json", value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("stage", "preflight"):
        actions.add_parser(name).add_argument("directory", type=Path)
    run = actions.add_parser("run")
    run.add_argument("--execute", action="store_true", required=True)
    run.add_argument("--confirm-exclusive-ingress", action="store_true", required=True)
    run.add_argument("--reviewed-policy-sha256", required=True)
    run.add_argument("--server-sha256", required=True)
    args = parser.parse_args()
    if args.action in ("stage", "preflight"):
        print((stage if args.action == "stage" else verify)(args.directory.resolve()))
        return

    from batch_runtime import MODE_ENV, build_proof, profiler_free

    planning.require(sys.platform == "linux" and str(HERE) == str(D52_JOB)
                     and args.reviewed_policy_sha256 == planning.POLICY and MODE_ENV not in os.environ
                     and "RC_PRIMARY_VETO_MODE" not in os.environ and profiler_free(os.environ),
                     "Use the reviewed and unprofiled private Linux job")
    verify(HERE)
    proof = build_proof(HERE, args.server_sha256)
    comparison = {}
    planning.run("short", GATEWAY_SHA, None, None, HERE, system_output=True, short_arm_env=ARMS,
                 short_reranker=trial_window(comparison, args.server_sha256, proof),
                 summary=partial(summarize, comparison=comparison))


if __name__ == "__main__":
    main()
