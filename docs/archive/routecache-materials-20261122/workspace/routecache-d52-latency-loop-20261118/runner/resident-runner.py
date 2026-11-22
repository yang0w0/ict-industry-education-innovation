"""Normal C64 gateway tests reuse resident model services and never own them."""

from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit


def acceptance_plan(plan):
    if (plan["levels"], plan["repeats"], plan["seconds"], plan["seed_protocol"]) != ([64], 3, 60, "historical") or (
            type(plan["repeats"]) is not int or not plan.get("candidate_sha") or plan["engine"] is not None
            or any(plan.get(key) for key in ("data_disk", "diagnostic_only", "primary_veto", "engine_profile_from"))):
        raise ValueError("Resident acceptance requires three historical C64 pairs with the candidate and existing models")


def resident_evidence(proof, engines, *, owner, snapshot, boot_id):
    if (proof["gpu_resident_models"], proof["service_count"], proof["drained_at_probe"]) != (6, 7, True):
        raise ValueError("Resident acceptance requires exactly six idle model services and the resident vector service")
    services = {name: dict(row) for name, row in proof["services"].items()}
    for engine in engines:
        services[f"vllm-{engine['port']}"]["args_sha256"] = hashlib.sha256(json.dumps(engine["args"]).encode()).hexdigest()
    return dict(proof, hostname=snapshot["hostname"], host_boot_id=boot_id, observed_unix_ns=time.time_ns(),
                source_job=owner["source_job"], runtime_sha256=owner["retained_service_config_sha256"],
                services=services)


def measured_pair(plan, *, root, source, campaign, engines, runtime, iteration, pair, verify_pair, save):
    import psutil
    import yaml

    from planning_handoff import capture_handoff
    from planning_policy_trial import OUTPUT_RESERVE_BYTES, free_space, require, scoped_env
    from rerank_http_timing_report import TIMING_ENV, _timing_rows
    from resident_c64_stages import export_stages
    from resident_services import DATA_DISK

    original_window, original_native = campaign.run_window, campaign.native.run
    prefix = f"C64-{plan['id']}-r{iteration}"
    case = root / f"{prefix}-G"
    handoff, http_witness = {}, {}

    def window(concurrency, role, tag, seconds=60):
        require((concurrency, tag, seconds) == (64, f"{prefix}-{role}", 60) and role in ("D", "G"),
                "Unexpected resident acceptance window")
        verify_pair(campaign, runtime, runtime["gpu_uuids"], require_drained=True)
        with scoped_env(**{TIMING_ENV: "1" if role == "G" else None}):
            result = original_window(concurrency, role, tag, seconds)
        verify_pair(campaign, runtime, runtime["gpu_uuids"], require_drained=True)
        return result

    def native(cfg, role, inputs, out, concurrency, seconds, limit):
        if role == "D":
            return original_native(cfg, role, inputs, out, concurrency, seconds, limit)
        require(role == "G" and not http_witness and Path(out).parent == case
                and (concurrency, seconds, limit) == (64, 60, 20000),
                "Unexpected Gateway native acceptance arm")
        frontend = campaign.FRONTEND
        binary, config_path = root / "gateway", case / "gateway.yaml"
        args = [str(binary), "-config", str(config_path)]
        require(frontend is not None and frontend.poll() is None and frontend.args == args,
                "The owned acceptance gateway is missing")
        gateway = psutil.Process(frontend.pid)
        require(gateway.ppid() == os.getpid() and gateway.cmdline() == args
                and binary.samefile(Path(f"/proc/{gateway.pid}/exe"))
                and gateway.environ().get(TIMING_ENV) == "1",
                "The owned acceptance gateway did not enable HTTP timing")
        config = config_path.read_bytes()
        endpoint = urlsplit(yaml.safe_load(config)["cache"]["l3"]["reranker"]["endpoint"])
        require((endpoint.scheme, endpoint.netloc) == ("http", "127.0.0.1:18192"),
                "Acceptance rerank HTTP must target the original resident reranker")
        starts, _, _, _ = _timing_rows(case / "gateway.log")
        require(len(starts) == 1 and starts[0][0] == gateway.pid, "Gateway HTTP timing startup witness is missing")
        http_witness.update(pid=gateway.pid, process_start_time_seconds=str(starts[0][1]), timing_env_enabled=True,
                            gateway_config_sha256=hashlib.sha256(config).hexdigest())
        with capture_handoff(source, runtime, engines, case, seconds,
                             lambda: free_space(root, DATA_DISK, OUTPUT_RESERVE_BYTES), results=handoff) as guard:
            return original_native(cfg, role, inputs, out, concurrency, seconds, limit, guard=guard)

    campaign.run_window, campaign.native.run = window, native
    try:
        result = pair(plan, runtime["gpu_uuids"], runtime, 64, iteration, verify_set=verify_pair)
        for role in ("D", "G"):
            manifest = json.loads((root / f"{prefix}-{role}" / "manifest.json").read_bytes())
            require(manifest["engine_identities"] == engines and manifest["gateway_sha256"] == plan["candidate_sha"],
                    "The window did not use the frozen candidate and resident engines")
        save(f"{case.name}/resident-c64-stages.safe.json",
             export_stages(case, plan["candidate_sha"], handoff.get(case.name), http_witness=http_witness))
        return result
    finally:
        campaign.run_window, campaign.native.run = original_window, original_native


def check_plan(plan, engines):
    forbidden = ("mps_mode", "cpu_chain", "cpu_step", "profile_opening", "profile_kernels",
                 "ffn_shadow", "down_shadow", "long_pair", "linear_fallback",
                 "reranker_cpu", "reranker_ubatch")
    if any(plan.get(key) for key in forbidden) or plan["levels"] != [64]:
        raise ValueError("Requested mode is incompatible with the resident model services")
    reference = plan.get("reference_run", {})
    desired = reference.get("mtp_engine_args")
    if not desired:
        raise ValueError("Resident reuse requires a frozen matching engine profile")
    if {str(e["port"]): e["args"] for e in engines} != desired:
        raise ValueError("Requested inference configuration differs from the resident profile")


def run(plan, *, root, lock_path, save, status, prepare, pair, snapshot=None):
    from extra_reranker import REGISTRY, attach
    from resident_services import RECEIPT, verify

    formal = plan.get("resident_c64_acceptance") is True
    if formal:
        acceptance_plan(plan)
    if not RECEIPT.is_file():
        raise FileNotFoundError("Resident model service ownership manifest is missing")
    with lock_path.open("rb") as lock, ExitStack() as stack:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        owner = json.loads(RECEIPT.read_bytes())
        source = Path(owner["source_job"])
        if formal:
            from planning_policy_trial import OUTPUT_START_BYTES, free_space
            from resident_services import DATA_DISK

            if os.path.lexists(REGISTRY) or source.stat().st_dev == root.stat().st_dev:
                raise ValueError("Resident acceptance requires system output and only the original six models")
            free_space(root, DATA_DISK, OUTPUT_START_BYTES["short"])
            lock_stat = os.fstat(lock.fileno())
            boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
            binding = dict(schema="routecache.resident-c64.lock.v1", host_boot_id=boot_id, lock_path=str(lock_path),
                           device=lock_stat.st_dev, inode=lock_stat.st_ino, entered_unix_ns=time.time_ns())
            initial = snapshot()
            save("before.json", initial)
        if (source/"cpu-chain-private"/"phase.json").exists():
            raise ValueError("Resident observation lease must be released before reuse")
        status("RESIDENT_PREFLIGHT")
        prepare(plan)
        sys.path.insert(0, str(root))
        import campaign

        extra = attach(campaign, expected_root=source) if not formal and REGISTRY.exists() else None

        def verify_services(require_drained=False):
            if formal:
                if os.path.lexists(REGISTRY):
                    raise ValueError("A temporary resident reranker appeared during acceptance")
                return verify(campaign, expected_root=source, require_drained=require_drained)
            if extra is not None:
                if require_drained:
                    extra.drain()
                return extra.verify(require_drained=require_drained)
            return verify(campaign, require_drained=require_drained)

        engines, runtime, proof = verify_services(require_drained=True)
        check_plan(plan, engines)
        if formal:
            from planning_policy_trial import private_work_area

            stack.enter_context(private_work_area(root))
            stack.callback(setattr, campaign.native.core, "ROOT", campaign.native.core.ROOT)
            campaign.native.core.ROOT = root
            stable = resident_evidence(proof, engines, owner=owner, snapshot=initial, boot_id=boot_id)
        save("resident-before.json", stable if formal else proof)
        uuids = runtime["gpu_uuids"]

        def verify_pair(campaign, _runtime, _uuids, keepalive=None, *, require_drained=False, **kwargs):
            current, current_runtime, current_proof = verify_services(require_drained=require_drained)
            if current != engines or current_runtime != runtime:
                raise ValueError("Resident model identities changed")
            if formal:
                for name, row in stable["services"].items():
                    current_row = current_proof["services"][name]
                    if any(current_row.get(key) != row.get(key) for key in ("api_pid", "birth", "port", "gpu_workers", "gpu_index")):
                        raise ValueError("Resident service or GPU worker changed during acceptance")
            if keepalive is not None:
                for service in runtime["services"]:
                    value = service["env"].get("VLLM_HTTP_TIMEOUT_KEEP_ALIVE")
                    if value is not None and service["port"] in (19011,19012,19013,19014):
                        keepalive[str(service["port"])] = int(value)
            return current

        results = []
        try:
            for iteration in range(1, plan["repeats"] + 1):
                if formal:
                    result = measured_pair(plan, root=root, source=source, campaign=campaign, engines=engines, runtime=runtime,
                                           iteration=iteration, pair=pair, verify_pair=verify_pair, save=save)
                else:
                    result = pair(plan, uuids, runtime, 64, iteration, verify_set=verify_pair)
                results.append(result)
            matrix = dict(completed_pairs=len(results), pairs=results)
            if formal:
                matrix["protocol_id"] = plan["protocol_id"]
            save("matrix-result.json", matrix)
        finally:
            campaign.stop_frontend()
            campaign.drained()
            final_engines, final_runtime, final_proof = verify_services(require_drained=True)
            if formal:
                frontend = campaign.FRONTEND
                if (frontend is not None and frontend.poll() is None) or final_engines != engines or final_runtime != runtime:
                    raise ValueError("Private frontend still running or resident models changed")
                save("resident-after.json", resident_evidence(final_proof, final_engines, owner=owner, snapshot=initial, boot_id=boot_id))
                save("after.json", snapshot())
                if not os.path.samestat(os.fstat(lock.fileno()), lock_path.stat()):
                    raise ValueError("The performance lock changed during resident acceptance")
                save("resident-c64-lock.json", dict(binding, completed_unix_ns=time.time_ns()))
            else:
                save("resident-after.json", final_proof)
    cleanup = dict(lock_released=True, resident_models_retained=proof["gpu_resident_models"])
    if formal:
        cleanup["frontend_stopped"] = True
    save("cleanup.json", cleanup)
    status("COMPLETE")
