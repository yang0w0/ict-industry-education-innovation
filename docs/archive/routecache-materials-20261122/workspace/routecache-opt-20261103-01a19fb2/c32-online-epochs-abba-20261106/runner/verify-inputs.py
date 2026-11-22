"""Zero-load identity/spec check only. There is intentionally no activate command."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

HERE = Path(__file__).resolve().parent


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    spec_path = HERE / "preflight-spec.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    assert spec["order"] == ["A1", "B1", "B2", "A2"]
    assert all(row["native_role"] == "G" for row in spec["arm_layout"])
    assert spec["lifecycle"]["charge_seconds_per_arm"] * 4 == 5200
    assert spec["new_load_seconds"] == spec["ledger_writes"] == 0
    forecast = spec["forecast"]
    assert forecast["base_total_required_new_bytes"] == (
        4 * forecast["G_active_and_retained_each_bytes"]
        + forecast["report_metadata_reserve_bytes"]
        + forecast["single_archive_transient_bytes"]
    ) == 2418003526
    assert forecast["closed_archive_discount_bytes"] == 0
    records = [*spec["frozen_dependencies"], *spec["runtime_by_configuration"].values(), spec["mock"]]
    assert len({row["path"] for row in records}) == len(records)
    verified = []
    for record in records:
        path = Path(record["path"])
        actual = digest(path)
        if actual != record["sha256"] or path.stat().st_size != record["bytes"]:
            raise ValueError("Frozen input drift: " + str(path))
        verified.append(record)
    result = {
        "schema": "ABBA_spec_only_offline_input_verification_v1",
        "passed": True,
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "spec_sha256": digest(spec_path),
        "script_sha256": digest(Path(__file__)),
        "verified_input_count": len(verified),
        "verified_inputs": verified,
        "forecast_base_new_bytes": forecast["base_total_required_new_bytes"],
        "storage_admission": "ROOT_OWNS_CURRENT_FULL_INVENTORY_DECISION",
        "activation_interface_implemented": False,
        "actual_runner_topology_fixture_run": False,
        "scope": "identity/arithmetic/spec checks only; not execution admission or launcher validation",
        "services_started": 0,
        "network_calls": 0,
        "ledger_writes": 0,
        "new_load_seconds": 0,
    }
    (HERE / "offline-input-verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("passed", "verified_input_count", "forecast_base_new_bytes", "activation_interface_implemented", "services_started", "new_load_seconds")}))


if __name__ == "__main__":
    main()
