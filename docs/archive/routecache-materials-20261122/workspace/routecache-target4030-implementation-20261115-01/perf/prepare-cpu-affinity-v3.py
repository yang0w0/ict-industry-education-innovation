"""Fresh affinity03: bounded same-Popen startup recapture + measurement gate."""
import argparse
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import prepare_cpu_affinity_v2 as previous
from affinity_tools import affinity_v3 as affinity

SCHEMA = "target4030-cpu-affinity-diagnostic-v3"
previous.affinity = affinity
previous.previous.affinity = affinity
previous.SCHEMA = previous.previous.SCHEMA = SCHEMA


def prepare(args):
    v2 = previous.previous.module_v2()
    with redirect_stdout(io.StringIO()):
        previous.prepare(args)
    root = v2.campaign_path(args.name)
    manifest, protocol = v2.read(root / "manifest.json"), v2.read(root / "protocol.json")
    v2_tool = Path(affinity.previous.__file__).resolve()
    policy = {"max_attempts": 5, "admission_deadline_seconds": 2, "retry_interval_ms": 50,
              "exact_retry_reasons": sorted(affinity.TREE_CHANGE_ERRORS),
              "scope": "same retained Popen startup only; no process/window restart",
              "rollback_requirement": "actual readback restored every changed known-owned handle before retry",
              "unknown_or_other_error": "immediate fail closed",
              "synchronous_call_limit": "cannot forcibly interrupt Win32/rollback; late completion fails whole window; actual elapsed recorded"}
    gate = {"required": True, "first_request_source": "minimum integer start_ns of every requests-audited row",
            "binding_time_source": "aiperf final SUCCESS binding_complete_wall_ns",
            "comparison": "first_request_start_ns >= last_aiperf_binding_complete_wall_ns",
            "unknown_missing_or_earlier": "reject window after analysis, preserve original analysis/receipt, no pair admission"}
    protocol.update(startup_guard=policy, measurement_admission_guard=gate,
                    retry_policy="all four windows new; bounded same-Popen startup recapture is not a window restart; no inherited A")
    v2.save(root / "protocol.json", protocol)
    for path in (Path(__file__), v2_tool):
        manifest["artifacts"][str(path.resolve())] = v2.sha(path)
    manifest.update(affinity_wrapper_path=str(Path(__file__).resolve()), affinity_wrapper_sha256=v2.sha(__file__),
                    affinity_v2_tool_path=str(v2_tool), affinity_v2_tool_sha256=v2.sha(v2_tool),
                    startup_guard=policy, measurement_admission_guard=gate, protocol_sha256=v2.sha(root / "protocol.json"))
    for arm in manifest["arms"]:
        arm.update(affinity_wrapper_sha256=v2.sha(__file__), affinity_v2_tool_sha256=v2.sha(v2_tool),
                   startup_guard_required=True, startup_guard_policy_sha256=affinity.digest(policy))
    v2.save(root / "manifest.json", manifest)
    print(json.dumps({"status": "PREPARED_STARTUP_GUARD_V3_NOT_STARTED", "campaign": str(root), "windows": 4,
                      "inherited_windows": 0, "manifest_sha256": v2.sha(root / "manifest.json"),
                      "protocol_sha256": manifest["protocol_sha256"], "tool_sha256": manifest["affinity_tool_sha256"],
                      "wrapper_sha256": manifest["affinity_wrapper_sha256"], "runtime_started": False}))


def first_request_guard(rows, binding_receipts, processes):
    aiperf_pids = [record["pid"] for record in processes if record.get("name") == "aiperf"]
    finals = [row for row in binding_receipts if row.get("role") == "aiperf" and row.get("status") == "SUCCESS"]
    failures = [row for row in binding_receipts if row.get("role") == "aiperf" and row.get("status") == "FAIL_CLOSED"]
    starts = [row.get("start_ns") for row in rows]
    valid_starts = bool(starts) and all(type(value) is int and value > 0 for value in starts)
    binding = finals[-1] if finals else None
    binding_root = binding.get("root") if binding else None
    completed = binding.get("binding_complete_wall_ns") if binding else None
    checks = {"exactly_one_registered_aiperf": len(aiperf_pids) == 1,
              "exactly_one_final_success": len(finals) == 1, "no_final_startup_failure": not failures,
              "binding_is_actual_v3": bool(binding) and binding.get("schema") == affinity.SCHEMA and binding.get("dry_run") is False,
              "root_pid_matches": isinstance(binding_root, dict) and len(aiperf_pids) == 1 and binding_root.get("pid") == aiperf_pids[0],
              "binding_time_observed": type(completed) is int and completed > 0,
              "all_client_request_start_ns_observed": valid_starts,
              "startup_within_frozen_attempt_limit": bool(binding) and type(binding.get("startup_attempt_count")) is int and 1 <= binding["startup_attempt_count"] <= 5,
              "startup_within_admission_deadline": bool(binding) and type(binding.get("startup_elapsed_seconds")) in (int, float) and 0 <= binding["startup_elapsed_seconds"] <= 2}
    first = min(starts) if valid_starts else None
    checks["first_request_not_before_final_binding"] = first is not None and type(completed) is int and first >= completed
    return {"schema": SCHEMA, "status": "PASS" if all(checks.values()) else "FAIL", "checks": checks,
            "requests": len(rows), "first_request_start_ns": first, "last_aiperf_binding_complete_wall_ns": completed,
            "source": "audited client raw Unix request-start ns vs same-host startup bind-complete Unix ns; ordering only, no cross-process duration claim",
            "measurement_admitted": all(checks.values()), "window_or_process_restart": False}


def post_analysis_guard(root, arm, summary, rows):
    folder = root / "runs" / arm["name"]
    try:
        bindings = [json.loads(line) for line in (folder / "affinity-receipts.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        processes = json.loads((folder / "processes.json").read_text(encoding="utf-8"))
        guard = first_request_guard(rows, bindings, processes)
    except Exception as error:
        guard = {"schema": SCHEMA, "status": "FAIL", "measurement_admitted": False,
                 "checks": {"complete_startup_proof_readable": False}, "evidence_error": str(error),
                 "window_or_process_restart": False}
    originals = {}
    for filename in ("analysis.json", "receipt.json"):
        data = (folder / filename).read_bytes()
        target = folder / (filename[:-5] + "-before-startup-guard.json")
        with target.open("xb") as stream:
            stream.write(data)
        originals[filename] = {"sha256": hashlib.sha256(data).hexdigest(), "preserved_as": target.name}
    guard["originals"] = originals
    receipt = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    summary["startup_affinity_guard"] = guard
    summary.setdefault("audit", {})["startup_affinity_guard_violation"] = 0 if guard["measurement_admitted"] else 1
    receipt.update(startup_affinity_guard_status=guard["status"], measurement_admitted=guard["measurement_admitted"])
    if not guard["measurement_admitted"]:
        summary["status"] = "FAIL"
        summary["failure_stage"] = "startup_affinity_guard"
        receipt.update(state="failed", failure_stage="startup_affinity_guard", error="client request began before final binding or startup evidence is incomplete")
    for filename, value in (("startup-affinity-guard.json", guard), ("analysis.json", summary), ("receipt.json", receipt)):
        (folder / filename).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not guard["measurement_admitted"]:
        raise RuntimeError("window rejected: first request precedes final AIPerf binding or startup proof is missing")
    return summary, rows


def bind_affinity_modules(v2, base_bind, root, manifest):
    hooks = {profile: affinity.make_start_hook(profile, manifest["affinity_plan"], manifest["affinity_plan_sha256"],
                    manifest["affinity_tool_sha256"], expected_v2_tool_sha256=manifest["affinity_v2_tool_sha256"],
                    expected_base_tool_sha256=manifest["affinity_base_tool_sha256"], dry_run=False)
             for profile in ("shared", "disjoint")}

    def owned_start(process, role, arm):
        hooks[arm.arm["cpu_affinity_profile"]](process, role, arm)

    runner, analyzer, pairing = base_bind(root, manifest, owned_start_hook=owned_start)
    api, sample, analyze = affinity.WindowsAPI(), runner.Arm.sample, analyzer.analyze_arm

    def sampled(arm):
        result = sample(arm)
        previous.sample_owned_affinity(arm, manifest, api)  # read-only, no startup retry here.
        return result

    def analyzed(arm, labels, inputs):
        summary, rows = analyze(arm, labels, inputs)
        return post_analysis_guard(root, arm, summary, rows)
    runner.Arm.sample, analyzer.analyze_arm = sampled, analyzed
    return runner, analyzer, pairing


previous.bind_affinity_modules = bind_affinity_modules
previous.previous.bind_affinity_modules = bind_affinity_modules


def run(args):
    if not args.execute:
        raise ValueError("root must explicitly opt in; preparation never starts/binds a process")
    v2 = previous.previous.module_v2()
    manifest = v2.read(v2.campaign_path(args.name) / "manifest.json")
    if manifest.get("schema") != SCHEMA or not manifest.get("measurement_admission_guard", {}).get("required"):
        raise ValueError("not the fresh startup-guard v3 campaign")
    previous.run(args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepared = commands.add_parser("prepare")
    prepared.add_argument("--parent", type=Path, required=True)
    prepared.add_argument("--failed-campaign", type=Path, required=True)
    prepared.add_argument("--name", default="affinity03")
    runtime = commands.add_parser("run")
    runtime.add_argument("--name", default="affinity03")
    runtime.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    (prepare if args.command == "prepare" else run)(args)


if __name__ == "__main__":
    main()
