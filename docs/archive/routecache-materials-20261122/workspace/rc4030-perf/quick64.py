"""One user-authorized C64, 60-second-per-arm diagnostic; reuse sealed tooling."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

sys.dont_write_bytecode = True
WORKSPACE = Path(__file__).resolve().parents[1]
IMPL = WORKSPACE / "routecache-target4030-implementation-20261115-01"
spec = importlib.util.spec_from_file_location("quick64_screen", IMPL / "perf/screen_v2.py")
screen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screen)
screen.CELLS = [(64, "OVERALL")]
original_source_arm = screen.source_arm


def template_arm(parent, concurrency, scenario, letter):
    # Only the source configuration/path-headroom template comes from C32.
    # Runtime concurrency is explicitly 64; no measured result is inherited.
    return original_source_arm(parent, 32 if concurrency == 64 else concurrency, scenario, letter)


screen.source_arm = template_arm


def design(stage, threads=16, slots=16, feature=None):
    parent = screen.read(screen.LEGACY / "manifest.json")
    arms, configs = [], {}
    setting = "t16_s16"
    for index, letter in enumerate(("A", "B"), 1):
        old = template_arm(parent, 64, "OVERALL", letter)
        cfg = screen.read(screen.LEGACY / "configs" / (old["name"] + ".json"))
        for flag in screen.FEATURES.values():
            cfg["cache"]["l3"][flag] = False
        l3 = cfg["cache"]["l3"]
        assert l3["score"]["threshold"] == .92 and l3["score"]["margin"] == .08
        assert l3["max_concurrent_queries"] == l3["vector_store"]["search_concurrency"] == 16
        assert l3["sync_budget_ms"] == 100
        arm = copy.deepcopy(old)
        arm.update(name="C64_" + letter, concurrency=64,
                   reference="C64_A" if letter == "B" else None,
                   gateway_binary=str(IMPL / "bin/gateway.exe"), sequence_global=index,
                   phase=stage, module="OVERALL", block="AB", block_index=1,
                   order=index, pair_id="C64_OVERALL_QUICK_P1", scene_pair_index=1,
                   title="C64 direct baseline" if letter == "A" else "C64 complete gateway",
                   setting=setting, cpu_threads=16, parallel_slots=16,
                   context_tokens_per_slot=256, feature=None,
                   semantic_flags={k: l3[k] for k in screen.FEATURES.values()})
        arms.append(arm)
        configs[arm["name"]] = cfg
    assert arms[0]["mode"] == "direct" and not arms[0]["semantic"]
    assert arms[1]["mode"] == "dynamic" and arms[1]["semantic"] and arms[1]["full"]
    return parent, arms, configs, {setting: screen.runtime_profile(16, 16)}


screen.design = design


def prepare(name):
    screen.prepare(SimpleNamespace(name=name, stage="quick-c64", gateway=str(IMPL / "bin/gateway.exe"),
                                  source_receipt=str(IMPL / "source-seal/receipt.json"),
                                  selection=None, feature=None, supersedes=None))
    root = screen.campaign_path(name)
    protocol = screen.read(root / "protocol.json")
    protocol.update(schema="routecache-c64-quick-ab-v1", pairs=1,
                    inference="One AB pair; descriptive only, no confidence interval or stable 40/30 acceptance",
                    scope="Fixed Mock; current sealed complete gateway versus direct round-robin baseline; no affinity changes",
                    quality="Protocol/source/NEW-reuse audits retained; existing Mock factual-quality failure remains separate",
                    authorization="Human in chat 01a1dea7-933e-7c82-b6bf-bee1f8948acc: 你来测试吧1分钟",
                    owner_chat="01a1dea7-933e-7c82-b6bf-bee1f8948acc",
                    runtime_lock="Existing routecache-performance-runtime.lock.json; atomic exclusive acquisition",
                    final_acceptance=False, formal_round="NONE_USER_REQUESTED_QUICK_DIAGNOSTIC")
    screen.save(root / "protocol.json", protocol)
    manifest = screen.read(root / "manifest.json")
    manifest["schema"] = protocol["schema"]
    manifest["protocol_sha256"] = screen.sha(root / "protocol.json")
    manifest["artifacts"][str(Path(__file__).resolve())] = screen.sha(__file__)
    manifest["authorization"] = protocol["authorization"]
    manifest["owner_chat"] = protocol["owner_chat"]
    screen.save(root / "manifest.json", manifest)
    screen.verify_frozen(root, manifest)
    print(json.dumps({"status": "FROZEN_C64_QUICK", "campaign": str(root),
                      "order": [a["name"] for a in manifest["arms"]],
                      "seconds_per_arm": 60, "protocol_sha256": manifest["protocol_sha256"]}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("prepare", "run"))
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.name)
    else:
        screen.run(SimpleNamespace(name=args.name, execute=True))
