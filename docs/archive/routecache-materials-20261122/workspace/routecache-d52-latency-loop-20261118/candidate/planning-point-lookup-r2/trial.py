"""Stage and report one C64 exact planning point-read comparison."""

import argparse
from functools import partial
import json
from pathlib import Path
import shutil
import sys


HERE = Path(__file__).resolve()
LOCAL_RUNNER = HERE.parents[2] / "runner"
if (LOCAL_RUNNER / "planning_policy_trial.py").is_file():
    sys.path.insert(0, str(LOCAL_RUNNER))

import planning_defer_trial as defer
import planning_policy_trial as planning
from rerank_http_timing_report import summarize as http_summary


SHA = "4146c2365e33dbd7fcce4e4e7b53e571477f5a8e6cdce5e6db17ddc6b54c7b76"
MODULES, _, _ = defer.bundle_spec(False, no_speculation_ab=True)
FLAG = "ROUTECACHE_PLANNING_POINT_LOOKUP"
ARMS = {
    name: {FLAG: mode, "ROUTECACHE_PLANNING_DEFER_RERANK": "1", "ROUTECACHE_RERANK_HTTP_TIMING": "1",
           "ROUTECACHE_RERANK_NO_SPECULATION": "0"}
    for name, mode in (("point-off", "0"), ("point-on", "1"))
}
EMPTY_DEPENDENCY = {"mode": "", "status": "", "gate": "", "caller_ns": None,
                    "gate_wait_ns": None, "shared_wait_ns": None, "work_ns": None,
                    "remaining_ns": None, "rpc_started": None, "rpc_done": None}


def verify(root):
    defer.name_check(root)
    manifest = planning.read(root / defer.MANIFEST)
    expected = set(MODULES) | {HERE.name, "state.py", "candidate.bin"}
    planning.require(set(manifest) == expected and manifest["candidate.bin"] == SHA, "Point trial inventory differs")
    for name, digest in manifest.items():
        path = root / name
        planning.require(path.is_file() and not path.is_symlink() and planning.sha(path) == digest,
                         f"Point trial source differs: {name}")
    return len(manifest)


def stage(root):
    defer.name_check(root)
    files = {name: LOCAL_RUNNER / name for name in MODULES}
    files.update({"state.py": defer.STATE, HERE.name: HERE,
                  "candidate.bin": HERE.parent / "local-verified/gateway-planning-point-lookup"})
    manifest = {name: planning.sha(path) for name, path in files.items()}
    planning.require(manifest["candidate.bin"] == SHA, "Point candidate differs")
    root.mkdir(mode=0o700)
    for name, source in files.items():
        shutil.copyfile(source, root / name)
    (root / defer.MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return verify(root)


def mapping(value):
    return value if isinstance(value, dict) else {}


def lookup_phase(event):
    phase = mapping(event.get("phase_segments")).get("cache_semantic_ms")
    return phase if planning.numeric(phase) and phase >= 0 else None


def phase_timing(times, expected):
    timing = planning.timing(times)
    return dict(timing, expected=expected, missing=expected - timing["n"], complete=expected == timing["n"])


def point_witness(accesses, correct, verified):
    marked, exact, abandoned = set(), set(), set()
    for index, event in accesses.items():
        observed = mapping(event.get("semantic_observation"))
        if "planning_point_hit" not in observed:
            continue
        marked.add(index)
        if (observed["planning_point_hit"] is not True or type(observed.get("v")) is not int or observed["v"] != 1
                or any(observed.get(name) != EMPTY_DEPENDENCY for name in ("embedding", "vector", "rerank"))):
            continue
        if (index not in verified and event.get("request_execution_lookup_abandoned") is True
                and event.get("request_execution_discarded_lookup_hit") is True
                and event.get("request_execution_abandoned_lookup_reason") == "verified_planning"
                and event.get("request_execution_selected_outcome") == "upstream"):
            abandoned.add(index)
        elif index in correct and index in verified and event.get("request_execution_lookup_abandoned") is not True:
            exact.add(index)
    return marked, exact, abandoned


def paired_phase_times(off, on):
    common = off.keys() & on.keys()
    paired = [index for index in common if off[index] is not None and on[index] is not None]
    coverage = dict(expected=len(common), paired=len(paired), missing=len(common) - len(paired),
                    missing_off=sum(off[index] is None for index in common),
                    missing_on=sum(on[index] is None for index in common),
                    complete=bool(common) and len(common) == len(paired))
    return ({name: phase_timing((values[index] for index in paired), len(common))
             for name, values in (("off", off), ("on", on))}, coverage)


def arm(root, label, labels):
    case = planning.case_path(root, label)
    receipt = planning.read(case / "planning-residents.json")
    env = receipt["gateway_env"]
    planning.require(all(env.get(key) == value for key, value in ARMS[label].items()), "Point mode was not observed")
    report = planning.arm_report(case, labels, *planning.STAGES["short"], planning.POLICY)
    rows = {row["session_num"]: row for row in planning.jsonlines(case / "requests-audited.jsonl")}
    accesses, unique = planning.access_rows(case / "gateway.log", rows)
    planning.require(unique and len(rows) == len(accesses) == report[0]["requests"], "Point lookup records are incomplete")
    arm_report, correct, verified, _ = report
    marked, exact, abandoned = point_witness(accesses, correct, verified)
    semantic_times = {index: lookup_phase(accesses[index]) for index, row in rows.items() if row["kind"] == "semantic"}
    l3 = {index for index in semantic_times if rows[index]["cache_status"] == "HIT" and rows[index]["cache_layer"] == "L3"}
    nonhit = semantic_times.keys() - l3
    hit_times = {index: semantic_times[index] for index in correct}
    point_timing = phase_timing((hit_times[index] for index in exact), len(exact))
    hit_timing = phase_timing(hit_times.values(), len(correct))
    arm_report["l3_hit_ms"] = phase_timing((semantic_times[index] for index in l3), len(l3))
    arm_report["l3_nonhit_ms"] = phase_timing((semantic_times[index] for index in nonhit), len(nonhit))
    arm_report["l3_lookup_missing"] = sum(phase is None for phase in semantic_times.values())
    arm_report["point_branch_marked"] = len(marked)
    arm_report["point_branch_abandoned"] = len(abandoned)
    arm_report["verified_without_embedding"] = len(exact)
    arm_report["verified_without_embedding_l3_ms"] = point_timing
    arm_report["correct_l3_phase_ms"] = hit_timing
    arm_report["checks"].update(point_marker_matches_verified_hit=marked == exact | abandoned,
                                point_phase_complete=point_timing["complete"],
                                correct_l3_phase_complete=hit_timing["complete"])
    arm_report["rerank_http"] = http_summary(case, SHA)
    return report, hit_times


def handoff_summary(root, captures):
    from primary_veto_report import handoff_window, paired_handoff
    from resident_primary_veto_trial import archived_events

    labels = root / "inputs/main.labels.jsonl"
    planning.require(planning.sha(labels) == planning.LABELS, "Handoff input labels changed")
    count, seconds = planning.STAGES["short"]
    arms = []
    for label in ARMS:
        case = planning.case_path(root, label)
        proof = captures[case.name]
        planning.require(planning.sha(proof["path"]) == proof["receipt"]["archive_sha256"], "Handoff archive changed")
        arms.append(handoff_window(case, labels, archived_events(proof["path"]),
                                   secret=proof["secret"], expected_clock=proof["expected_clock"],
                                   count=count, seconds=seconds))
    return {"off": arms[0][0], "on": arms[1][0], "common_origins": paired_handoff(*arms)}


def summarize(root, labels, save, *, captures=None):
    off, off_hits = arm(root, "point-off", labels)
    on, on_hits = arm(root, "point-on", labels)
    result = planning.pair_report(off, on, binary_sha=SHA)
    result["checks"].pop("observed_planning_gain")
    result["checks"]["exact_point_branch_observed_only_when_enabled"] = (
        off[0]["point_branch_marked"] == 0 and on[0]["verified_without_embedding"] > 0)
    timings, coverage = paired_phase_times(off_hits, on_hits)
    result["common_correct_l3_ms"] = timings
    result["common_correct_l3_coverage"] = coverage
    result["checks"]["common_correct_l3_phase_complete"] = coverage["complete"]
    if captures is not None:
        result["handoff"] = handoff_summary(root, captures)
    save("planning-point-trial.safe.json", result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("stage", "preflight"):
        sub.add_parser(name).add_argument("directory", type=Path)
    execute = sub.add_parser("run")
    execute.add_argument("--execute", action="store_true", required=True)
    execute.add_argument("--reviewed-policy-sha256", required=True)
    execute.add_argument("--observe-hq", action="store_true")
    args = parser.parse_args()
    if args.action in {"stage", "preflight"}:
        print((stage if args.action == "stage" else verify)(args.directory.resolve()))
    else:
        planning.require(sys.platform == "linux" and args.reviewed_policy_sha256 == planning.POLICY,
                         "Run the frozen policy only in the D52 private job")
        root = HERE.parent
        verify(root)
        ipc = root / "tmp/tmpaaaaaaaa/aiperf/dataset_manager_proxy_frontend.ipc"
        planning.require(len(str(ipc).encode("utf-8")) <= 107, "Use a shorter D52 job path for the AIPerf IPC socket")
        captures = {} if args.observe_hq else None
        planning.run("short", SHA, None, None, root, system_output=True, short_arm_env=ARMS,
                     short_handoff=captures, summary=partial(summarize, captures=captures))


if __name__ == "__main__":
    main()
