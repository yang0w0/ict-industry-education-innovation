"""Stage and report one C64 exact planning point-read comparison."""

import argparse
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


SHA = "de6b4565a3b5b5cdb9217a5f4b2beaf92e6efc1ee0a24f603fa506105bcb027f"
MODULES, _, _ = defer.bundle_spec(False, no_speculation_ab=True)
FLAG = "ROUTECACHE_PLANNING_POINT_LOOKUP"
ARMS = {
    name: {FLAG: mode, "ROUTECACHE_PLANNING_DEFER_RERANK": "1", "ROUTECACHE_RERANK_HTTP_TIMING": "1",
           "ROUTECACHE_RERANK_NO_SPECULATION": "0"}
    for name, mode in (("point-off", "0"), ("point-on", "1"))
}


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


def arm(root, label, labels):
    case = planning.case_path(root, label)
    receipt = planning.read(case / "planning-residents.json")
    env = receipt["gateway_env"]
    planning.require(all(env.get(key) == value for key, value in ARMS[label].items()), "Point mode was not observed")
    report = planning.arm_report(case, labels, *planning.STAGES["short"], planning.POLICY)
    rows = {row["session_num"]: row for row in planning.jsonlines(case / "requests-audited.jsonl")}
    accesses, unique = planning.access_rows(case / "gateway.log", rows)
    planning.require(unique and len(rows) == len(accesses) == report[0]["requests"], "Point lookup records are incomplete")
    exact, hit_times = set(), {}
    for index in report[1]:
        event = accesses[index]
        hit_times[index] = event.get("phase_segments", {}).get("cache_semantic_ms")
        embed = event.get("semantic_observation", {}).get("embedding")
        if index in report[2] and isinstance(embed, dict) and embed.get("status") == "" and "rpc_started" not in embed:
            exact.add(index)
    report[0]["verified_without_embedding"] = len(exact)
    report[0]["verified_without_embedding_l3_ms"] = planning.timing(hit_times[index] for index in exact)
    report[0]["rerank_http"] = http_summary(case, SHA)
    return report, hit_times


def summarize(root, labels, save):
    off, off_hits = arm(root, "point-off", labels)
    on, on_hits = arm(root, "point-on", labels)
    result = planning.pair_report(off, on, binary_sha=SHA)
    result["checks"].pop("observed_planning_gain")
    result["checks"]["exact_point_branch_observed_only_when_enabled"] = (
        off[0]["verified_without_embedding"] == 0 and on[0]["verified_without_embedding"] > 0)
    common = off_hits.keys() & on_hits.keys()
    result["common_correct_l3_ms"] = {name: planning.timing(values[index] for index in common)
                                       for name, values in (("off", off_hits), ("on", on_hits))}
    save("planning-point-trial.safe.json", result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("stage", "preflight"):
        sub.add_parser(name).add_argument("directory", type=Path)
    execute = sub.add_parser("run")
    execute.add_argument("--execute", action="store_true", required=True)
    execute.add_argument("--reviewed-policy-sha256", required=True)
    args = parser.parse_args()
    if args.action in {"stage", "preflight"}:
        print((stage if args.action == "stage" else verify)(args.directory.resolve()))
    else:
        planning.require(sys.platform == "linux" and args.reviewed_policy_sha256 == planning.POLICY,
                         "Run the frozen policy only in the D52 private job")
        root = HERE.parent
        verify(root)
        planning.run("short", SHA, None, None, root, system_output=True, short_arm_env=ARMS, summary=summarize)


if __name__ == "__main__":
    main()
