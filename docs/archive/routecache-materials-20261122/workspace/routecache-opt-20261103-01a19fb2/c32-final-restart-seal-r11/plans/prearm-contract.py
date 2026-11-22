"""Final finite prearm amendment, pure data only; never executes a scan."""
import copy


PREARM = {
    "shared_seconds": 60, "execution": "parallel_RAM_and_single_full_inventory",
    "RAM_stable_min_seconds": 30, "RAM_min_available_bytes": 14495514624,
    "RAM_latest_sample_max_age_seconds_at_prearm_completed": 2,
    "inventory_calls": 1, "inventory_call_max_seconds": 60,
    "memory_sampling": "continue through inventory completion, at least31 ordered samples, each gap<=2s",
    "deadline": "one absolute60s deadline from budget_started_unix_ns, no sequential90s or retry",
    "failure": "NO_GO, charge retained, no service activation, no retry/refund",
    "diagnostic": "separately charged60 before original590; phase_started_unix_ns equals prearm_completed_unix_ns",
    "native": "inside each original startup195; phase_started_unix_ns equals budget_started_unix_ns; all later offsets unchanged",
    "proof_fields": ["budget_started_unix_ns", "prearm_completed_unix_ns", "phase_started_unix_ns"]}


def apply_prearm_contract(diagnostic, c64, budget):
    diagnostic["stages"] = [s for s in diagnostic["stages"] if s["id"] != "shared-prearm60"]
    diagnostic["stages"].insert(0, {"id": "shared-prearm60", "seconds": 60})
    diagnostic["charge_seconds"] = 650
    diagnostic["prearm"] = copy.deepcopy(PREARM)
    c64["prearm"] = copy.deepcopy(PREARM)
    c64["prearm_inside_all_owned_startup195"] = True
    c64["C32_unchanged"]["prearm_inside_original_startup195"] = True
    b = budget["default_B"]
    b.update(real_diagnostic=650, all_new_charge=9800, unreserved_needed_excluding_C64=8770, C64_original_reserve=1030,
             minimum_transfer_from_protected=230, protected_after_transfer=10758,
             charged_if_all_activated=75642, unreserved_if_all_activated=0)
    a = budget["alternative_A_only_if_external_volumes_explicitly_selected"]
    a.update(diagnostic=605, minimum_transfer=2557, protected_after_transfer=12083,
             charged_if_all_activated=74317)
    budget["prearm"] = copy.deepcopy(PREARM)
    budget["superseded_2742_transfer"] = "revision03 preserves prior plan; final diagnostic adds45, eight native prearms share original180 startup"
