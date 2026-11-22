"""Independent read-only proposal review plus authorization-validation fixtures.

Fixtures never call execute/replace_one and cannot authorize any real target.
"""
from pathlib import Path
import copy
import hashlib
import importlib.util
import json
import os
import sys
import types
from unittest.mock import patch
import psutil

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
TASK = OUT.parent
BASE = TASK.parent
PREPARE = TASK / "prepare"


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fixture_review(script):
    spec = importlib.util.spec_from_file_location("_new_storage_validation_only", script)
    module = importlib.util.module_from_spec(spec)
    # Validation-only fixtures must not import the load runner or require its
    # private YAML environment. Any attempted execution dependency fails closed.
    def forbidden(*args, **kwargs):
        raise AssertionError("fixture must never call a real dispatch/inventory/action")
    bench_stub=types.ModuleType("bench");bench_stub.dispatch_guard=forbidden
    inventory_stub=types.ModuleType("storage_inventory");inventory_stub.inventory=forbidden;inventory_stub.utc=forbidden
    with patch.dict(sys.modules,{"bench":bench_stub,"storage_inventory":inventory_stub}):
        spec.loader.exec_module(module)
    folder = OUT / "storage-fixture-only"
    folder.mkdir(exist_ok=True)
    owned = (folder / "owned").resolve()
    owned.mkdir(exist_ok=True)
    primitive = folder / "fake-primitive-never-executed.py"
    primitive.write_text("# fixture hash only; never imported or executed\n", encoding="utf-8")
    module.HERE = folder
    module.PRIMITIVE = primitive
    module.PRIMITIVE_SHA = sha(primitive)
    save(folder / "initial-resources.json", {"inventory": {"roots": [{"root": str(owned)}]}})
    def row(name, identity, group):
        return {"path": str(owned / name), "root": str(owned), "links": 1,
                "physical_id": [7, identity], "sha256": str(group) * 64, "logical_bytes": 4}
    groups = []
    index = 1
    for group, count in [(1, 6), (2, 23)]:
        canonical = row(f"canonical-{group}.bin", index, group)
        index += 1
        targets = []
        for i in range(count):
            targets.append({"target": row(f"target-{group}-{i}.bin", index, group)})
            index += 1
        groups.append({"canonical": canonical, "replacements": targets})
    base = {"groups": groups, "exact_target_count": 29,
            "exact_targets": [r["target"]["path"] for g in groups for r in g["replacements"]]}
    results = []
    def check(name, mutate=None, auth_mutate=None, expect=True, refresh_targets=True):
        plan = copy.deepcopy(base)
        if mutate:
            mutate(plan)
        if refresh_targets:
            plan["exact_targets"] = [r["target"]["path"] for g in plan["groups"] for r in g["replacements"]]
        proposal = folder / "fixture-proposal.json"
        save(proposal, plan)
        auth = {"FIXTURE_ONLY_NOT_REAL_USER_AUTHORIZATION": True, "explicit_user_approved": True,
                "proposal_sha256": sha(proposal), "script_sha256": sha(script),
                "canonical_paths": [g["canonical"]["path"] for g in plan["groups"]],
                "authorized_targets": [r["target"]["path"] for g in plan["groups"] for r in g["replacements"]]}
        if auth_mutate:
            auth_mutate(auth)
        authorization = folder / "fixture-authorization.json"
        save(authorization, auth)
        try:
            module.validate_authorization(proposal, authorization)
            accepted, error = True, None
        except (ValueError, RuntimeError) as exc:
            accepted, error = False, str(exc)
        assert accepted == expect, (name, accepted, error)
        results.append({"case": name, "accepted": accepted, "expected": expect, "error": error})
    target = lambda p: p["groups"][0]["replacements"][0]["target"]
    check("positive-two-groups-exact29")
    check("missing-explicit-approval", auth_mutate=lambda a: a.update(explicit_user_approved=False), expect=False)
    check("stale-proposal-hash", auth_mutate=lambda a: a.update(proposal_sha256="0" * 64), expect=False)
    check("stale-script-hash", auth_mutate=lambda a: a.update(script_sha256="0" * 64), expect=False)
    check("extra-authorization-target", auth_mutate=lambda a: a["authorized_targets"].append("extra"), expect=False)
    check("count-metadata-mismatch", lambda p: p.update(exact_target_count=28), expect=False)
    check("exact-list-mismatch", lambda p: p.update(exact_targets=[]), expect=False, refresh_targets=False)
    check("target-root-escape", lambda p: target(p).update(path=str(folder / "outside.bin")), expect=False)
    check("unknown-root", lambda p: target(p).update(root=str(folder)), expect=False)
    check("unexpected-links", lambda p: target(p).update(links=2), expect=False)
    check("wrong-sha", lambda p: target(p).update(sha256="f" * 64), expect=False)
    check("wrong-size", lambda p: target(p).update(logical_bytes=5), expect=False)
    check("wrong-volume", lambda p: target(p).update(physical_id=[8, 50]), expect=False)
    check("duplicate-physical-identity", lambda p: target(p).update(physical_id=p["groups"][0]["canonical"]["physical_id"]), expect=False)
    check("canonical-target-case-alias", lambda p: target(p).update(path=p["groups"][0]["canonical"]["path"].upper()), expect=False)
    check("duplicate-target-path", lambda p: p["groups"][0]["replacements"][1]["target"].update(path=target(p)["path"]), expect=False)
    return results


def main():
    proposal = PREPARE / "storage-proposal.json"
    script = PREPARE / "apply-approved-storage.py"
    plan = read(proposal)
    assert sha(proposal) == "064fe3fd25cf359980ddf602d0968d9b9fba98048506c5d1303e55994fd12d14"
    roots = {Path(r["root"]).resolve() for r in read(PREPARE / "initial-resources.json")["inventory"]["roots"]}
    checks = []
    identities = set()
    for group in plan["groups"]:
        canonical = group["canonical"]
        for row in [canonical, *(r["target"] for r in group["replacements"])]:
            p = Path(row["path"])
            assert p.is_absolute() and Path(row["root"]).resolve() in roots and p.resolve().is_relative_to(Path(row["root"]).resolve())
            before = p.stat(follow_symlinks=False)
            assert not getattr(before, "st_file_attributes", 0) & 0x400
            assert [before.st_dev, before.st_ino] == row["physical_id"]
            assert before.st_nlink == row["links"] == 1 and before.st_size == row["logical_bytes"] and before.st_mtime_ns == row["mtime_ns"]
            assert tuple(row["physical_id"]) not in identities
            identities.add(tuple(row["physical_id"]))
            assert sha(p) == row["sha256"] == canonical["sha256"] and row["logical_bytes"] == canonical["logical_bytes"]
            assert sha(row["owner_window"]) == row["owner_window_sha256"] and sha(row["owner_close"]) == row["owner_close_sha256"]
            window, closed = read(row["owner_window"]), read(row["owner_close"])
            assert window.get("state") == "complete" and window.get("exit_code") == 0 and not window.get("failure") and not window.get("owned_children_still_alive")
            assert closed.get("process_exits") and not any(r.get("surviving_owned_pids") or r.get("unknown_owned_pids") for r in closed["process_exits"])
            process_checks = []
            for identity in row["historical_owned_identities"]:
                try:
                    process = psutil.Process(identity["pid"])
                    created = process.create_time()
                    assert abs(created - identity["create_time"]) >= .001 or not process.is_running(), identity
                    state = "PID_REUSED_ORIGINAL_EXITED" if abs(created - identity["create_time"]) >= .001 else "ORIGINAL_EXITED"
                except psutil.NoSuchProcess:
                    created, state = None, "PID_ABSENT_ORIGINAL_EXITED"
                process_checks.append({"pid": identity["pid"], "historical_create_time": identity["create_time"], "current_create_time": created, "state": state})
            after = p.stat(follow_symlinks=False)
            assert (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_nlink) == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_nlink)
            checks.append({"path": str(p), "sha256": row["sha256"], "physical_id": row["physical_id"], "bytes": row["logical_bytes"], "links": before.st_nlink,
                           "closure_hashes_unchanged": True, "process_checks": process_checks})
    assert len(identities) == len(checks) == 31 and sum(len(g["replacements"]) for g in plan["groups"]) == 29
    baseline = read(TASK / "retained-baseline.json")
    assert baseline["observed_correct_recoveries"] == 318 and baseline["historical_opportunities"] == 544 and baseline["unique_recovered_input_ids"] == 169
    for path, value in baseline["files"].items():
        assert sha(path) == value["sha256"]
    fixtures = fixture_review(script)
    source = script.read_text(encoding="utf-8")
    assert "primitive.HERE = HERE" in source and "Frozen baseline already differs; no target mutation" in source
    assert "7.5*1024**3" in source and "for canonical, rows in groups:" in source
    result = {"passed": True, "proposal": str(proposal), "proposal_sha256": sha(proposal), "executor_sha256": sha(script),
        "actual_file_entities": 31, "replacement_targets": 29, "groups": 2, "all_actual_SHA_fileID_size_mtime_links_checked": True,
        "all_closure_hashes_and_exact_PID_creation_not_alive": True, "retained_318_544_169_baseline_unchanged": True,
        "allocated_opportunity_bytes": sum(r["target"]["allocated_bytes"] for g in plan["groups"] for r in g["replacements"]),
        "fixture_count": len(fixtures), "fixtures": fixtures, "entities": checks,
        "static_notes": ["Original atomic no-delete-then-rename primitive remains SHA pinned.", "New primitive.HERE prevents appending old closure evidence.", "All closure/handle prechecks run before the first target mutation.", "Protected baseline is checked before dispatch and after application.", "Partial failures retain journal, completed targets and pending atomic state; no recursive deletion.", "Only a new exact29 user authorization can admit actual application; old exact21 approval does not apply."],
        "real_application_executed": False, "business_requests": 0}
    save(OUT / "storage-review.json", result)
    print(json.dumps({k: result[k] for k in ["passed", "proposal_sha256", "executor_sha256", "actual_file_entities", "replacement_targets", "allocated_opportunity_bytes", "fixture_count", "real_application_executed"]}))


if __name__ == "__main__":
    main()
