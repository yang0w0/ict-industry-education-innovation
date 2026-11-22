"""Compare two locked GPU1 reranker windows with the same CUPTI library."""

import argparse
from collections import Counter
from contextlib import contextmanager
from functools import partial
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sys

import planning_defer_trial as defer
import planning_policy_trial as planning
from planning_defer_report import NO_SPEC_ENV, TIMING_ENV


ROOT = Path(__file__).resolve().parent
JOB = "latency-loop-cl1"
LIBRARY = "reranker-cupti-cpu.so"
ARMS = {label: {defer.FLAG: "1", TIMING_ENV: "1", NO_SPEC_ENV: "0"} for label in ("a", "b")}
TRACES = {label: f"cl1-{label}.jsonl" for label in ARMS}
ALL_CPUS = list(range(208))
WARM_REFERENCE_SHA = "285d0e761639ecaaf3764a3e17d59a288556f7b03d975d7be9e3b3cd4c931218"
SERVER_ARTIFACTS = tuple("extra-reranker-gpu1-512" + suffix
                         for suffix in (".log", "-attempt.json", "-cache"))
TRACE_ENV = {"CUDA_INJECTION64_PATH", "ROUTECACHE_CUPTI_FILE", "ROUTECACHE_CUPTI_TOKEN",
             "ROUTECACHE_CUPTI_LATENCY", "ROUTECACHE_CUPTI_LAUNCH_API", "ROUTECACHE_CUPTI_LLAMA_CPU",
             "ROUTECACHE_CUPTI_LLAMA_PROVIDER", "LD_PRELOAD"}


def verify_ipc_path(root, case, save):
    import tempfile
    import zmq

    tmp = root / "tmp"
    planning.require(tmp.resolve(strict=True) == tmp == Path(tempfile.gettempdir())
                     == Path(os.environ["TMPDIR"]), "AIPerf TMPDIR differs from the private job")
    basename = "tmp" + "a" * len(next(tempfile._RandomNameSequence()))
    names = ("dataset_manager_proxy_backend.ipc", "dataset_manager_proxy_frontend.ipc")
    paths = {str(tmp / basename / "aiperf" / name):
             len(str(tmp / basename / "aiperf" / name).encode("utf-8")) for name in names}
    limit = zmq.IPC_PATH_MAX_LEN
    passed = limit == 107 and max(paths.values()) <= limit
    save(f"{case.name}-ipc-preflight.safe.json",
         dict(tmpdir=str(tmp), ipc_paths_utf8_bytes=paths, ipc_limit=limit, passed=passed))
    planning.require(passed, "AIPerf IPC path exceeds 107 bytes")


def compare_launch(process, workspace, comparison_key):
    environment = process.environ()
    expected = {key: value for key, value in workspace.items() if key in TRACE_ENV}
    actual = {key: value for key, value in environment.items() if key in TRACE_ENV}
    planning.require(actual == expected
                     and not any(key.startswith(("CUDA_INJECTION", "NV_INJECTION", "ROUTECACHE_CUPTI_"))
                                 and key not in expected for key in environment),
                     "The clone profiling environment differs from the owned launch")
    baseline = {key: value for key, value in environment.items() if key not in TRACE_ENV}
    signature = json.dumps([process.cmdline(), baseline], sort_keys=True, ensure_ascii=True).encode()
    return hmac.new(comparison_key, signature, hashlib.sha256).hexdigest()


def window(comparison):
    from psutil import Process

    from extra_reranker import CUPTI_EXECUTABLE_SHA, CUPTI_MODEL_SHA, CuptiTrace, temporary_reranker
    from resident_reranker_position_trial import _reranker
    from reranker_position_evidence import compare_scores, monitor_class, probe_payloads, probe_scores
    from scope import capture_scope

    comparison_key = secrets.token_bytes(32)

    @contextmanager
    def ranker(campaign, root, source, label, case, config, save, capacity_guard, *, lock):
        verify_ipc_path(root, case, save)
        endpoint = _reranker(config)
        planning.require(not endpoint.get("api_key"), "Expected a private unauthenticated rerank endpoint")
        if label == "b":
            labels = list(planning.jsonlines(root / "inputs/main.labels.jsonl"))
            comparison["a_report"] = arm_report(root, "a", labels, save)
        payloads = list(probe_payloads(root / "inputs/main.jsonl", root / "inputs/main.labels.jsonl",
                                      endpoint["model"]))
        planning.require(len(payloads) == 8, "Expected eight frozen rerank score groups")
        expanded = label == "b"
        trace = CuptiTrace(root / LIBRARY, root / TRACES[label], secrets.token_hex(16),
                           latency=False, launch_api=expanded, llama_cpu=expanded)
        capacity_guard()
        with temporary_reranker(campaign, job_root=root, expected_root=source, gpu=1, ubatch=512,
                                cupti=trace) as extra:
            process = Process(extra.receipt["pid"])
            original_pid = extra.original["pid"]
            assets = {name: extra.receipt[name] for name in ("executable_sha256", "model_sha256",
                                                            "cpu_affinity", "cwd", "cupti_library_sha256")}
            planning.require(assets["executable_sha256"] == CUPTI_EXECUTABLE_SHA
                             and assets["model_sha256"] == CUPTI_MODEL_SHA
                             and assets["cpu_affinity"] == ALL_CPUS
                             and sorted(Process(original_pid).cpu_affinity()) == ALL_CPUS,
                             "Trial or resident differs from the frozen reranker and full CPU mask")
            signature = compare_launch(process, extra.receipt["work_env"], comparison_key)
            identity = dict(assets=assets, launch_signature=signature, original_pid=original_pid)
            if expanded:
                planning.require(identity == comparison["identity"], "The two 512 clone templates differ")

            def snapshot():
                _, _, proof = extra.verify(require_drained=True)
                planning.require(proof["original_gpu_resident_models"] == 6
                                 and sorted(process.cpu_affinity()) == ALL_CPUS
                                 and compare_launch(process, extra.receipt["work_env"], comparison_key) == signature,
                                 "The owned clone or resident identities changed")
                return proof["extra_reranker"]

            start = snapshot()
            scores = []
            for _ in range(2):
                pass_scores = []
                for payload in payloads:
                    extra.drain()
                    pass_scores.append(probe_scores(campaign.request, endpoint["endpoint"], payload))
                scores.append(pass_scores)
            extra.drain()

            def parity(left, right):
                pairs = [(("A", "B"), {"A": a, "B": b}) for a, b in zip(left, right, strict=True)]
                return compare_scores(payloads, pairs)

            if expanded:
                reference = comparison["scores"]
            else:
                prior = root.parent / "latency-loop-cpt1/reranker-cupti-score-parity.safe.json"
                planning.require(planning.sha(prior) == WARM_REFERENCE_SHA, "The frozen cpt1 warm scores differ")
                archived = planning.read(prior)["probes"]
                reference = [row["responses"]["A"] for row in archived]
            warm = parity(reference, scores[1])
            if not expanded:
                planning.require([row["payload_sha256"] for row in warm["probes"]]
                                 == [row["payload_sha256"] for row in archived],
                                 "Warm control probes differ from cpt1")
            save(f"{case.name}-scores.safe.json", dict(first_pass_vs_warm=parity(*scores), warm_gate=warm,
                                                      reference="a" if expanded else "cpt1-native"))
            planning.require(warm["pass_"] is True, "Warm ranker score or ordering gate failed")
            if not expanded:
                comparison.update(identity=identity, scores=scores[1])
            capacity_guard()
            original_drain, original_monitor = campaign.drained, campaign.Monitor
            measured = {}

            def drained(*args, **kwargs):
                original_drain(*args, **kwargs)
                extra.drain()

            @contextmanager
            def observe(_seconds, guard):
                measured["before_native"] = snapshot()
                with capture_scope(campaign, extra, case, lock=lock, ingress_exclusive=True):
                    yield guard
                measured["after_native"] = snapshot()

            campaign.drained = drained
            campaign.Monitor = monitor_class(original_monitor, extra_name="reranker-gpu1-ubatch")
            try:
                yield observe
                drained()
                finish = snapshot()
            finally:
                campaign.drained, campaign.Monitor = original_drain, original_monitor
        for name in SERVER_ARTIFACTS:
            origin, target = root / name, case / name
            planning.require(origin.exists() and not origin.is_symlink() and not os.path.lexists(target),
                             "The owned clone launch artifacts changed")
            origin.rename(target)
        save(f"{case.name}/reranker-launch-lifecycle.safe.json",
             dict(temporary_released=True, mode="launch_and_cpu" if expanded else "kernel_only",
                  trace=trace.output.name, queued_submitted_enabled=False, identity=identity, startup=extra.startup,
                  before_probes=start, after_drain=finish, two_pass_score_groups=[8, 8], **measured))

    return ranker


def arm_report(root, label, labels, save):
    from cupti_report import report
    from rerank_http_timing_report import summarize as report_http

    case = planning.case_path(root, label)
    native, _, _, origins = planning.arm_report(case, labels, *planning.STAGES["short"], planning.POLICY)
    http = report_http(case, defer.NO_SPEC_SHA)
    cuts = defer.http_attempts(case)
    complete = (http["full_attempt_coverage"] is True and http["per_request_caller"]["coverage_complete"] is True
                and cuts["status"] == "observed" and cuts["attempts"] == http["expected_actual_attempts"]
                and cuts["cut_files_sha256"] == http["counter_cuts"]["files_sha256"]
                and all(cuts[lane] == http["lanes"][lane]["expected"] for lane in defer.LANES))
    alignment = report(case, root / TRACES[label], case / "scope.json")
    expanded = label == "b"
    footer = alignment["activity_footer"]
    trace_complete = (all(footer.get(name) == 0 for name in ("dropped", "invalid", "flush_errors"))
                      and all(footer.get(name) is False for name in ("truncated", "clock_step", "error"))
                      and not any(count for key, count in alignment["integrity"].items()
                                  if key.startswith(("activity_", "unexpected_", "invalid_kernel", "multiple_trace")))
                      and alignment["checks"]["owned_scope_clock_identity"]
                      and alignment["latency_enabled"] is False
                      and ("cuda_launch_api" in alignment) == expanded
                      and ("llama_cpu" in alignment) == expanded)
    save(f"{case.name}/reranker-launch-alignment.safe.json", alignment)
    save(f"{case.name}/reranker-http-timing.safe.json", http)
    save(f"{case.name}/reranker-launch-arm.safe.json",
         dict(native=native, attempts=cuts, complete_http=complete, trace_complete=trace_complete))
    planning.require(complete and all(native["checks"].values()), "Native/HTTP metering or structural gate failed")
    planning.require(trace_complete, "The owned CUPTI trace is incomplete or differs from its planned mode")
    return native, http, origins, alignment


def slow_tail(alignment):
    slow = sorted((row for row in alignment["samples"] if row["http_elapsed_ns"] >= 50_000_000),
                  key=lambda row: row["http_elapsed_ns"], reverse=True)
    samples = []
    for row in slow:
        sample = {key: row[key] for key in ("lane", "ordinal", "http_elapsed_ns", "queue_to_submit_ns",
                                           "attribution", "launch_api", "llama_cpu")}
        if row["attribution"] == "isolated_http_window":
            bounds = row["http_mono_bounds_ns"]
            sample.update(kernel_union_ns=row["kernel_union_ns"], kernel_envelope_ns=row["kernel_envelope_ns"],
                          http_start_to_first_kernel_ns={"low": row["kernel_start_ns"] - bounds["start_high"],
                                                         "high": row["kernel_start_ns"] - bounds["start_low"]})
        samples.append(sample)
    return dict(http_expected=alignment["http_expected"], http_at_least_50ms=len(slow),
                gpu_attribution_counts=dict(Counter(row["attribution"] for row in slow)),
                launch_status_counts=dict(Counter(row["launch_api"]["status"] for row in slow)),
                cpu_status_counts=dict(Counter(row["llama_cpu"]["status"] for row in slow)),
                samples=samples)


def summarize(root, labels, save, *, comparison):
    a, a_http, a_origins, a_alignment = comparison["a_report"]
    b, b_http, b_origins, b_alignment = arm_report(root, "b", labels, save)
    same_scope = all(a[field] == b[field] for field in ("input_sha256", "gateway_sha256", "residents_sha256",
                                                        "normalized_config_sha256", "seed_protocol", "points_after_prime"))
    planning.require(same_scope, "The two native windows do not share the exact frozen comparison scope")
    p99 = [http["full_http_p99_lt_50ms"]["p99_ms"] for http in (a_http, b_http)]
    common = a_origins.keys() & b_origins.keys()
    summaries = {}
    for label, native, http, alignment in (("a", a, a_http, a_alignment), ("b", b, b_http, b_alignment)):
        summaries[label] = dict(native=native, http=http,
                                alignment={key: value for key, value in alignment.items() if key != "samples"})
    save("reranker-launch-trial.safe.json",
         dict(schema="routecache.reranker-launch-trial.v1", order=list(ARMS), gateway_sha256=defer.NO_SPEC_SHA,
              modes={"a": "kernel_only", "b": "launch_and_cpu"}, matched_scope=same_scope, arms=summaries,
              observed_minus_kernel_only_http_p99_ms=p99[1] - p99[0] if None not in p99 else None,
              common_origin_tpot_ms={"a": planning.timing(a_origins[k] for k in common),
                                     "b": planning.timing(b_origins[k] for k in common)},
              slow_b=slow_tail(b_alignment), repeated=False, formal_acceptance=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewed-policy-sha256", required=True)
    parser.add_argument("--library-sha256", required=True)
    parser.add_argument("--confirm-exclusive-ingress", action="store_true", required=True)
    args = parser.parse_args()
    planning.require(sys.platform == "linux" and ROOT.name == JOB and args.reviewed_policy_sha256 == planning.POLICY,
                     "Execute only the reviewed private D52 job")
    planning.require("RC_PRIMARY_VETO_MODE" not in os.environ
                     and not any(os.path.lexists(ROOT / name) for name in TRACES.values()),
                     "The job or routing environment is not fresh")
    library = ROOT / LIBRARY
    planning.require(library.resolve(strict=True) == library and library.is_file()
                     and planning.sha(library) == args.library_sha256, "The built CUPTI library differs")
    defer.verify_bundle(ROOT, no_speculation_ab=True)
    comparison = {}
    planning.run("short", defer.NO_SPEC_SHA, None, None, ROOT, system_output=True, short_arm_env=ARMS,
                 short_reranker=window(comparison), short_reranker_lock=True,
                 summary=partial(summarize, comparison=comparison))


if __name__ == "__main__":
    main()
