"""Bounded C80-C256 native AIPerf screening with one serial AB/BA pair per cell."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("sweep_quick_anchor", HERE / "quick64.py")
quick = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quick)
screen = quick.screen
CONCURRENCIES = (80, 96, 128, 192, 256)
screen.CELLS = [(c, "OVERALL") for c in CONCURRENCIES]
screen.source_arm = lambda parent, concurrency, scenario, letter: quick.original_source_arm(parent, 32, scenario, letter)


def design(stage, threads=16, slots=16, feature=None):
    parent = screen.read(screen.LEGACY / "manifest.json")
    anchor = screen.read(HERE / "q64-01/manifest.json")
    assert screen.sha(quick.IMPL / "bin/gateway.exe") == anchor["candidate_sha256"]
    arms, configs = [], {}
    for cell, c in enumerate(CONCURRENCIES):
        order = "AB" if cell % 2 == 0 else "BA"
        for index, letter in enumerate(order, 1):
            original = next(a for a in anchor["arms"] if a["arm"] == letter)
            arm = copy.deepcopy(original)
            name = f"C{c:03d}_{letter}"
            arm.update(name=name, concurrency=c, sequence_global=len(arms)+1,
                       reference=f"C{c:03d}_A" if letter == "B" else None,
                       phase=stage, block=order, block_index=1, order=index,
                       pair_id=f"C{c:03d}_P1", scene_pair_index=1,
                       title=f"C{c} {'direct baseline' if letter == 'A' else 'complete gateway'}")
            cfg = screen.read(HERE / "q64-01/configs" / (original["name"] + ".json"))
            assert screen.sha(HERE / "q64-01/configs" / (original["name"] + ".json")) == anchor["config_sha256"][original["name"]]
            assert all(cfg["cache"]["l3"][flag] is False for flag in screen.FEATURES.values())
            arms.append(arm)
            configs[name] = cfg
    return parent, arms, configs, {"t16_s16": screen.runtime_profile(16, 16)}


screen.design = design


def prepare(name):
    screen.prepare(SimpleNamespace(name=name, stage="higher-concurrency-screen",
        gateway=str(quick.IMPL / "bin/gateway.exe"), source_receipt=str(quick.IMPL / "source-seal/receipt.json"),
        selection=None, feature=None, supersedes=None))
    root = screen.campaign_path(name)
    p = screen.read(root / "protocol.json")
    p.update(schema="routecache-c64plus-bounded-screen-v1", pairs_per_cell=1,
        inference="Single predeclared AB/BA pair per concurrency; descriptive screening, no CI or stability acceptance",
        ranking="First require complete zero-error/zero-NEW-reuse windows; rank minimum of P99 percent reduction / 40 and mean TPOT percent reduction / 30; report both metrics, Pareto tradeoffs, and RPS separately",
        scope="Current q64-01 sealed candidate and identical frozen workload/backend capacities; only client concurrency differs. No affinity change or real-model claim.",
        quality="Original protocol/source/output/NEW-reuse audits; historical Mock factual failure retained; correct semantic reuse is not certified",
        authorization="Human chat 01a1dea7-933e-7c82-b6bf-bee1f8948acc: 找一下效果最好的并发64以上的",
        owner_chat="01a1dea7-933e-7c82-b6bf-bee1f8948acc", final_acceptance=False,
        formal_target_remains="C64 P99 reduction >=40% and mean TPOT reduction >=30%",
        existing_c64_reference=str(HERE / "q64-01/quick-result.json"),
        reference_comparison="Across-concurrency/round comparison is descriptive; current C64 repeated campaign remains independently owned")
    screen.save(root / "protocol.json", p)
    m = screen.read(root / "manifest.json")
    m["schema"] = p["schema"]
    m["protocol_sha256"] = screen.sha(root / "protocol.json")
    for source in (Path(__file__).resolve(), HERE / "quick64.py", HERE / "q64-01/manifest.json"):
        m["artifacts"][str(source)] = screen.sha(source)
    m["authorization"] = p["authorization"]
    m["owner_chat"] = p["owner_chat"]
    screen.save(root / "manifest.json", m)
    screen.verify_frozen(root, m)
    print(json.dumps(dict(status="FROZEN", root=str(root), windows=len(m["arms"]), concurrency=CONCURRENCIES)), flush=True)


def wait_run(name):
    root = screen.campaign_path(name)
    lock = quick.WORKSPACE / "routecache-performance-runtime.lock.json"
    started = time.monotonic()
    previous = None
    while lock.exists():
        if time.monotonic() - started > 3600:
            raise TimeoutError("No exclusive runtime window within one hour; prepared campaign retained")
        try:
            owner = screen.read(lock)
        except (OSError, ValueError):
            time.sleep(2)
            continue
        if owner != previous:
            screen.save(root / "queue-status.json", dict(state="WAITING_EXISTING_RUNTIME", observed_owner=owner,
                waiter_pid=__import__("os").getpid(), observed_unix=time.time()))
            print("WAITING_EXISTING_RUNTIME " + json.dumps(owner, ensure_ascii=False), flush=True)
            previous = owner
        time.sleep(5)
    screen.save(root / "queue-status.json", dict(state="STARTING_WITH_ATOMIC_LOCK_CHECK", waited_seconds=time.monotonic()-started))
    screen.run(SimpleNamespace(name=name, execute=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("prepare", "wait-run"))
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    {"prepare": prepare, "wait-run": wait_run}[args.command](args.name)
