"""Pure full-group provisioning contract assembly; no volume or process APIs."""
import hashlib
import json
from pathlib import Path


def build_provision(layout_path=None):
    layout_path = layout_path or Path(__file__).resolve().parents[1] / "layout/volume-plan.json"
    raw = layout_path.read_bytes()
    layout = json.loads(raw)
    targets = []
    for row in layout["volumes"]:
        targets.append({key: row[key] for key in (
            "phase_id", "role", "kind", "virtual_bytes", "backing_name", "mount_name",
            "host_backing_eof_bytes", "conditional_host_allocation_bytes", "host_growth_gate_bytes")})
        targets[-1]["virtual_mib"] = row["virtual_bytes"] // (1024**2)
    return {
        "schema": "routecache_owned_provision_plan_v2", "status": "DRAFT_OFFLINE_NOT_ADMITTED",
        "default": "B_controller_prepares_once", "charge_seconds": 230,
        "stages": [
            {"id": "elevated_helper_create_format_mount_bind", "seconds": 180},
            {"id": "deferred_group_abort_cleanup_once", "seconds": 40},
            {"id": "accounting", "seconds": 10}],
        "HTTP_requests": 0, "services_started": 0,
        "scope": "all nine independent phases and eighteen NEW uniquely owned fixed VHD backing files in the bound layout; no host disk formatting or changes to other tasks",
        "layout_binding": {"path": "../layout/volume-plan.json", "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
        "phase_order": layout["phase_order"], "phase_count": 9, "volume_count": 18,
        "targets": targets, "total_virtual_mib": sum(v["virtual_mib"] for v in targets),
        "total_virtual_bytes": sum(v["virtual_bytes"] for v in targets),
        "total_host_backing_eof_bytes": sum(v["host_backing_eof_bytes"] for v in targets),
        "conditional_total_host_allocation_bytes": sum(v["conditional_host_allocation_bytes"] for v in targets),
        "capacity_gates": {
            "diagnostic": {"phase_id": "diag01", "data_bytes": 256*1024**2, "report_bytes": 32*1024**2},
            "formal_each_phase": {"combined_early_stop_bytes": 768*1024**2, "combined_hard_stop_bytes": 1024**3},
            "semantics": "Unchanged per-phase gates include actual backing footer and host allocation; fixed sizes are a planning bound, not a guarantee that the workload fits or a sampled continuous-capacity proof"},
        "deferred_group_cleanup": {
            "seconds": 40, "total_invocations_max": 1,
            "claim_on": ["provision_failure", "first_later_abort_after_successful_provision"],
            "mutually_exclusive": True, "on_successful_provision": "reserve_not_spent",
            "shared_deadline": "one absolute deadline for the entire remaining attached owned group; never per volume",
            "scope": "all still-attached owned volumes, including the sixteen unused volumes after a first-phase abort; exact manifest identity required",
            "phase_cleanup_relation": "normal phase_stop remains inside that phase original shared40; the provision reserve may clean only remaining attached owned volumes at the first abort, without repeating or extending any phase deadline",
            "normal_all_phases_complete": "all eighteen already detached by their own phases; unused reserve is not refunded",
            "overrun": "FAIL; retain exact attached/unexited manifest; no force-detach, extra40, retry, refund or free final teardown",
            "retain_all_backing_files": True},
        "immutable_geometry_and_write_confinement_required": True,
        "require_whole_group_space_before_any_creation": True,
        "failure": "charged230 remains; partial owned artifacts and all backing files retained; no second provisioning; original23archives/restoration maps untouched",
        "waiting_for_human_elevation": "first administrator coordinator entry and registration are inside180; activated controller cannot wait indefinitely for a dialog",
        "external_A": {"enabled_by_default": False, "condition": "administrator supplied and locked all eighteen bound volumes; controller performs no create/format/mount or helper activation outside diagnostic bind", "provision_new_charge": 0, "minimum_transfer_if_explicitly_selected": 2557, "external_preparation_time": "record source and actual/UNKNOWN; do not claim external preparation included in605"}}
