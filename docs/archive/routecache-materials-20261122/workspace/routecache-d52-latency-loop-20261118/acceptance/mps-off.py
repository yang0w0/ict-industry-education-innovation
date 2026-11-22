"""Independent supplemental MPS OFF audit for ctl-20261118-a."""

import argparse
import json
from pathlib import Path
import sys

from accept import BASELINE_SHA, INPUT_HASHES, INPUT_ROOT, MISSING, PROTOCOLS, Evidence, audit, digest
from mps_off_archive import CARDS, GPU_UUID, JOB, LEVELS, REMOTE, sha


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
COLLECTOR = HERE / "mps_off_archive.py"
PINNED_UPLOAD = {
    "run_pair.py": "e98bf1bcbba46cdcb9ce041895ef4eb9111a94052c41c1502359498d02a2680f",
    "state.py": "d14c7598d23853e6bda821ab96c2d0ed92534f97312c06f5ccf0f55522b9fbbe",
}
QUALITY_GATES = ("complete_records", "zero_transport_failures", "complete_measurements", "client_peak",
                 "native_lifecycle", "drained", "analysis_matches_requests", "native_client", "reuse_correct")


def physical_gpus(snapshot):
    if snapshot["gpu"]["exit"] != 0:
        return []
    result = []
    for row in snapshot["gpu"]["rows"]:
        index, model, uuid, memory, _, _, mode = map(str.strip, row.split(","))
        result.append(dict(index=int(index), model=model, uuid=uuid, memory_mib=int(memory), compute_mode=mode))
    return result


def record(ok, source, *, missing=False):
    return dict(status=MISSING if missing else ("PASS" if ok else "FAIL"), source=source)


def evaluate(root, archive=None):
    store = Evidence(root)
    plan = store.read("campaign-plan.json", dict)
    before = store.read("before.json", dict)
    after = store.read("after.json", dict)
    upload = store.read("upload-sha256.json", dict)
    cleanup = store.read("cleanup.json", dict)
    diagnostic = audit(root, diagnostic=True)
    if any(item is None for item in (plan, before, after, upload, cleanup)):
        return dict(job=JOB, scope="SUPPLEMENTAL_DIAGNOSTIC", status=MISSING, formal_acceptance=False,
                    missing=store.missing, invalid=store.invalid)

    hardware = physical_gpus(before)
    uuids = [gpu["uuid"] for gpu in hardware]
    config = before["current"]
    config_services = {row["name"]: row for row in config["services"]}
    mode_config_ok = (config == before["before_mps"] == after["current"] == after["before_mps"]
                      and config["mps_enabled"] is False and all(row["mps_env"] is False for row in config_services.values())
                      and all(config_services[name]["cuda"] == str(card) for name, card in CARDS.items()))
    original_hashes = before["hashes"]
    input_hashes = {name: original_hashes.get(INPUT_ROOT + name) for name in INPUT_HASHES}
    archive_hashes = archive.get("hashes", {}) if archive else {}
    supplemental_runtime = archive.get("runtime", {}) if archive else {}
    archived_windows = archive.get("windows", {}) if archive else {}
    archive_linked = bool(archive and archive.get("job") == JOB and archive.get("collector_sha256") == sha(COLLECTOR.read_bytes())
                          and all(archive_hashes.get(name) == diagnostic["sha256"].get(name) and digest(archive_hashes.get(name))
                                  for name in ("status.json", "spec.json", "campaign-plan.json", "upload-sha256.json", "before.json",
                                               "after.json", "cleanup.json", "matrix-result.json"))
                          and all(archive_hashes.get(name) == value for name, value in PINNED_UPLOAD.items())
                          and archive_hashes.get("gateway") == plan.get("gateway_sha256"))
    owners = archive.get("owners", {}) if archive else {}
    services = supplemental_runtime.get("services", {})
    expected_runtime = (archive_linked and digest(supplemental_runtime.get("native_runtime_sha256"))
                        and supplemental_runtime.get("physical_uuids") == uuids and supplemental_runtime.get("mps_enabled") is False
                        and set(services) == set(CARDS) | {"qdrant"}
                        and all(s["cuda"] == config_services[n]["cuda"] and s["args_sha256"] == config_services[n]["args_sha256"]
                                and s["mps_key_count"] == 0 for n, s in services.items()))
    engine_ok = []
    nvml_ok = []
    tiers = {}
    for level in LEVELS:
        pairs = diagnostic["tiers"][f"C{level}"]["pairs"]
        if len(pairs) != 1:
            return dict(job=JOB, scope="SUPPLEMENTAL_DIAGNOSTIC", status=MISSING, formal_acceptance=False,
                        missing=[f"C{level} requires one archived D/G pair"], invalid=[])
        (pair,) = pairs
        engines = pair["engines"]
        slot_bound = (pair["checks"].get("same_engines") is True and pair["checks"].get("runner_engine_post_guard") is True
                      and pair["native_slots"] == 128 and pair["observed_roles"] == ["D", "G"] and len(engines) == 4
                      and all(engine["args_sha256"] == config_services[f'vllm-{engine["port"]}']["args_sha256"]
                              and engine["gpu"] == str(CARDS[f'vllm-{engine["port"]}']) for engine in engines))
        engine_ok.append(slot_bound)
        arms = {}
        for role in "DG":
            arm = pair["arms"].get(role, {})
            name = f"{pair['pair']}-{role}"
            nvml = archived_windows.get(name)
            nvml_linked = bool(archive_linked and nvml and digest(archive_hashes.get(f"{name}/resources.jsonl"))
                               and all(archive_hashes.get(f"{name}/{file}") == diagnostic["sha256"].get(f"{name}/{file}")
                                       and digest(archive_hashes.get(f"{name}/{file}"))
                                       for file in ("analysis.json", "manifest.json", "native-result.json", "native/command.json"))
                               and archive_hashes.get(pair["pair"] + "-result.json") == diagnostic["sha256"].get(pair["pair"] + "-result.json"))
            engine_births = {(engine["pid"], engine["create_time"]) for engine in engines}
            window_ok = bool(nvml_linked and nvml["samples"] == nvml["valid_nvml"] > 0 and nvml["uuid_orders"] == [uuids]
                             and nvml["mps_context_samples"] == 0 and nvml["max_observation_gap_seconds"] <= 5
                             and engine_births.issubset({tuple(entry) for entry in nvml["service_process_births"]})
                             and all(owners.get(f'vllm-{engine["port"]}') == dict(pid=engine["pid"], created=engine["create_time"])
                                     for engine in engines))
            nvml_ok.append(window_ok)
            failed = [key for key in QUALITY_GATES if arm.get("checks", {}).get(key) is not True]
            arms[role] = dict(client_peak=arm.get("client_peak"), attempts=arm.get("attempts"), failure_counts=arm.get("failure_counts"),
                              metrics=arm.get("flat"), failed_quality_gates=failed, observed_nvml=nvml,
                              nvml_evidence=record(window_ok, f"{name}/resources.jsonl", missing=not nvml))
        tiers[f"C{level}"] = dict(pair=pair["pair"], order=pair["observed_roles"], engines=engines, native_slots=pair["native_slots"],
                                  arms=arms, usable_clean_comparator=slot_bound and all(not arm["failed_quality_gates"] for arm in arms.values()))

    evidence = {
        "closed_single_sweep": record(diagnostic["archive_complete"] and plan.get("id") == JOB
            and plan.get("levels") == list(LEVELS) and plan.get("repeats") == 1, "local hashes and independent D/G diagnostic"),
        "legacy_historical_runner": record(all(upload.get(name) == value for name, value in PINNED_UPLOAD.items())
            and diagnostic["effective_seed_protocol"] == "historical" and plan.get("gateway_sha256") == BASELINE_SHA
            and plan.get("engine") is None and plan.get("candidate_sha") is None and plan.get("overlay") == {}, "sealed upload and campaign plan"),
        "six_service_runtime_config": record(mode_config_ok, "before/after manager config digests and projected CUDA fields"),
        "six_service_live_env": record(False, "no per-process inherited environment snapshot for the eight windows", missing=True),
        "controller_boundaries": record(all(s["recognized_tasks"] == [] and s["gpu_clients"] == {"exit": 0, "rows": []}
            for s in (before, after)), "before/after process inventory and NVML compute inventory"),
        "controller_inside_windows": record(False, "legacy sampler does not record all controller processes", missing=True),
        "nvml_inside_windows": record(all(nvml_ok), "eight archived resource samplers", missing=len(archived_windows) < 8),
        "four_engine_identity": record(all(engine_ok), "all eight manifests, D/G post guards and verified base argument digests"),
        "observed_physical_gpus": record(physical_gpus(after) == hardware and [gpu["index"] for gpu in hardware] == [0, 1]
            and all(GPU_UUID.fullmatch(uuid) for uuid in uuids) and len(set(uuids)) == 2, "before/after physical GPU queries, not configured UUIDs"),
        "lock_and_original_project": record(before["performance_lock_busy"] is False and after["performance_lock_busy"] is True
            and cleanup["lock_released"] is True and cleanup["inventory_matches"] is True and before["boot"] == after["boot"]
            and original_hashes == after["hashes"] and input_hashes == INPUT_HASHES, "before/after snapshots, cleanup, sealed lock scope"),
        "remote_archive_identity": record(archive_linked, "closed directory SHA-256 reconciled against local transfers", missing=not archive),
        "canonical_runtime": record(expected_runtime, "closed job runtime.json and current MPS proof canonicalization",
                                    missing=not supplemental_runtime.get("native_runtime_sha256")),
        "effective_gateway_config": record(archive_linked and digest(archive_hashes.get("active.yaml")), "SHA-256 of frozen active.yaml",
                                           missing="active.yaml" not in archive_hashes),
    }
    core = [key for key in evidence if key not in ("six_service_live_env", "controller_inside_windows")]
    legacy_off_bound = all(evidence[key]["status"] == "PASS" for key in core)
    return dict(job=JOB, scope="SUPPLEMENTAL_DIAGNOSTIC", formal_acceptance=False,
                status="PASS" if legacy_off_bound else ("FAIL" if any(evidence[key]["status"] == "FAIL" for key in core) else MISSING),
                historical_off_verified=legacy_off_bound, strict_environment_equivalence=MISSING,
                clean_tiers=[name for name, value in tiers.items() if value["usable_clean_comparator"]], evidence_items=evidence, tiers=tiers,
                on_must_match=dict(hostname=before["hostname"], physical_uuids=uuids, hardware=hardware, native_slots=[32]*4,
                    native_runtime_sha256=supplemental_runtime.get("native_runtime_sha256"), gateway_config_sha256=archive_hashes.get("active.yaml"),
                    gateway_sha256=plan["gateway_sha256"], input_hashes=input_hashes, project_hashes=original_hashes,
                    seed_protocol=PROTOCOLS["historical"]), missing=store.missing, invalid=store.invalid,
                local_receipt_hashes=diagnostic["sha256"], archive_hashes=archive_hashes,
                archive_missing=archive.get("missing", []) if archive else [])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--off", type=Path, default=PROJECT / "results" / JOB)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    paths = [args.output] + ([args.archive] if args.collect else [])
    if any(p is None or p.resolve().parent != HERE or p.suffix != ".json" for p in paths):
        parser.error("write only new JSON receipts inside acceptance")
    if args.collect:
        if args.archive.resolve() == args.output.resolve() or any(p.exists() for p in paths):
            parser.error("collection requires two new, distinct JSON files")
        sys.path.insert(0, str(PROJECT / "analysis"))
        payload = COLLECTOR.read_bytes()
        try:
            from analyze_remote import collect

            archive = collect(REMOTE, payload)
        except (ImportError, OSError, RuntimeError) as exc:
            parser.exit(2, f"D52 read-only collection unavailable ({type(exc).__name__})\n")
        archive["collector_sha256"] = sha(payload)
        with args.archive.open("x", encoding="utf-8") as stream:
            json.dump(archive, stream, indent=2, allow_nan=False)
    else:
        archive = json.loads(args.archive.read_bytes()) if args.archive else None
    result = evaluate(args.off, archive)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(result["status"])
    return {"PASS": 0, "FAIL": 1, MISSING: 2}[result["status"]]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
