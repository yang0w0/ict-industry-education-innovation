"""New full affinity02 attempt using birth-fenced ownership v2.

Frozen v1 files/campaign remain untouched. Import/prepare launches no runtime.
"""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import prepare_cpu_affinity as previous
from affinity_tools import affinity_v2 as affinity

SCHEMA = "target4030-cpu-affinity-diagnostic-v2"
previous.affinity = affinity  # This module instance only; frozen file untouched.
previous.SCHEMA = SCHEMA


def prepare(args):
    v2 = previous.module_v2()
    failed = Path(args.failed_campaign).resolve(strict=True)
    failed_manifest = v2.read(failed / "manifest.json")
    ended = v2.read(failed / "runtime-ended.json")
    if failed_manifest.get("stage") != "cpu-affinity-diagnostic" or ended.get("complete") is not False:
        raise ValueError("superseded campaign must be the closed failed CPU attempt")
    with redirect_stdout(io.StringIO()):
        previous.prepare(args)
    root = v2.campaign_path(args.name)
    manifest, protocol = v2.read(root / "manifest.json"), v2.read(root / "protocol.json")
    base_path = Path(affinity.base.__file__).resolve()
    for path in (Path(__file__), base_path, failed / "manifest.json", failed / "runtime-failure.json"):
        manifest["artifacts"][str(path.resolve())] = v2.sha(path)
    manifest.update(affinity_wrapper_path=str(Path(__file__).resolve()), affinity_wrapper_sha256=v2.sha(__file__),
                    affinity_base_tool_path=str(base_path), affinity_base_tool_sha256=v2.sha(base_path),
                    supersedes_failed_campaign=str(failed), supersedes_failed_manifest_sha256=v2.sha(failed / "manifest.json"),
                    inherited_windows=0, ownership_schema=affinity.SCHEMA)
    for arm in manifest["arms"]:
        arm.update(ownership_schema=affinity.SCHEMA, affinity_wrapper_sha256=v2.sha(__file__),
                   affinity_base_tool_sha256=v2.sha(base_path))
    protocol.update(ownership_schema=affinity.SCHEMA, supersedes_failed_campaign=str(failed), inherited_windows=0,
                    retry_policy="all four windows are new; old successful A is retained but never inherited or paired",
                    candidate_discovery="PPID is discovery only; exact QueryLimited GetProcessTimes birth fences every parent edge",
                    stale_candidate_policy="exclude only exact creation FILETIME older than its verified current parent; do not traverse its old branch; record PID/PPID/time/reason",
                    unknown_policy="unknown birth/rights/identity fails closed; psutil float creation time is diagnostic only",
                    failure_evidence="capture failures logged before authorization, including root/candidate PID/PPID, parent birth, requested rights and Win32 cause")
    v2.save(root / "protocol.json", protocol)
    manifest["protocol_sha256"] = v2.sha(root / "protocol.json")
    v2.save(root / "manifest.json", manifest)
    print(json.dumps({"status": "PREPARED_AFFINITY_V2_NOT_STARTED", "campaign": str(root), "windows": 4,
                      "inherited_windows": 0, "manifest_sha256": v2.sha(root / "manifest.json"),
                      "protocol_sha256": manifest["protocol_sha256"], "tool_sha256": manifest["affinity_tool_sha256"],
                      "wrapper_sha256": manifest["affinity_wrapper_sha256"], "base_tool_sha256": manifest["affinity_base_tool_sha256"],
                      "runtime_started": False}))


def sample_owned_affinity(arm, manifest, api):
    profile, plan = arm.arm["cpu_affinity_profile"], manifest["affinity_plan"]
    records, outside = [], False
    for role, process, _ in arm.processes:
        expected = plan["groups"][affinity.target_group(profile, role)]["mask"]
        try:
            authorization = affinity.capture_owned_popen(process, arm.processes, api, role)
            observed = affinity.apply_owned_tree(authorization, expected, dry_run=True, api=api)
            members = []
            for item in observed["members"]:
                actual, subset = item["before_mask"], not (item["before_mask"] & ~expected)
                outside |= not subset
                members.append({"pid": item["pid"], "created_filetime_100ns": item["created_filetime_100ns"],
                                "parent_pid": item["parent_pid"], "sampled_actual_mask": actual, "expected_mask": expected,
                                "exact_full_group": actual == expected, "within_planned_group": subset})
            records.append({"role": role, "status": "OBSERVED", "members": members,
                            "candidate_evidence": observed["candidate_evidence"],
                            "child_inheritance_status": "OBSERVED_PROCESS_MASKS_ONLY; unsampled lifetimes/threads UNKNOWN"})
        except Exception as error:
            records.append({"role": role, "root_pid": process.pid, "status": "UNKNOWN", "error": str(error),
                            "failure_evidence": getattr(error, "evidence", {"error_type": type(error).__name__}),
                            "child_inheritance_status": "UNKNOWN"})
    receipt = {"schema": SCHEMA, "at_utc": affinity.utc_now(), "profile": profile,
               "plan_sha256": manifest["affinity_plan_sha256"], "records": records,
               "any_observed_outside_planned_group": outside, "exclusive_host_cpu_claim": False}
    with (Path(arm.folder) / "affinity-samples.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(receipt, ensure_ascii=True) + "\n")
    if outside:
        raise RuntimeError("observed owned process escaped frozen CPU group; diagnostic window rejected")
    return receipt


def bind_affinity_modules(v2, base_bind, root, manifest):
    hooks = {profile: affinity.make_start_hook(profile, manifest["affinity_plan"], manifest["affinity_plan_sha256"],
                    manifest["affinity_tool_sha256"], expected_base_tool_sha256=manifest["affinity_base_tool_sha256"], dry_run=False)
             for profile in ("shared", "disjoint")}

    def owned_start(process, role, arm):
        hooks[arm.arm["cpu_affinity_profile"]](process, role, arm)

    runner, analyzer, pairing = base_bind(root, manifest, owned_start_hook=owned_start)
    api, sample = affinity.WindowsAPI(), runner.Arm.sample

    def sample_with_affinity(arm):
        result = sample(arm)
        sample_owned_affinity(arm, manifest, api)
        return result
    runner.Arm.sample = sample_with_affinity
    return runner, analyzer, pairing


previous.bind_affinity_modules = bind_affinity_modules


def run(args):
    if not args.execute:
        raise ValueError("root must explicitly pass --execute; preparation never binds processes")
    v2 = previous.module_v2()
    manifest = v2.read(v2.campaign_path(args.name) / "manifest.json")
    if manifest.get("schema") != SCHEMA or manifest.get("inherited_windows") != 0:
        raise ValueError("not a fresh full v2 CPU attempt")
    previous.run(args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepared = commands.add_parser("prepare", help="offline new four-window freeze; no process start/Set")
    prepared.add_argument("--parent", type=Path, required=True)
    prepared.add_argument("--failed-campaign", type=Path, required=True)
    prepared.add_argument("--name", default="affinity02")
    runtime = commands.add_parser("run", help="future explicit root execution only")
    runtime.add_argument("--name", default="affinity02")
    runtime.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    (prepare if args.command == "prepare" else run)(args)


if __name__ == "__main__":
    main()
