"""Pure, fail-closed plan checks; command only reads plans and prints a receipt."""
import json
from pathlib import Path
import uuid
from assertion_driver import SUPPORTED, AssertionFailure, need


def validate(diagnostic, provision, c64, budget):
    steps = diagnostic["qdrant"]["steps"] + diagnostic["remaining_roles"]["steps"] + diagnostic["functional_steps"]
    need(sum(s["seconds"] for s in diagnostic["stages"]) == diagnostic["charge_seconds"] == 560, "diagnostic lifecycle mismatch")
    need(sum(diagnostic["functional_time_partition_seconds"].values()) == 120, "functional stage work omitted")
    need(len(diagnostic["qdrant"]["steps"]) == 101 and diagnostic["qdrant"]["HTTP_health"] == 1 and diagnostic["qdrant"]["HTTP_business"] == 100, "original101 altered")
    need(diagnostic["qdrant"]["start_count"] == 1 and diagnostic["qdrant"]["startup_and_health_inside_original200"] is True and diagnostic["qdrant"]["no_second_qdrant_restart"] is True, "hidden Qdrant restart/startup")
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
    need(sum(s["seconds"] for s in c64["per_arm_stages"]) == c64["arm_charge_seconds"] == 500 and c64["total_charge_seconds"] == 1000, "C64 lifecycle/reserve mismatch")
    profile = c64["profile"]
    need((profile["concurrency"], profile["workers"], profile["record_processors"], profile["issue_seconds"], profile["request_safety_cap"]) == (64, 8, 4, 60, 6000), "C64 native profile mismatch")
    need(c64["numeric_reporting"]["release_numerical_gate"] is False, "C64 short test regraded as release numerical gate")
    old = c64["C32_unchanged"]
    need(old["arms"] == 6 and old["issue_seconds_each"] == 600 and old["charge_each"] == 1300 and old["cleanup_each"] == 330 and old["charge_total"] == 7800, "C32 frozen lifecycle changed")
    b = budget["default_B"]
    need(b["all_new_charge"] == 230+560+7800+1000 == 9590, "new charge incorrect")
    need(budget["charged_before"] == 64912 and budget["unreserved_before"] == 5848 and budget["protected_before"] == 14640 and budget["C64_reserved_before"] == 1000, "starting budget mismatch")
    need(b["minimum_transfer_from_protected"] == b["unreserved_needed_excluding_C64"]-5848 == 2742, "insufficient transfer")
    need(b["charged_if_all_activated"] == 64912+b["all_new_charge"] == 74502 and b["protected_after_transfer"] == 11898 and b["charged_if_all_activated"]+b["protected_after_transfer"] == budget["total_ceiling"] == 86400, "protected/total budget breached")
    need(budget["new_reservation"] == budget["new_charge"] == 0, "offline preparation cannot mutate ledger")
    return {"passed": True, "HTTP_min": 131, "HTTP_max": 186, "default_transfer": 2742, "projected_total": 74502, "execution_admitted": False}


def load(here=None):
    here = here or Path(__file__).resolve().parent
    return [json.loads((here/name).read_text(encoding="utf-8")) for name in ("diagnostic-plan.json", "provision-plan.json", "c64-plan.json", "budget.json")]


if __name__ == "__main__":
    print(json.dumps(validate(*load()), ensure_ascii=False))
