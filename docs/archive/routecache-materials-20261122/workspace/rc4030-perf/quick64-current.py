"""C64 quick comparison of the current engineering binary with retained config."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("quick64_anchor", HERE / "quick64.py")
quick = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quick)
screen = quick.screen
BINARY = quick.IMPL / "bin/gateway-c64-r005.exe"
SOURCE = quick.IMPL / "source-seal-r005/receipt.json"
EXPECTED_BINARY = "e176c2f0d4b55d993c906fb9d713c990f90f02b4e813ce8a53889a384400e980"
EXPECTED_SOURCE = "0bcfb5137056d1b6c07513c0cba7ea8d65d2038646468149b5b5ba536c454227"


def design(stage, threads=16, slots=16, feature=None):
    parent, arms, configs, runtimes = quick.design(stage, threads, slots, feature)
    old = screen.read(HERE / "q64-01/manifest.json")
    for arm in arms:
        arm["gateway_binary"] = str(BINARY)
        expected = screen.read(HERE / "q64-01/configs" / (arm["name"] + ".json"))
        assert configs[arm["name"]] == expected, "retained configuration changed"
        assert arm["concurrency"] == 64
    assert screen.sha(BINARY) == EXPECTED_BINARY
    assert screen.sha(SOURCE) == EXPECTED_SOURCE
    return parent, arms, configs, runtimes


screen.design = design


def prepare(name):
    screen.prepare(SimpleNamespace(name=name, stage="quick-current-c64", gateway=str(BINARY),
        source_receipt=str(SOURCE), selection=None, feature=None, supersedes=None))
    root = screen.campaign_path(name)
    state = screen.read(quick.IMPL / "handoff-c64/STATE.json")
    snapshot = {k:state.get(k) for k in ("current_round", "completed_c64_rounds", "task_status", "owner_chat",
        "c64_metrics", "c64_cumulative_improvement", "c64_remaining_gap", "blockers")}
    snapshot.update(tested_binary=str(BINARY), tested_binary_sha256=EXPECTED_BINARY,
        production_source_receipt=str(SOURCE), source_receipt_sha256=EXPECTED_SOURCE,
        tested_scope="Current R005 production code; R007-R012 add tests/diagnostics. Not formally adopted as a new performance winner.",
        retained_performance_binary=state["adopted_version"]["binary"],
        retained_performance_binary_sha256=state["adopted_version"]["binary_sha256"])
    screen.save(root / "project-status-snapshot.json", snapshot)
    protocol = screen.read(root / "protocol.json")
    protocol.update(schema="routecache-current-c64-quick-ab-v1", pairs=1,
        inference="Single AB pair; descriptive only, no stable performance acceptance or old-to-new causal attribution",
        scope="Latest sealed engineering binary against same-batch direct RR baseline, with retained normal configuration; fixed generation Mock",
        quality="Protocol/output/source/NEW-reuse audits retained. R012 bounded factual fixture is independent and does not repair historical Mock factual failure.",
        authorization="Human chat 01a1dea7-933e-7c82-b6bf-bee1f8948acc on 2026-11-16: 现在什么情况了，你测测",
        owner_chat="01a1dea7-933e-7c82-b6bf-bee1f8948acc", final_acceptance=False,
        candidate_status="ENGINEERING_NOT_ADOPTED", retained_configuration_reference=str(HERE / "q64-01/manifest.json"))
    screen.save(root / "protocol.json", protocol)
    manifest = screen.read(root / "manifest.json")
    manifest["schema"] = protocol["schema"]
    manifest["protocol_sha256"] = screen.sha(root / "protocol.json")
    for path in (Path(__file__).resolve(), HERE / "quick64.py", HERE / "q64-01/manifest.json", root / "project-status-snapshot.json"):
        manifest["artifacts"][str(path)] = screen.sha(path)
    manifest["authorization"] = protocol["authorization"]
    manifest["owner_chat"] = protocol["owner_chat"]
    manifest["candidate_status"] = protocol["candidate_status"]
    screen.save(root / "manifest.json", manifest)
    screen.verify_frozen(root, manifest)
    print(json.dumps(dict(status="FROZEN_CURRENT_C64", root=str(root), windows=2, seconds_per_arm=60,
                         candidate_sha256=manifest["candidate_sha256"])), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("prepare", "run"))
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.name)
    else:
        screen.run(SimpleNamespace(name=args.name, execute=True))
