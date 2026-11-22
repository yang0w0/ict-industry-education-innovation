"""Pure, fail-closed plan checks; command only reads plans and prints a receipt."""
import json
import hashlib
from pathlib import Path
import uuid
from assertion_driver import SUPPORTED, AssertionFailure, need
from prearm_contract import PREARM


def validate_provision(provision):
    need(provision.get("schema") == "routecache_owned_provision_plan_v2", "stale provisioning schema")
    phases = ["diag01", "c32-p1-d", "c32-p1-g", "c32-p2-g", "c32-p2-d", "c32-p3-d", "c32-p3-g", "c64-d", "c64-g"]
    need(provision.get("phase_order") == phases and provision.get("phase_count") == 9 and provision.get("volume_count") == 18, "full nine-phase group required")
    binding = provision.get("layout_binding", {})
    need(binding.get("path") == "../layout/volume-plan.json", "unbound layout path")
    raw = (Path(__file__).resolve().parent / binding["path"]).read_bytes()
    need(binding.get("bytes") == len(raw) and binding.get("sha256") == hashlib.sha256(raw).hexdigest(), "layout binding drift")
    layout = json.loads(raw)
    targets = provision.get("targets", [])
    need(len(targets) == 18 and layout["phase_order"] == phases and len(layout["volumes"]) == 18, "eighteen independent targets required")
    expected_sizes = [(255,31),(255,63),(511,127),(511,127),(255,63),(255,63),(511,127),(127,31),(255,63)]
    expected_roles = ["pilot", "D", "G", "G", "D", "D", "G", "C64-D", "C64-G"]
    keys = ("phase_id", "role", "kind", "virtual_bytes", "backing_name", "mount_name", "host_backing_eof_bytes", "conditional_host_allocation_bytes", "host_growth_gate_bytes")
    for target, actual in zip(targets, layout["volumes"]):
        need(all(target.get(k) == actual[k] for k in keys), "target differs from bound layout")
        need(target.get("virtual_mib") * 1024**2 == target["virtual_bytes"], "fractional/false MiB target")
        need(target["host_backing_eof_bytes"] == target["virtual_bytes"]+512, "fixed footer omitted")
        need(target["conditional_host_allocation_bytes"] == (target["host_backing_eof_bytes"]+4095)//4096*4096, "host allocation rounding omitted")
    for index, phase in enumerate(phases):
        rows = targets[index*2:index*2+2]
        need([v["kind"] for v in rows] == ["data", "report"] and all(v["phase_id"] == phase and v["role"] == expected_roles[index] for v in rows), "phase targets reused/misordered")
        need(tuple(v["virtual_mib"] for v in rows) == expected_sizes[index], "phase virtual target changed")
        if phase == "diag01":
            need(rows[0]["host_growth_gate_bytes"] <= 256*1024**2 and rows[1]["host_growth_gate_bytes"] <= 32*1024**2, "diagnostic gate raised")
        else:
            need(sum(v["host_growth_gate_bytes"] for v in rows) < 768*1024**2, "formal combined gate raised/exceeded")
    need(provision["total_virtual_mib"] == 3630 and provision["total_virtual_bytes"] == sum(v["virtual_bytes"] for v in targets) == 3630*1024**2, "group virtual total omitted")
    need(provision["total_host_backing_eof_bytes"] == sum(v["host_backing_eof_bytes"] for v in targets) and provision["conditional_total_host_allocation_bytes"] == sum(v["conditional_host_allocation_bytes"] for v in targets) == 3806404608, "group backing allocation omitted")
    gates = provision["capacity_gates"]
    need(gates["diagnostic"] == {"phase_id":"diag01", "data_bytes":256*1024**2, "report_bytes":32*1024**2}, "diagnostic gate changed")
    need(gates["formal_each_phase"] == {"combined_early_stop_bytes":768*1024**2, "combined_hard_stop_bytes":1024**3}, "formal gate changed")
    cleanup = provision.get("deferred_group_cleanup", {})
    need(cleanup.get("seconds") == 40 and cleanup.get("total_invocations_max") == 1 and cleanup.get("mutually_exclusive") is True, "unbudgeted repeated group cleanup")
    need(cleanup.get("claim_on") == ["provision_failure", "first_later_abort_after_successful_provision"] and cleanup.get("on_successful_provision") == "reserve_not_spent" and cleanup.get("retain_all_backing_files") is True, "unused attached volumes not covered")
    need(provision.get("require_whole_group_space_before_any_creation") is True, "partial space admission forbidden")


def validate(diagnostic, provision, c64, budget):
    steps = diagnostic["qdrant"]["steps"] + diagnostic["remaining_roles"]["steps"] + diagnostic["functional_steps"]
    need(sum(s["seconds"] for s in diagnostic["stages"]) == diagnostic["charge_seconds"] == 650, "diagnostic lifecycle mismatch")
    need(diagnostic["stages"][0] == {"id":"shared-prearm60", "seconds":60} and sum(s["seconds"] for s in diagnostic["stages"][1:])==590, "original diagnostic590 altered or free prearm")
    need(diagnostic.get("prearm")==c64.get("prearm")==budget.get("prearm")==PREARM, "shared60 prearm gates/clock altered")
    need(c64.get("prearm_inside_all_owned_startup195") is True and c64["C32_unchanged"].get("prearm_inside_original_startup195") is True, "native prearm billed outside original195")
    need(sum(diagnostic["functional_time_partition_seconds"].values()) == 120, "functional stage work omitted")
    need(len(diagnostic["qdrant"]["steps"]) == 101 and diagnostic["qdrant"]["HTTP_health"] == 1 and diagnostic["qdrant"]["HTTP_business"] == 100, "original101 altered")
    need(diagnostic["qdrant"]["start_count"] == 1 and diagnostic["qdrant"]["startup_and_health_inside_revised230"] is True and diagnostic["qdrant"]["no_second_qdrant_restart"] is True, "hidden Qdrant restart/startup")
    need(sum(s["controller_http_min"] for s in steps) == diagnostic["controller_HTTP"]["minimum"] == 131, "minimum HTTP count mismatch")
    need(sum(s["controller_http_max"] for s in steps) == diagnostic["controller_HTTP"]["maximum"] == 186, "maximum HTTP count mismatch")
    need(len({s["id"] for s in steps}) == len(steps), "duplicate step")
    nonce = uuid.UUID(diagnostic["nonce"])
    for step in steps:
        need(step["request"]["request_uuid"] == str(uuid.uuid5(nonce, step["id"])), "unbound request UUID")
        need(0 < step["timeout_seconds"] <= 10, "unbounded request")
        need(step["max_attempts"] == 1 or step["action"] in ("ready_owned_role", "wait_cache_stats"), "business retry forbidden")
        for rule in step.get("assertions", []) + step.get("extra_assertions", []):
            need(rule.get("op") in SUPPORTED, "unimplemented assertion")
    need(sum(s["seconds"] for s in provision["stages"]) == provision["charge_seconds"] == 230 and provision["HTTP_requests"] == 0 and provision["services_started"] == 0, "hidden provisioning cost/load")
    need(provision["stages"] == [{"id":"elevated_helper_create_format_mount_bind", "seconds":180}, {"id":"deferred_group_abort_cleanup_once", "seconds":40}, {"id":"accounting", "seconds":10}], "provision lifecycle/deferred cleanup mismatch")
    validate_provision(provision)
    need(sum(s["seconds"] for s in c64["per_arm_stages"]) == c64["arm_charge_seconds"] == 515 and c64["total_charge_seconds"] == 1030, "C64 lifecycle/reserve mismatch")
    profile = c64["profile"]
    need((profile["concurrency"], profile["workers"], profile["record_processors"], profile["issue_seconds"], profile["request_safety_cap"]) == (64, 8, 4, 60, 6000), "C64 native profile mismatch")
    need(c64["numeric_reporting"]["release_numerical_gate"] is False, "C64 short test regraded as release numerical gate")
    old = c64["C32_unchanged"]
    need(old["arms"] == 6 and old["issue_seconds_each"] == 600 and old["charge_each"] == 1315 and old["cleanup_each"] == 330 and old["charge_total"] == 7890, "C32 frozen lifecycle changed")
    b = budget["default_B"]
    need((b["provision"],b["real_diagnostic"],b["C32"],b["C64_original_reserve"])==(230,650,7890,1030), "budget components differ from actual stage plans")
    need(provision["external_A"]["minimum_transfer_if_explicitly_selected"]==2557 and budget["alternative_A_only_if_external_volumes_explicitly_selected"]["minimum_transfer"]==2807 and budget["alternative_A_only_if_external_volumes_explicitly_selected"]["status"]=="HISTORICAL_NOT_AUTHORIZED_FOR_THIS_NEW_GROUP", "external-A conditional budget stale")
    need(b["all_new_charge"] == 230+650+7890+1030 == 9800, "new charge incorrect")
    need(budget["charged_before"] == 65842 and budget["unreserved_before"] == 8540 and budget["protected_before"] == 10988 and budget["C64_reserved_before"] == 1030, "starting budget mismatch")
    need(b["minimum_transfer_from_protected"] == (b["unreserved_needed_excluding_C64"]-8540)+(b["C64_original_reserve"]-1030) == 230, "insufficient transfer")
    need(b["charged_if_all_activated"] == 65842+b["all_new_charge"] == 75642 and b["protected_after_transfer"] == 10758 and b["charged_if_all_activated"]+b["protected_after_transfer"] == budget["total_ceiling"] == 86400, "protected/total budget breached")
    need(budget["new_reservation"] == budget["new_charge"] == 0, "offline preparation cannot mutate ledger")
    return {"passed": True, "HTTP_min": 131, "HTTP_max": 186, "default_transfer": 230, "projected_total": 75642, "phases": 9, "volumes": 18, "virtual_mib": 3630, "group_cleanup_invocations_max": 1, "execution_admitted": False}


def load(here=None):
    here = here or Path(__file__).resolve().parent
    return [json.loads((here/name).read_text(encoding="utf-8")) for name in ("diagnostic-plan.json", "provision-plan.json", "c64-plan.json", "budget.json")]


if __name__ == "__main__":
    print(json.dumps(validate(*load()), ensure_ascii=False))
