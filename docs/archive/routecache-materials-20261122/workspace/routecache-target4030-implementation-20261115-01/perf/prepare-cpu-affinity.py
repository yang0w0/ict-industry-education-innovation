"""Prepare only a new C128 FULL_CACHE shared/disjoint ABBA diagnostic.

Original input/Mock/16-thread/16-slot settings and performance flags are fixed.
Actual owned-process binding is a separate root-operated --execute action.
"""
import argparse
import copy
from contextlib import ExitStack, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
from affinity_tools import affinity

SCHEMA = "target4030-cpu-affinity-diagnostic-v1"


def module_v2():
    spec = importlib.util.spec_from_file_location("cpu_affinity_closed_v2", HERE / "screen_v2.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare(args):
    v2 = module_v2()
    parent_root = Path(args.parent).resolve(strict=True)
    parent = v2.read(parent_root / "manifest.json")
    source = next(arm for arm in parent["arms"] if arm["arm"] == "B" and arm["concurrency"] == 128 and arm["scenario"] == "FULL_CACHE")
    source_path = parent_root / "configs" / (source["name"] + ".json")
    if v2.sha(source_path) != parent["config_sha256"][source["name"]]:
        raise ValueError("parent frozen C128 FULL config changed")
    config = v2.read(source_path)
    l3 = config["cache"]["l3"]
    assert l3["enabled"] and l3["mode"] == "enforce"
    assert l3["score"]["threshold"] == .92 and l3["score"]["margin"] == .08
    assert l3["max_concurrent_queries"] == l3["vector_store"]["search_concurrency"] == 16
    assert not l3["canonical_rerank_order"] and not l3["coalesce_profiles"]
    topology = affinity.WindowsAPI().topology()  # Read-only; no process setter.
    plan = affinity.build_balanced_plan(topology)
    plan_sha, tool_sha = affinity.digest(plan), v2.sha(affinity.__file__)
    original = v2.read(Path(parent["original_manifest"]))

    def four_windows(stage, threads=16, slots=16, feature=None):
        if stage != "cache-recheck" or threads != 16 or slots != 16 or feature:
            raise ValueError("CPU isolation is fixed to the original 16/16 profile")
        arms, configs, names = [], {}, [f"CPU_C128_FULL_ABBA_W{index}_{letter}_{'shared' if letter=='A' else 'disjoint'}" for index, letter in enumerate("ABBA", 1)]
        for index, letter in enumerate("ABBA", 1):
            profile = "shared" if letter == "A" else "disjoint"
            pair = (index - 1) // 2 + 1
            reference = names[0] if index == 2 else names[3] if index == 3 else None
            arm = dict(source, name=names[index - 1], arm=letter, reference=reference, sequence_global=index,
                       phase="cpu-affinity-diagnostic", module="M14_CPU", block="ABBA", block_index=1, order=index,
                       pair_id=f"CPU_C128_FULL_P{pair}", scene_pair_index=pair,
                       title=f"C128 FULL CPU {profile}; 16 threads/16 slots; descriptive only",
                       cpu_affinity_profile=profile, affinity_plan_sha256=plan_sha, affinity_tool_sha256=tool_sha)
            arms.append(arm)
            configs[arm["name"]] = copy.deepcopy(config)
        return original, arms, configs, {"t16_s16": v2.read(parent_root / "runtimes" / "t16_s16.json")}

    v2.design = four_windows
    blocked_calls = []

    def deny_runtime(*unused, **unused_kw):
        blocked_calls.append("unexpected runtime call")
        raise RuntimeError("CPU preparation attempted a forbidden process/network call")

    with ExitStack() as guards:
        for name in ("subprocess.Popen", "subprocess.run", "os.system", "socket.create_connection", "urllib.request.OpenerDirector.open"):
            guards.enter_context(mock.patch(name, side_effect=deny_runtime))
        with redirect_stdout(io.StringIO()):
            v2.prepare(SimpleNamespace(name=args.name, gateway=parent["gateway_binary"], source_receipt=parent["source_snapshot_path"],
                                      stage="cache-recheck", selection=None, feature=None, supersedes=None))
    root = v2.campaign_path(args.name)
    manifest, protocol = v2.read(root / "manifest.json"), v2.read(root / "protocol.json")
    v2.save(root / "affinity-topology.json", topology)
    v2.save(root / "affinity-plan.json", plan)
    v2.save(root / "preparation-no-runtime.json", {"subprocess_or_network_guard_calls": blocked_calls,
            "services_started": False, "go_started": False, "requests_sent": 0, "actual_affinity_set_calls": 0})
    protocol.update(schema=SCHEMA, stage="cpu-affinity-diagnostic", cells=[[128, "FULL_CACHE"]], windows=4,
                    cache_pairs_per_cell=2, order=[arm["name"] for arm in manifest["arms"]],
                    inference="two adjacent shared/disjoint pairs, ABBA; descriptive diagnostic only; no stable or target certification",
                    scope="new matched shared/disjoint contention diagnostic; historical unaffinitized data excluded as causal controls",
                    excluded_from_primary=True, excluded_from_final_8_pair_overall=True,
                    cpu_threads=16, parallel_slots=16, affinity_plan_sha256=plan_sha,
                    profiles=plan["profiles"], group_budgets=plan["groups"],
                    actual_affinity_observation="root binding receipts plus read-only child/process mask samples; missing proof UNKNOWN",
                    exclusive_host_cpu_claim=False,
                    failure="owned binding identity/mask mismatch or observed CPUs outside the planned group fails closed; unknown child sampling remains UNKNOWN",
                    activation="root schedules after its selected slot stage; explicit --execute only; no automatic stage start")
    v2.save(root / "protocol.json", protocol)
    manifest.update(schema=SCHEMA, stage="cpu-affinity-diagnostic", protocol_sha256=v2.sha(root / "protocol.json"),
                    primary_excluded=True, final_overall_excluded=True, affinity_plan=plan,
                    affinity_plan_sha256=plan_sha, affinity_tool_path=str(Path(affinity.__file__).resolve()), affinity_tool_sha256=tool_sha,
                    affinity_wrapper_path=str(Path(__file__).resolve()), affinity_wrapper_sha256=v2.sha(__file__),
                    parent_campaign=str(parent_root), parent_manifest_sha256=v2.sha(parent_root / "manifest.json"),
                    source_config_path=str(source_path), source_config_sha256=v2.sha(source_path),
                    frozen_status="PREPARED_CPU_AFFINITY_NOT_STARTED", exclusive_host_cpu_claim=False)
    for path in (Path(__file__), Path(affinity.__file__), root / "affinity-topology.json", root / "affinity-plan.json", root / "preparation-no-runtime.json"):
        manifest["artifacts"][str(path.resolve())] = v2.sha(path)
    v2.save(root / "manifest.json", manifest)
    print(json.dumps({"status": "PREPARED_CPU_AFFINITY_NOT_STARTED", "campaign": str(root), "windows": 4,
                      "profiles": [arm["cpu_affinity_profile"] for arm in manifest["arms"]],
                      "plan_sha256": plan_sha, "tool_sha256": tool_sha,
                      "manifest_sha256": v2.sha(root / "manifest.json"), "runtime_started": False}))


def sample_owned_affinity(arm, manifest, api):
    profile = arm.arm["cpu_affinity_profile"]
    plan = manifest["affinity_plan"]
    records, outside = [], False
    for role, process, _ in arm.processes:
        expected = plan["groups"][affinity.target_group(profile, role)]["mask"]
        try:
            authorization = affinity.capture_owned_popen(process, arm.processes, api, role)
            observed = affinity.apply_owned_tree(authorization, expected, dry_run=True, api=api)
            members = []
            for item in observed["members"]:
                actual = item["before_mask"]  # A real read-only GetProcessAffinityMask sample.
                subset = not (actual & ~expected)
                outside |= not subset
                members.append({"pid": item["pid"], "created_filetime_100ns": item["created_filetime_100ns"],
                                "parent_pid": item["parent_pid"], "sampled_actual_mask": actual,
                                "expected_mask": expected, "exact_full_group": actual == expected, "within_planned_group": subset})
            records.append({"role": role, "status": "OBSERVED", "members": members,
                            "child_inheritance_status": "OBSERVED_PROCESS_MASKS_ONLY; unsampled lifetimes/threads UNKNOWN"})
        except Exception as error:
            records.append({"role": role, "root_pid": process.pid, "status": "UNKNOWN", "error": str(error),
                            "child_inheritance_status": "UNKNOWN"})
    receipt = {"schema": SCHEMA, "at_utc": affinity.utc_now(), "profile": profile,
               "plan_sha256": manifest["affinity_plan_sha256"], "records": records,
               "any_observed_outside_planned_group": outside, "exclusive_host_cpu_claim": False}
    with (Path(arm.folder) / "affinity-samples.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(receipt, ensure_ascii=True) + "\n")
    if outside:
        raise RuntimeError("observed owned process escaped the frozen CPU group; diagnostic window rejected")
    return receipt


def bind_affinity_modules(v2, base_bind, root, manifest):
    hooks = {profile: affinity.make_start_hook(profile, manifest["affinity_plan"], manifest["affinity_plan_sha256"],
                                              manifest["affinity_tool_sha256"], dry_run=False)
             for profile in ("shared", "disjoint")}

    def owned_start(process, role, arm):
        hooks[arm.arm["cpu_affinity_profile"]](process, role, arm)

    runner, analyzer, pairing = base_bind(root, manifest, owned_start_hook=owned_start)
    api = affinity.WindowsAPI()
    sample = runner.Arm.sample

    def sample_with_actual_affinity(arm):
        result = sample(arm)
        sample_owned_affinity(arm, manifest, api)
        return result
    runner.Arm.sample = sample_with_actual_affinity
    return runner, analyzer, pairing


def run(args):
    if not args.execute:
        raise ValueError("root must explicitly pass --execute; preparation never binds processes")
    v2 = module_v2()
    root = v2.campaign_path(args.name)
    manifest = v2.read(root / "manifest.json")
    if manifest.get("schema") != SCHEMA or not manifest.get("primary_excluded") or not manifest.get("final_overall_excluded"):
        raise ValueError("not the independently frozen CPU contention diagnostic")
    parent = Path(manifest["parent_campaign"])
    if v2.sha(parent / "manifest.json") != manifest["parent_manifest_sha256"]:
        raise ValueError("parent manifest changed")
    ended, ledger = v2.read(parent / "runtime-ended.json"), v2.read(parent / "ledger.json")
    if not ended.get("complete") or ledger.get("completed") != 16 or ledger.get("quality") != "PASS":
        raise ValueError("cache02 is not completely closed with quality PASS")
    base_bind = v2.bind_modules
    v2.bind_modules = lambda root, manifest, owned_start_hook=None: bind_affinity_modules(v2, base_bind, root, manifest)
    v2.run(SimpleNamespace(name=args.name, execute=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepared = commands.add_parser("prepare", help="read-only topology + file-only ABBA freeze, no services/requests")
    prepared.add_argument("--parent", type=Path, required=True)
    prepared.add_argument("--name", default="affinity01")
    runtime = commands.add_parser("run", help="later explicit root execution; never invoked during preparation")
    runtime.add_argument("--name", default="affinity01")
    runtime.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    (prepare if args.command == "prepare" else run)(args)


if __name__ == "__main__":
    main()
