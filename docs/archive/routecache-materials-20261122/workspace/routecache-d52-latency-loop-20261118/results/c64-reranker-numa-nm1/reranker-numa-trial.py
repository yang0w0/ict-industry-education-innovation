"""Run one locked, native D52 reranker affinity comparison."""

import argparse
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sys

import planning_defer_trial as defer
import planning_policy_trial as planning
from planning_defer_report import NO_SPEC_ENV, TIMING_ENV


ROOT = Path(__file__).resolve().parent
JOB = "latency-loop-nm1"
ALL_CPUS = tuple(range(208))
GPU1_CPUS = (*range(52, 104), *range(156, 208))
AFFINITY = {"a": ALL_CPUS, "b": GPU1_CPUS}
ARMS = {label: {defer.FLAG: "1", TIMING_ENV: "1", NO_SPEC_ENV: "0"} for label in AFFINITY}
SERVER_ARTIFACTS = tuple("extra-reranker-gpu1-512" + suffix
                         for suffix in (".log", "-attempt.json", "-cache"))
WARM_REFERENCE_SHA = "285d0e761639ecaaf3764a3e17d59a288556f7b03d975d7be9e3b3cd4c931218"


def maps(pid):
    prefixes = ("libllama.so", "libggml", "libmtmd.so", "libcuda.so", "libcudart.so", "libcublas.so")
    paths = set()
    with Path(f"/proc/{pid}/maps").open(encoding="utf-8") as stream:
        for line in stream:
            columns = line.rstrip("\n").split(maxsplit=5)
            if len(columns) == 6 and Path(columns[5]).name.startswith(prefixes):
                path = Path(columns[5])
                planning.require(path.is_absolute() and path.resolve(strict=True) == path,
                                 "A reranker shared library mapping is not canonical")
                paths.add(path)
    planning.require(any(path.name.startswith("libllama.so.") for path in paths) and
                     any(path.name.startswith("libggml-cuda.so.") for path in paths),
                     "Expected shared llama and CUDA backend mappings")
    return paths


def settings(extra):
    with extra.log.open(encoding="utf-8", errors="replace") as stream:
        prefix = stream.read(1024 * 1024)
    configured = re.findall(r"\bn_threads\s*=\s*(\d+),\s*n_threads_batch\s*=\s*(\d+)", prefix)
    http = re.findall(r"\busing\s+(\d+)\s+threads?\s+for\s+(?:the\s+)?HTTP\b|\bn_threads_http\s*=\s*(\d+)",
                      prefix, re.I)
    planning.require(set(configured) == {("8", "8")}, "Reranker CPU thread settings differ from the frozen 8/8")
    return dict(compute_threads=8, batch_threads=8, http_workers=sorted({int(a or b) for a, b in http}))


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
    save(f"{case.name}-ipc-preflight.safe.json",
         dict(tmpdir=str(tmp), ipc_paths_utf8_bytes=paths, ipc_limit=limit,
              passed=limit == 107 and max(paths.values()) <= limit))
    planning.require(limit == 107 and max(paths.values()) <= limit, "AIPerf IPC path exceeds 107 bytes")


def preserve_launch(root, case):
    for name in SERVER_ARTIFACTS:
        source, destination = root / name, case / name
        planning.require(source.exists() and not source.is_symlink() and not os.path.lexists(destination),
                         "The owned clone launch artifacts changed")
        source.rename(destination)


def window():
    from psutil import Process

    from extra_reranker import CUPTI_EXECUTABLE_SHA, CUPTI_MODEL_SHA, temporary_reranker
    from resident_reranker_position_trial import _reranker
    from reranker_position_evidence import compare_scores, monitor_class, probe_payloads, probe_scores

    comparison = {}
    comparison_key = secrets.token_bytes(32)

    def signature(proc):
        environment = proc.environ()
        planning.require(not any(key.startswith(("CUDA_INJECTION", "NV_INJECTION", "ROUTECACHE_CUPTI_"))
                                 for key in environment), "Profiling is forbidden in this comparison")
        state = json.dumps([proc.cmdline(), environment], sort_keys=True, ensure_ascii=True).encode()
        return hmac.new(comparison_key, state, hashlib.sha256).hexdigest()

    @contextmanager
    def ranker(campaign, root, source, label, case, config, save, capacity_guard, *, lock):
        verify_ipc_path(root, case, save)
        endpoint = _reranker(config)
        planning.require(not endpoint.get("api_key"), "Expected a private unauthenticated rerank endpoint")
        labels = list(planning.jsonlines(root / "inputs/main.labels.jsonl"))
        if label == "b":
            arm_metrics(planning.case_path(root, "a"), labels, save)
        payloads = list(probe_payloads(root / "inputs/main.jsonl", root / "inputs/main.labels.jsonl", endpoint["model"]))
        planning.require(len(payloads) == 8, "Expected eight frozen rerank score groups")
        expected = AFFINITY[label]
        requested = None if label == "a" else expected
        capacity_guard()
        with temporary_reranker(campaign, job_root=root, expected_root=source, gpu=1, ubatch=512,
                                cpu_affinity=requested) as extra:
            pid = extra.receipt["pid"]
            process = Process(pid)
            original_pid = extra.original["pid"]
            planning.require(tuple(sorted(Process(original_pid).cpu_affinity())) == ALL_CPUS and
                             tuple(extra.receipt["cpu_affinity"]) == expected,
                             "Trial or resident CPU affinity differs from its expected scope")
            assets = {key: extra.receipt[key] for key in ("executable_sha256", "model_sha256", "cwd")}
            planning.require(assets["executable_sha256"] == CUPTI_EXECUTABLE_SHA and
                             assets["model_sha256"] == CUPTI_MODEL_SHA,
                             "The trial reranker executable or model differs from cpt1")
            libraries = maps(pid)
            planning.require(libraries == maps(original_pid), "Trial and resident shared-library mappings differ")
            library_pins = {str(path): planning.sha(path) for path in sorted(libraries)}
            thread_settings = settings(extra)
            exec_signature = signature(process)
            identity = dict(assets=assets, library_pins=library_pins, thread_settings=thread_settings,
                            exec_signature=exec_signature, original_pid=original_pid)
            if label == "b":
                planning.require(identity == comparison["identity"], "Trial settings other than CPU affinity differ")

            def snapshot():
                _, _, proof = extra.verify(require_drained=True)
                data = proof["extra_reranker"]
                planning.require(proof["original_gpu_resident_models"] == 6 and
                                 tuple(sorted(process.cpu_affinity())) == expected and
                                 signature(process) == exec_signature and maps(pid) == libraries,
                                 "Runtime ranker settings or resident identities changed")
                return data

            start = snapshot()
            scores = []
            for _ in range(2):
                pass_scores = []
                for payload in payloads:
                    extra.drain()
                    pass_scores.append(probe_scores(campaign.request, endpoint["endpoint"], payload))
                scores.append(pass_scores)
            extra.drain()

            def score_parity(left, right):
                pairs = [(('A', 'B'), {'A': a, 'B': b}) for a, b in zip(left, right, strict=True)]
                return compare_scores(payloads, pairs)

            warmup = score_parity(*scores)
            if label == "b":
                reference = comparison["warm_scores"]
            else:
                prior = root.parent / "latency-loop-cpt1/reranker-cupti-score-parity.safe.json"
                planning.require(planning.sha(prior) == WARM_REFERENCE_SHA, "The frozen cpt1 warm scores differ")
                archived = planning.read(prior)["probes"]
                reference = [row["responses"]["A"] for row in archived]
            parity = score_parity(reference, scores[1])
            if label == "a":
                planning.require([row["payload_sha256"] for row in parity["probes"]]
                                 == [row["payload_sha256"] for row in archived],
                                 "Warm control probes differ from cpt1")
            save(f"{case.name}-scores.safe.json", dict(first_pass_vs_warm=warmup, warm_gate=parity,
                                                      reference="cpt1-native" if label == "a" else "a"))
            planning.require(parity["pass_"] is True, "Warm ranker score or ordering gate failed")
            if label == "a":
                comparison.update(identity=identity, warm_scores=scores[1])

            original_drain, original_monitor = campaign.drained, campaign.Monitor
            measured = {}

            def drained(*args, **kwargs):
                original_drain(*args, **kwargs)
                extra.drain()

            @contextmanager
            def observe(_seconds, guard):
                import fcntl
                from run_pair import LOCK

                planning.require(os.path.samestat(os.fstat(lock.fileno()), LOCK.stat()), "Performance lock changed")
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                measured["before_native"] = snapshot()
                yield guard
                drained()
                measured["after_native"] = snapshot()

            campaign.drained = drained
            campaign.Monitor = monitor_class(original_monitor, extra_name="reranker-gpu1-ubatch")
            try:
                yield observe
                drained()
                finish = snapshot()
            finally:
                campaign.drained, campaign.Monitor = original_drain, original_monitor
        preserve_launch(root, case)
        save(f"{case.name}/reranker-numa-lifecycle.safe.json",
             dict(affinity=list(expected), two_pass_score_groups=[8, 8], temporary_released=True,
                  identical_configured_cpu_threads=True, identity=identity, startup=extra.startup,
                  before_probes=start, after_drain=finish, **measured))

    return ranker


def arm_metrics(case, labels, save):
    from rerank_http_timing_report import summarize as report_http

    metrics, _, _, origins = planning.arm_report(case, labels, *planning.STAGES["short"], planning.POLICY)
    http = report_http(case, defer.NO_SPEC_SHA)
    cuts = defer.http_attempts(case)
    complete = (http["full_attempt_coverage"] is True and http["per_request_caller"]["coverage_complete"] is True and
                cuts["status"] == "observed" and cuts["attempts"] == http["expected_actual_attempts"] and
                cuts["cut_files_sha256"] == http["counter_cuts"]["files_sha256"] and
                all(cuts[lane] == http["lanes"][lane]["expected"] for lane in defer.LANES))
    save(f"{case.name}/reranker-http-timing.safe.json", http)
    save(f"{case.name}/reranker-numa-arm.safe.json", dict(native=metrics, attempts=cuts, complete_http=complete))
    planning.require(complete and all(metrics["checks"].values()), "Native/HTTP metering or structural gate failed")
    return metrics, origins, http


def summarize(root, labels, save):
    a, a_origins, a_http = arm_metrics(planning.case_path(root, "a"), labels, save)
    b, b_origins, b_http = arm_metrics(planning.case_path(root, "b"), labels, save)
    same_scope = all(a[field] == b[field] for field in ("input_sha256", "gateway_sha256", "residents_sha256",
                                                        "normalized_config_sha256", "seed_protocol", "points_after_prime"))
    planning.require(same_scope, "The two native windows do not share the exact frozen comparison scope")
    common = a_origins.keys() & b_origins.keys()
    p99 = [http["full_http_p99_lt_50ms"]["p99_ms"] for http in (a_http, b_http)]
    save("reranker-numa-trial.safe.json",
         dict(schema="routecache.reranker-numa-trial.v1", gateway_sha256=defer.NO_SPEC_SHA, affinity=AFFINITY,
              order=list(ARMS), arms={"a": {"native": a, "http": a_http}, "b": {"native": b, "http": b_http}},
              matched_scope=same_scope, common_origin_tpot_ms={"a": planning.timing(a_origins[k] for k in common),
                                                               "b": planning.timing(b_origins[k] for k in common)},
              numa_minus_control_http_p99_ms=p99[1] - p99[0] if None not in p99 else None,
              repeated=False, formal_acceptance=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewed-policy-sha256", required=True)
    args = parser.parse_args()
    planning.require(sys.platform == "linux" and ROOT.name == JOB and args.reviewed_policy_sha256 == planning.POLICY,
                     "Execute only the reviewed private D52 job")
    planning.require("RC_PRIMARY_VETO_MODE" not in os.environ, "Unexpected routing experiment environment")
    defer.verify_bundle(ROOT, no_speculation_ab=True)
    planning.run("short", defer.NO_SPEC_SHA, None, None, ROOT, system_output=True, short_arm_env=ARMS,
                 short_reranker=window(), short_reranker_lock=True, summary=summarize)


if __name__ == "__main__":
    main()
