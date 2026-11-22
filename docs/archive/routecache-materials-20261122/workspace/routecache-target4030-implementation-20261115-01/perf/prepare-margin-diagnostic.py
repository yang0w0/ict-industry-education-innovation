"""Independent two-B-window M8 margin diagnostic; prepare starts no runtime.

The original input/labels/primes, frozen screen/v2, and all primary campaigns
are read-only. Actual execution remains a separate explicit root operation.
"""
import argparse
import copy
from contextlib import ExitStack, redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
MODEL = "Qwen3.8-27B"
ALIAS = "test-Qwen3.8-27B"
SCHEMA = "target4030-margin-diagnostic-v1"
GATEWAY_ENV = {"MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS": "1"}


def module_v2():
    path = HERE / "screen_v2.py"
    spec = importlib.util.spec_from_file_location("margin_diagnostic_closed_v2", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def strict_equal(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(strict_equal(value, right[key]) for key, value in left.items())
    if isinstance(left, list):
        return len(left) == len(right) and all(strict_equal(a, b) for a, b in zip(left, right))
    return left == right


def projection(source, target):
    """Prove parsed JSON values/types unchanged except payload.model, every row."""
    rows, unchanged = 0, hashlib.sha256()
    with source.open(encoding="utf-8-sig") as incoming, target.open("x", encoding="utf-8", newline="\n") as outgoing:
        for line in incoming:
            if not line.strip():
                raise ValueError("blank line in original JSONL input")
            original = json.loads(line)
            derived = copy.deepcopy(original)
            if original["payload"]["model"] != MODEL:
                raise ValueError("unexpected original model; alias projection is not authorized")
            derived["payload"]["model"] = ALIAS
            encoded = json.dumps(derived, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            roundtrip = json.loads(encoded)
            restored = copy.deepcopy(roundtrip)
            restored["payload"]["model"] = MODEL
            if not strict_equal(original, restored):
                raise ValueError("input projection changed a non-model value or JSON type")
            if not strict_equal(original["payload"].get("messages"), roundtrip["payload"].get("messages")):
                raise ValueError("messages changed during diagnostic projection")
            body = json.dumps(original, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
            unchanged.update(body + b"\n")
            outgoing.write(encoded + "\n")
            rows += 1
    return {"rows": rows, "per_row_full_json_values_and_types_except_model_equal": True,
            "messages_equal": True, "all_generation_parameters_and_unknown_fields_equal": True,
            "array_order_equal": True, "changed_path_only": "payload.model", "old_model": MODEL, "new_model": ALIAS,
            "restored_original_structural_rows_sha256": unchanged.hexdigest(),
            "raw_input_bytes_equal": False, "raw_input_difference_explanation": "test namespace model projection plus JSON serialization; full parsed values/types verified"}


def config_projection(config):
    cfg = copy.deepcopy(config)
    changes = []

    def change(mapping, key, value, path):
        previous = copy.deepcopy(mapping.get(key))
        mapping[key] = value
        if previous != value:
            changes.append({"path": path, "before": previous, "after": value})

    if len(cfg["models"]) != 1 or cfg["models"][0]["name"] != MODEL or cfg["models"][0]["backend_model"] != MODEL:
        raise ValueError("diagnostic projection expects the frozen one-model Mock profile")
    change(cfg["models"][0], "name", ALIAS, "models[0].name")
    for key, tenant in cfg["auth"]["key_tenants"].items():
        changed = tenant if tenant.startswith("test-") else "test-" + tenant
        # Do not print business keys in a public diff; actual configs retain the
        # original local credentials and change the mapped namespace only.
        path = "auth.key_tenants.<key_sha256=" + hashlib.sha256(key.encode()).hexdigest() + ">"
        change(cfg["auth"]["key_tenants"], key, changed, path)
    change(cfg["logging"], "level", "info", "logging.level")
    change(cfg["logging"], "access_log", True, "logging.access_log")
    phases = cfg["metrics"].setdefault("latency_phases", {})
    change(phases, "enabled", True, "metrics.latency_phases.enabled")
    l3 = cfg["cache"]["l3"]
    assert l3["enabled"] and l3["mode"] == "enforce"
    assert l3["score"]["threshold"] == .92 and l3["score"]["margin"] == .08
    assert l3["max_concurrent_queries"] == l3["vector_store"]["search_concurrency"] == 16
    assert l3["sync_budget_ms"] == 100
    assert not l3["canonical_rerank_order"] and not l3["coalesce_profiles"]
    assert cfg["models"][0]["backend_model"] == MODEL
    return cfg, changes


def prepare(args):
    v2 = module_v2()
    parent_root = Path(args.parent).resolve(strict=True)
    parent = v2.read(parent_root / "manifest.json")
    parent_hash = v2.sha(parent_root / "manifest.json")
    if parent["stage"] != "cache-recheck":
        raise ValueError("diagnostic parent must be the frozen current cache-recheck campaign")
    original = v2.read(Path(parent["original_manifest"]))
    differences = []

    def only_two_B(stage, threads=16, slots=16, feature=None):
        if stage != "cache-recheck" or threads != 16 or slots != 16 or feature:
            raise ValueError("diagnostic preparation is fixed to the current 16/16 profile")
        arms, configurations = [], {}
        for index, (concurrency, scenario) in enumerate(v2.CELLS, 1):
            source = next(arm for arm in parent["arms"] if arm["concurrency"] == concurrency and arm["scenario"] == scenario and arm["arm"] == "B")
            config_file = parent_root / "configs" / (source["name"] + ".json")
            if v2.sha(config_file) != parent["config_sha256"][source["name"]]:
                raise ValueError("parent frozen config changed")
            cfg, changes = config_projection(v2.read(config_file))
            arm = dict(source, name=f"DIAG_C{concurrency}_{scenario}_B", reference=None,
                       sequence_global=index, phase="margin-diagnostic", module="M8_DIAGNOSTIC",
                       block="DIAG", block_index=1, order=1, pair_id=None, scene_pair_index=None,
                       title=f"M8 margin diagnostic C{concurrency} {scenario}; excluded from primary",
                       diagnostic_phases=False, diagnostic_margin=True)
            arms.append(arm)
            configurations[arm["name"]] = cfg
            differences.append({"arm": arm["name"], "source_arm": source["name"], "source_config_sha256": v2.sha(config_file), "changes": changes})
        return original, arms, configurations, {"t16_s16": v2.read(parent_root / "runtimes" / "t16_s16.json")}

    v2.design = only_two_B
    namespace = SimpleNamespace(name=args.name, gateway=parent["gateway_binary"], source_receipt=parent["source_snapshot_path"],
                                stage="cache-recheck", selection=None, feature=None, supersedes=None)
    blocked_calls = []

    def deny_runtime(*unused, **unused_kw):
        blocked_calls.append("unexpected runtime call")
        raise RuntimeError("preparation attempted a forbidden subprocess or network action")

    # Closed v2 prepare is file-only. Guards make this property reviewable for
    # this invocation; they do not change the frozen v2 file or any host process.
    with ExitStack() as guards:
        for name in ("subprocess.Popen", "subprocess.run", "os.system", "socket.create_connection", "urllib.request.OpenerDirector.open"):
            guards.enter_context(mock.patch(name, side_effect=deny_runtime))
        trace = io.StringIO()
        with redirect_stdout(trace):
            v2.prepare(namespace)
    root = v2.campaign_path(args.name)
    manifest, protocol = v2.read(root / "manifest.json"), v2.read(root / "protocol.json")
    derived_input = root / "diagnostic-inputs.jsonl"
    proof = projection(Path(parent["inputs_path"]), derived_input)
    for key, expected in (("inputs_path", "inputs_sha256"), ("labels_path", "labels_sha256"), ("primes_path", "prime_sha256")):
        if v2.sha(parent[key]) != parent[expected]:
            raise ValueError("original workload identity changed during preparation")
    proof.update(original_path=parent["inputs_path"], original_raw_sha256=parent["inputs_sha256"],
                 derived_path=str(derived_input), derived_raw_sha256=v2.sha(derived_input),
                 labels_path=parent["labels_path"], labels_sha256=parent["labels_sha256"],
                 primes_path=parent["primes_path"], primes_sha256=parent["prime_sha256"])
    v2.save(root / "input-model-projection.json", proof)
    v2.save(root / "config-diffs.json", {"schema": SCHEMA, "source_model_alias": MODEL, "diagnostic_model_alias": ALIAS,
            "gateway_child_environment_only": GATEWAY_ENV, "loopback_endpoint": "http://127.0.0.1:19490",
            "backend_model_unchanged": MODEL, "mock_model_name_unchanged": MODEL,
            "labels_and_primes_referenced_unchanged": True, "input_projection": "payload.model only; full parsed JSON values/types checked",
            "configurations": differences})
    v2.save(root / "preparation-no-runtime.json", {"subprocess_or_network_guard_calls": blocked_calls,
            "services_started": False, "go_started": False, "requests_sent": 0, "actual_binding_or_affinity_change": False})
    protocol.update(schema=SCHEMA, stage="margin-diagnostic", windows=2, cache_pairs_per_cell=0,
                    order=[arm["name"] for arm in manifest["arms"]],
                    inference="two descriptive B diagnostics only; no A controls, no paired effect, no stable or target claim",
                    scope="test namespace projection only; cannot be a causal primary/cross-scene control; fixed generation Mock",
                    excluded_from_primary=True, excluded_from_final_8_pair_overall=True,
                    source_model_alias=MODEL, diagnostic_model_alias=ALIAS, backend_model=MODEL,
                    gateway_child_environment=GATEWAY_ENV,
                    input_contract="original labels/primes unchanged; JSONL derived only by payload.model test alias, full values/types proven",
                    diagnostic_controls="logging info/access_log; metrics.latency_phases.enabled; loopback/test-* tenant/model + explicit env",
                    required_observations="request_id joined l3_diagnostic margin_audit top2/first_different_answer_rank + semantic_observation; absence remains UNKNOWN",
                    activation="root review and explicit run --execute after complete parent; no automatic launch")
    v2.save(root / "protocol.json", protocol)
    manifest.update(schema=SCHEMA, stage="margin-diagnostic", inputs_path=str(derived_input), inputs_sha256=v2.sha(derived_input),
                    protocol_sha256=v2.sha(root / "protocol.json"), primary_excluded=True, final_overall_excluded=True,
                    source_model_alias=MODEL, diagnostic_model_alias=ALIAS, mock_model_name=MODEL,
                    diagnostic_gateway_environment=GATEWAY_ENV, diagnostic_parent=str(parent_root), diagnostic_parent_manifest_sha256=parent_hash,
                    original_input_path=parent["inputs_path"], original_input_sha256=parent["inputs_sha256"],
                    namespace_projection_receipt_sha256=v2.sha(root / "input-model-projection.json"),
                    frozen_status="PREPARED_DIAGNOSTIC_NOT_STARTED")
    for path in (Path(__file__), root / "input-model-projection.json", root / "config-diffs.json", root / "preparation-no-runtime.json"):
        manifest["artifacts"][str(path)] = v2.sha(path)
    v2.save(root / "manifest.json", manifest)
    if v2.sha(parent_root / "manifest.json") != parent_hash:
        raise ValueError("parent manifest changed during diagnostic preparation")
    print(json.dumps({"status": "PREPARED_DIAGNOSTIC_NOT_STARTED", "campaign": str(root), "windows": 2,
                      "input_rows": proof["rows"], "protocol_sha256": manifest["protocol_sha256"],
                      "manifest_sha256": v2.sha(root / "manifest.json"), "runtime_started": False}))


def bind_diagnostic_modules(v2, base_bind, root, manifest):
    runner, analyzer, pairing = base_bind(root, manifest)
    runner.MODEL = manifest["diagnostic_model_alias"]  # warm and AIPerf only; Mock is corrected below.
    start = runner.Arm.start

    def diagnostic_start(arm, role, command):
        args = [str(item) for item in command]
        if role in {f"mock-{number}" for number in range(1, 5)}:
            if args.count("-model-name") != 1 or args[args.index("-model-name") + 1] != ALIAS:
                raise ValueError("unexpected Mock argv; cannot preserve original model name safely")
            args[args.index("-model-name") + 1] = manifest["mock_model_name"]
        if role != "gateway":
            return start(arm, role, args)
        if any(key in arm.env for key in GATEWAY_ENV):
            raise ValueError("unexpected inherited Diagnostic environment")
        arm.env.update(GATEWAY_ENV)
        try:
            arm.write("diagnostic-activation.json", dict(schema=SCHEMA, gateway_child_environment=GATEWAY_ENV,
                source_model_alias=MODEL, diagnostic_model_alias=ALIAS, mock_model_name=MODEL,
                original_input_sha256=manifest["original_input_sha256"], diagnostic_input_sha256=manifest["inputs_sha256"],
                excluded_from_primary=True, excluded_from_final_overall=True))
            return start(arm, role, args)
        finally:
            for key in GATEWAY_ENV:
                arm.env.pop(key, None)
    runner.Arm.start = diagnostic_start
    return runner, analyzer, pairing


def run(args):
    if not args.execute:
        raise ValueError("root must explicitly opt in with --execute; preparation never launches runtime")
    v2 = module_v2()
    root = v2.campaign_path(args.name)
    manifest = v2.read(root / "manifest.json")
    if manifest.get("schema") != SCHEMA or not manifest.get("primary_excluded") or not manifest.get("final_overall_excluded"):
        raise ValueError("not an independently frozen excluded diagnostic")
    parent = Path(manifest["diagnostic_parent"])
    if v2.sha(parent / "manifest.json") != manifest["diagnostic_parent_manifest_sha256"]:
        raise ValueError("parent manifest identity changed")
    ended, ledger = v2.read(parent / "runtime-ended.json"), v2.read(parent / "ledger.json")
    if not ended.get("complete") or ledger.get("completed") != 16 or ledger.get("quality") != "PASS":
        raise ValueError("parent 16-window campaign has not completely closed with quality PASS")
    base_bind = v2.bind_modules
    v2.bind_modules = lambda root, manifest, owned_start_hook=None: bind_diagnostic_modules(v2, base_bind, root, manifest)
    v2.run(SimpleNamespace(name=args.name, execute=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepared = commands.add_parser("prepare", help="file-only two-window diagnostic freeze")
    prepared.add_argument("--name", default="diag01")
    prepared.add_argument("--parent", type=Path, required=True)
    runtime = commands.add_parser("run", help="root-only later explicit execution; never invoked during preparation")
    runtime.add_argument("--name", default="diag01")
    runtime.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    (prepare if args.command == "prepare" else run)(args)


if __name__ == "__main__":
    main()
