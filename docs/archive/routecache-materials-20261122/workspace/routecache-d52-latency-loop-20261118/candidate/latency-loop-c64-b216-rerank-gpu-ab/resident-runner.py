"""Normal C64 gateway tests reuse resident model services and never own them."""

from pathlib import Path
import fcntl
import json
import sys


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


def run(plan, *, root, lock_path, save, status, prepare, pair):
    from extra_reranker import REGISTRY, attach
    from resident_services import RECEIPT, verify

    if not RECEIPT.is_file():
        raise FileNotFoundError("Resident model service ownership manifest is missing")
    with lock_path.open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        source = Path(json.loads(RECEIPT.read_bytes())["source_job"])
        if (source/"cpu-chain-private"/"phase.json").exists():
            raise ValueError("Resident observation lease must be released before reuse")
        status("RESIDENT_PREFLIGHT")
        prepare(plan)
        sys.path.insert(0, str(root))
        import campaign

        extra = attach(campaign, expected_root=source) if REGISTRY.exists() else None

        def verify_services(require_drained=False):
            if extra is not None:
                if require_drained:
                    extra.drain()
                return extra.verify(require_drained=require_drained)
            return verify(campaign, require_drained=require_drained)

        engines, runtime, proof = verify_services(require_drained=True)
        check_plan(plan, engines)
        save("resident-before.json", proof)
        uuids = runtime["gpu_uuids"]

        def verify_pair(campaign, _runtime, _uuids, keepalive=None, **kwargs):
            current, current_runtime, _ = verify_services()
            if current != engines or current_runtime != runtime:
                raise ValueError("Resident model identities changed")
            if keepalive is not None:
                for service in runtime["services"]:
                    value = service["env"].get("VLLM_HTTP_TIMEOUT_KEEP_ALIVE")
                    if value is not None and service["port"] in (19011,19012,19013,19014):
                        keepalive[str(service["port"])] = int(value)
            return current

        results = []
        try:
            for iteration in range(1, plan["repeats"] + 1):
                results.append(pair(plan, uuids, runtime, 64, iteration, verify_set=verify_pair))
            save("matrix-result.json", dict(completed_pairs=len(results), pairs=results))
        finally:
            campaign.stop_frontend()
            campaign.drained()
            save("resident-after.json", verify_services(require_drained=True)[2])
    save("cleanup.json", dict(lock_released=True, resident_models_retained=proof["gpu_resident_models"]))
    status("COMPLETE")
