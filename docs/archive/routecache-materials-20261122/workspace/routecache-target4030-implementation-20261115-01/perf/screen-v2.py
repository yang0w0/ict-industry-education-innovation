"""Private preparation and opt-in execution; importing this file starts no workload."""
import argparse
import collections
import copy
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
import traceback
import types

sys.dont_write_bytecode = True  # Read the closed harness without writing its tree.
HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[1]
LEGACY = WORKSPACE / "routecache-rigorous-vector16-20261115-01"
CELLS = [(32, "ISO_CACHE"), (128, "FULL_CACHE")]
FEATURES = {"canonical": "canonical_rerank_order", "coalesce": "coalesce_profiles"}
RUNNER_GUARDS = (
    "assert args[args.index('-t')+1]==args[args.index('-tb')+1]==args[args.index('-np')+1]=='16'\n"
    "        assert args[args.index('-c')+1]=='4096'"
)
PRIVATE_GUARDS = (
    "assert int(args[args.index('-t')+1])==runtime['cpu_threads']\n"
    "        assert int(args[args.index('-tb')+1])==runtime['cpu_batch_threads']==runtime['cpu_threads']\n"
    "        assert int(args[args.index('-np')+1])==runtime['parallel_slots']\n"
    "        assert runtime['parallel_slots'] in (4,8,16) and runtime['cpu_threads'] in (8,12,16)\n"
    "        assert int(args[args.index('-c')+1])==runtime['total_context_tokens']==256*runtime['parallel_slots']\n"
    "        assert runtime['context_tokens_per_slot']==256"
)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_file(name, path, source=None):
    module = types.ModuleType(name)
    module.__file__ = str(path)
    exec(compile(source if source is not None else Path(path).read_text("utf-8-sig"), str(path), "exec"), module.__dict__)
    return module


def legacy_prepare():
    return load_file("closed_prepare_readonly", LEGACY / "prepare.py")


def effective_runner():
    source = (LEGACY / "run.py").read_text("utf-8-sig")
    if source.count(RUNNER_GUARDS) != 1:
        raise RuntimeError("closed runner changed; inspect the dependency assertions before reuse")
    return source.replace(RUNNER_GUARDS, PRIVATE_GUARDS)


def campaign_path(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        raise ValueError("campaign name must use lowercase ASCII letters, digits, '_' or '-'")
    return WORKSPACE / "rc4030-perf" / name


def check_path_lengths(root, arms, parent):
    """Read-only guard: preserve at least the successful closed storage headroom.

    This bounds the prefix we control, not every future internal Qdrant filename.
    Count UTF-16 units as Windows does; do not assume long-path support is enabled.
    """
    records = []
    for arm in arms:
        original = source_arm(parent, arm["concurrency"], arm["scenario"], "B")
        previous = LEGACY / "runs" / original["name"]
        if read(previous / "receipt.json").get("state") != "complete":
            raise RuntimeError("path guard requires the successful closed comparison arm")
        candidate_path = root / "runs" / arm["name"] / "qdrant" / "storage_path"
        original_path = previous / "qdrant" / "storage_path"
        current = len(str(candidate_path).encode("utf-16-le")) // 2
        limit = len(str(original_path).encode("utf-16-le")) // 2
        if current > limit or current >= 260:
            raise RuntimeError(f"Qdrant storage prefix too long: {current} UTF-16 units; closed prefix {limit}")
        records.append(dict(arm=arm["name"], storage_prefix_utf16=current, closed_prefix_utf16=limit))
    return records


def source_arm(parent, concurrency, scenario, letter):
    return next(a for a in parent["arms"] if a["concurrency"] == concurrency and a["scenario"] == scenario and a["arm"] == letter)


def runtime_profile(threads, slots):
    runtime = read(LEGACY / "reranker-runtime.json")
    runtime.update(cpu_threads=threads, cpu_batch_threads=threads, parallel_slots=slots,
                   context_tokens_per_slot=256, total_context_tokens=256 * slots,
                   status="FROZEN_NOT_STARTED")
    args = runtime["args"]
    for flag, value in [("-t", threads), ("-tb", threads), ("-np", slots), ("-c", 256 * slots)]:
        args[args.index(flag) + 1] = str(value)
    return runtime


def design(stage, threads=16, slots=16, feature=None):
    """Pure configuration design: no binary check, service, lock or workload."""
    parent = read(LEGACY / "manifest.json")
    configurations, arms, runtimes = {}, [], {}
    settings = [(n, 16) for n in (8, 12, 16)] if stage == "threads" else [(threads, n) for n in (4, 8, 16)] if stage == "slots" else [(threads, slots)]
    for thread_count, slot_count in settings:
        setting = f"t{thread_count:02d}_s{slot_count:02d}"
        runtimes[setting] = runtime_profile(thread_count, slot_count)
        for concurrency, scenario in CELLS:
            old_a, old_b = [source_arm(parent, concurrency, scenario, letter) for letter in ("A", "B")]
            a = read(LEGACY / "configs" / (old_a["name"] + ".json"))
            b = read(LEGACY / "configs" / (old_b["name"] + ".json"))
            for cfg in (a, b):
                l3 = cfg["cache"]["l3"]
                assert l3["score"]["threshold"] == .92 and l3["score"]["margin"] == .08
                assert l3["max_concurrent_queries"] == l3["vector_store"]["search_concurrency"] == 16
                assert l3["sync_budget_ms"] == 100
                for flag in FEATURES.values():
                    l3[flag] = False
            if stage == "features":
                if feature not in FEATURES:
                    raise ValueError("features stage requires exactly one --feature canonical|coalesce")
                a = copy.deepcopy(b)
                b["cache"]["l3"][FEATURES[feature]] = True
            blocks = [(1, "ABBA"), (2, "BAAB")] if stage in ("cache-recheck", "features") else [(1, "S")]
            for block_index, block in blocks:
                names = [f"C{concurrency}_{scenario}_{setting}_{block}_W{i}_{letter}" for i, letter in enumerate(block, 1)]
                for order, (name, letter) in enumerate(zip(names, block), 1):
                    pair = (order - 1) // 2 + 1
                    indexes = [0, 1] if pair == 1 else [2, 3]
                    reference = next((names[i] for i in indexes if i < len(block) and block[i] == "A"), None) if letter == "B" else None
                    cfg = copy.deepcopy(a if letter == "A" else b)
                    configurations[name] = cfg
                    semantic = cfg["cache"]["enabled"] and cfg["cache"]["l3"]["enabled"]
                    arms.append(dict(name=name, concurrency=concurrency, scenario=scenario, arm=letter,
                        mode=old_b["mode"], semantic=semantic, full=scenario == "FULL_CACHE", candidate=True,
                        reference=reference, sequence_global=len(arms) + 1, phase=stage, module="M8",
                        block=block, block_index=block_index, order=order,
                        pair_id=f"C{concurrency}_{scenario}_{setting}_B{block_index}_P{pair}" if letter != "S" else "",
                        scene_pair_index=(block_index - 1) * 2 + pair if letter != "S" else 0,
                        title=f"C{concurrency} {scenario} {setting} {stage} {letter}", setting=setting,
                        cpu_threads=thread_count, parallel_slots=slot_count, context_tokens_per_slot=256,
                        feature=feature if stage == "features" else None,
                        semantic_flags={k: cfg["cache"]["l3"][k] for k in FEATURES.values()}))
    return parent, arms, configurations, runtimes


def selection_parameters(path, expected, gateway_hash=None):
    selection = read(path)
    if selection["stage"] != expected or selection["status"] != "MANUALLY_SELECTED_NOT_QUALIFIED":
        raise ValueError("selection receipt is for the wrong stage")
    source = Path(selection["campaign"])
    if sha(source / "manifest.json") != selection["manifest_sha256"] or sha(source / "ledger.json") != selection["ledger_sha256"]:
        raise ValueError("selected stage evidence changed")
    if gateway_hash and read(source / "manifest.json")["candidate_sha256"] != gateway_hash:
        raise ValueError("selection belongs to another gateway binary")
    if expected == "threads":
        return selection["value"], 16
    return read(source / "manifest.json")["fixed_threads"], selection["value"]


def prepare(args):
    root = campaign_path(args.name)
    if root.exists():
        raise FileExistsError("existing campaign retained; use a new name and --supersedes for an explicit new attempt")
    gateway = Path(args.gateway).resolve(strict=True)
    source_receipt = Path(args.source_receipt).resolve(strict=True)
    candidate_hash = sha(gateway)
    threads, slots = 16, 16
    if args.stage in ("slots", "features"):
        if not args.selection:
            raise ValueError("this stage requires an explicit prior manual --selection receipt")
        threads, slots = selection_parameters(args.selection, "threads" if args.stage == "slots" else "slots", candidate_hash)
    elif args.selection:
        raise ValueError("selection is only used for slots/features")
    if args.feature and args.stage != "features":
        raise ValueError("new flags are isolated to the features stage")
    parent, arms, configs, runtimes = design(args.stage, threads, slots, args.feature)
    check_path_lengths(root, arms, parent)
    old = legacy_prepare()
    # Verify the fixed old workload/tools before binding any new experiment.
    for path, expected in parent["artifacts"].items():
        if sha(path) != expected:
            raise RuntimeError("frozen original artifact changed: " + path)
    for key, expected_key in [("inputs_path", "inputs_sha256"), ("labels_path", "labels_sha256"), ("primes_path", "prime_sha256")]:
        if sha(parent[key]) != parent[expected_key]:
            raise RuntimeError("frozen original input changed: " + key)
    source = effective_runner()
    mock_runtime = dict(parent["mock"], model_name="Qwen3.8-27B", tokens_min=128, tokens_max=128,
                        rng_seeds=[20261114 + i for i in range(4)],
                        ports=[19401, 19402, 19403, 19404], stage_timing_header=False)
    root.mkdir(parents=True, exist_ok=False)
    for name in ("configs", "runs", "checks", "temp", "mmap", "runtimes"):
        (root / name).mkdir()
    artifacts = dict(parent["artifacts"])
    artifacts[str(gateway)] = candidate_hash
    artifacts[str(source_receipt)] = sha(source_receipt)
    for path in [Path(__file__), LEGACY / "prepare.py", LEGACY / "run.py", LEGACY / "analyze.py", LEGACY / "paired_stats.py"]:
        artifacts[str(path)] = sha(path)
    for name, cfg in configs.items():
        save(root / "configs" / (name + ".json"), cfg)
    for name, runtime in runtimes.items():
        save(root / "runtimes" / (name + ".json"), runtime)
    save(root / "reranker-runtime.json", next(iter(runtimes.values())))
    protocol = dict(schema="target4030-focused-screen-v1", stage=args.stage, cells=CELLS,
        windows=len(arms), window_seconds=60, grace_seconds=120, prime_per_window=4,
        order=[a["name"] for a in arms], cache_pairs_per_cell=4 if args.stage in ("cache-recheck", "features") else 0,
        screen_order=settings_description(args.stage, threads), mock=mock_runtime,
        input_contract="original frozen 50% semantic REPEAT/50% NEW; full payloads and output-unit contract unchanged",
        safety=dict(threshold=.92, margin=.08, query_concurrency=16, vector_concurrency=16, sync_budget_ms=100),
        measurement="same raw-wire nearest-rank P99/P95/P55, mean per-request TPOT including replay zeros; origin TPOT separate; native RPS",
        inference="four adjacent pairs use original paired_stats.paired t95 df3; screen S windows are descriptive with no stability inference",
        quality="original complete request/output/source auditor; semantic truth UNKNOWN except independently admitted oracle evidence",
        scope="fixed generation Mock; no real generation-model performance claim; no CPU isolation or route-policy experiment",
        activation="no stage auto-start or automatic winner; flags default OFF; features enable only one flag in B with both cache arms ON",
        failure="stop at first failure, preserve all attempts; no --only/resume/overwrite; explicit new campaign for recovery")
    save(root / "protocol.json", protocol)
    manifest = dict(schema=protocol["schema"], created_unix=time.time(), stage=args.stage, arms=arms,
        source=str(old.SOURCE), workspace=str(old.W), client=str(old.CLIENT), bin=str(old.BIN),
        gateway_binary=str(gateway), candidate_sha256=candidate_hash,
        source_snapshot_path=str(source_receipt), source_snapshot_sha256=sha(source_receipt),
        original_manifest=str(LEGACY / "manifest.json"), original_manifest_sha256=sha(LEGACY / "manifest.json"),
        original_gateway_binary=str(old.CANDIDATE), original_gateway_sha256=sha(old.CANDIDATE),
        original_paired_analysis_sha256=sha(LEGACY / "paired-analysis.json"),
        inputs_path=parent["inputs_path"], labels_path=parent["labels_path"], primes_path=parent["primes_path"],
        inputs_sha256=parent["inputs_sha256"], labels_sha256=parent["labels_sha256"], prime_sha256=parent["prime_sha256"],
        mock=mock_runtime, mock_sha256=hashlib.sha256(json.dumps(mock_runtime, sort_keys=True).encode()).hexdigest(),
        artifacts=artifacts, protocol_sha256=sha(root / "protocol.json"),
        config_sha256={a["name"]: sha(root / "configs" / (a["name"] + ".json")) for a in arms},
        runtime_sha256={n: sha(root / "runtimes" / (n + ".json")) for n in runtimes},
        effective_runner_sha256=hashlib.sha256(source.encode()).hexdigest(),
        aiperf_version=parent["aiperf_version"], aiperf_exe=parent["aiperf_exe"],
        fixed_threads=threads if args.stage != "threads" else None, selection=str(Path(args.selection).resolve()) if args.selection else None,
        selection_sha256=sha(args.selection) if args.selection else None, supersedes=args.supersedes,
        frozen_status="PREPARED_NOT_STARTED")
    save(root / "manifest.json", manifest)
    print(json.dumps(dict(status="FROZEN_NOT_STARTED", campaign=str(root), windows=len(arms), protocol_sha256=manifest["protocol_sha256"])))


def settings_description(stage, threads):
    return [[n, 16] for n in (8, 12, 16)] if stage == "threads" else [[threads, n] for n in (4, 8, 16)] if stage == "slots" else [[threads, 16]]


def bind_modules(root, manifest, owned_start_hook=None):
    shim = types.ModuleType("prepare")
    for key, value in dict(R=root, W=Path(manifest["workspace"]), SOURCE=Path(manifest["source"]),
        CLIENT=Path(manifest["client"]), BIN=Path(manifest["bin"]), INPUT=Path(manifest["inputs_path"]),
        LABELS=Path(manifest["labels_path"]), PRIMES=Path(manifest["primes_path"])).items():
        setattr(shim, key, value)
    shim.read, shim.sha = read, sha
    shim.save = lambda name, value: save(root / name, value)
    shim.gateway_for = lambda arm: Path(manifest["gateway_binary"])
    sys.modules["prepare"] = shim
    runner = load_file("focused_closed_runner", LEGACY / "run.py", effective_runner())
    if owned_start_hook is not None:
        original_start = runner.Arm.start

        def start_with_owned_hook(arm, role, command):
            process = original_start(arm, role, command)
            owned_start_hook(process, role, arm)
            return process

        runner.Arm.start = start_with_owned_hook
    return (runner, load_file("focused_closed_analyzer", LEGACY / "analyze.py"),
            load_file("focused_closed_pairing", LEGACY / "paired_stats.py"))


def verify_frozen(root, m):
    for path, expected in m["artifacts"].items():
        if sha(path) != expected:
            raise RuntimeError("artifact changed: " + path)
    for name, expected in m["config_sha256"].items():
        if sha(root / "configs" / (name + ".json")) != expected:
            raise RuntimeError("config changed: " + name)
    for name, expected in m["runtime_sha256"].items():
        if sha(root / "runtimes" / (name + ".json")) != expected:
            raise RuntimeError("runtime changed: " + name)
    for file, expected in [(root / "protocol.json", m["protocol_sha256"]), (Path(m["original_manifest"]), m["original_manifest_sha256"])]:
        if sha(file) != expected:
            raise RuntimeError("frozen receipt changed: " + str(file))
    for key, expected_key in [("inputs_path", "inputs_sha256"), ("labels_path", "labels_sha256"), ("primes_path", "prime_sha256")]:
        if sha(m[key]) != m[expected_key]:
            raise RuntimeError("workload changed: " + key)
    if hashlib.sha256(effective_runner().encode()).hexdigest() != m["effective_runner_sha256"]:
        raise RuntimeError("private runner assertion patch changed")
    if m["selection"] and sha(m["selection"]) != m["selection_sha256"]:
        raise RuntimeError("winner selection changed")


def make_ledger(root, m, analyzer, pairing):
    summaries, rows_by_name = [], {}
    for arm in m["arms"]:
        folder = root / "runs" / arm["name"]
        if (folder / "analysis.json").exists():
            summaries.append(read(folder / "analysis.json"))
            rows_by_name[arm["name"]] = read(folder / "requests-audited.json")
    windows, pools, comparisons = [], [], []
    grouped = collections.defaultdict(list)
    for s in summaries:
        windows.append(dict(name=s["name"], concurrency=s["concurrency"], scenario=s["scenario"], setting=s["setting"], arm=s["arm"],
            requests=s["requests"], errors=s["errors"], new_reuse=s["audit"].get("new_reused", 0), quality=s["status"],
            **pairing.values(s), timings=s["timings"], resources=s["resources"], cache_delta=s.get("cache_delta")))
        grouped[(s["concurrency"], s["scenario"], s["setting"], s["arm"])].append(s)
    for (c, scenario, setting, letter), selected in grouped.items():
        rows = [r for s in selected for r in rows_by_name[s["name"]]]
        good = [r for r in rows if r["success"]]
        origins = [r for r in good if r["origin"]]
        pools.append(dict(concurrency=c, scenario=scenario, setting=setting, arm=letter,
            windows=len(selected), requests=len(rows), errors=len(rows)-len(good), new_reuse=sum(r["cohort"] == "NEW" and r["cached"] for r in rows),
            ttft_ms=pairing.summarize([r["raw_ttft_ms"] for r in good]),
            tpot_all=pairing.mean([r["tpot_ms"] for r in good]), tpot_origin=pairing.mean([r["tpot_ms"] for r in origins]),
            rps=sum(s["native_request_count"] for s in selected)/sum(s["native_benchmark_seconds"] for s in selected),
            repeat=sum(r["cohort"] == "REPEAT" for r in good), repeat_hits=sum(r["cohort"] == "REPEAT" and r["cached"] for r in good),
            hits=sum(r["cached"] for r in good), semantic_correctness="UNKNOWN"))
    for c, scenario in CELLS:
        settings = list(dict.fromkeys(s["setting"] for s in summaries if s["concurrency"] == c and s["scenario"] == scenario))
        for setting in settings:
            selected = [s for s in summaries if s["concurrency"] == c and s["scenario"] == scenario and s["setting"] == setting]
            pairs = collections.defaultdict(dict)
            for s in selected:
                if s["pair_id"]:
                    pairs[s["pair_id"]][s["arm"]] = s
            if len(pairs) == 4 and all(set(p) == {"A", "B"} for p in pairs.values()):
                comparisons.append(dict(concurrency=c, scenario=scenario, setting=setting,
                    metrics={key: pairing.paired([pairing.values(p["A"])[key] for p in pairs.values()],
                        [pairing.values(p["B"])[key] for p in pairs.values()], key) for key in pairing.values(selected[0])},
                    inference="original four-pair nominal t95, df3; exploratory, unadjusted; not 40/30 qualification"))
    ledger = dict(stage=m["stage"], completed=len(summaries), planned=len(m["arms"]), windows=windows, pooled=pools, paired=comparisons,
        quality="PASS" if len(summaries) == len(m["arms"]) and all(s["status"] == "PASS" for s in summaries) else "INCOMPLETE_OR_FAILED",
        stable_target_claim=False, metric_unit="TTFT ms; TPOT ms/mock_output_work_unit including cache replay zero", updated_unix=time.time())
    save(root / "ledger.json", ledger)
    if windows:
        with (root / "ledger.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            fields = [k for k in windows[0] if k not in ("timings", "resources", "cache_delta")]
            writer = csv.DictWriter(stream, fields)
            writer.writeheader()
            writer.writerows({k: row[k] for k in fields} for row in windows)
        with (root / "phase-times.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            fields = sorted({k for row in windows for k in row["timings"]})
            writer = csv.DictWriter(stream, ["arm"] + fields)
            writer.writeheader()
            writer.writerows(dict(arm=row["name"], **row["timings"]) for row in windows)
    return ledger


def run(args):
    if not args.execute:
        raise ValueError("runtime is opt-in: root operator must pass --execute")
    root = campaign_path(args.name)
    m = read(root / "manifest.json")
    check_path_lengths(root, m["arms"], read(Path(m["original_manifest"])))
    verify_frozen(root, m)
    if any((root / "runs").iterdir()) or (root / "runtime-ended.json").exists():
        raise RuntimeError("prior attempt retained; no resume/retry/overwrite; freeze a new named campaign")
    runner, analyzer, pairing = bind_modules(root, m)
    import psutil
    if runner.free_ports() != runner.PORTS or psutil.virtual_memory().available <= 6 * 2**30:
        raise RuntimeError("ports occupied or insufficient memory; external processes untouched")
    owner = dict(pid=os.getpid(), root=str(root), created_unix=time.time(), request="root-operated focused fixed-Mock screening")
    global_lock = Path(m["workspace"]) / "routecache-performance-runtime.lock.json"
    local_lock = root / "runtime.lock.json"
    held = []
    complete = False
    started = time.monotonic()
    try:
        for lock in (global_lock, local_lock):
            with lock.open("x", encoding="utf-8") as stream:
                json.dump(owner, stream)
            held.append(lock)
        verify_frozen(root, m)
        checks = runner.preflight(m)
        save(root / "runtime-admission.json", dict(owner=owner, preflight=checks, protocol_sha256=m["protocol_sha256"], candidate_sha256=m["candidate_sha256"]))
        labels = {x["session_id"]: x for x in analyzer.lines(Path(m["labels_path"]))}
        inputs = list(analyzer.lines(Path(m["inputs_path"])))
        for index, arm in enumerate(m["arms"], 1):
            verify_frozen(root, m)
            # The legacy Arm reads this active runtime file; every source
            # profile is separately frozen, and no other load can own the lock.
            save(root / "reranker-runtime.json", read(root / "runtimes" / (arm["setting"] + ".json")))
            save(root / "progress.json", dict(index=index, total=len(m["arms"]), current=arm["name"], elapsed_seconds=time.monotonic()-started))
            print(f"WINDOW {index}/{len(m['arms'])} {arm['name']}", flush=True)
            if not runner.Arm(arm).execute():
                raise RuntimeError("window failed; preserved: " + arm["name"])
            summary, _ = analyzer.analyze_arm(arm, labels, inputs)
            ledger = make_ledger(root, m, analyzer, pairing)
            print(json.dumps(ledger["windows"][-1], ensure_ascii=False), flush=True)
            if summary["status"] != "PASS":
                raise RuntimeError("request audit failed; preserved: " + arm["name"])
        complete = True
        save(root / "closed.json", dict(all_ports_free=runner.free_ports() == runner.PORTS, windows=len(m["arms"]), elapsed_seconds=time.monotonic()-started))
    except BaseException:
        save(root / "runtime-failure.json", dict(error=traceback.format_exc(), elapsed_seconds=time.monotonic()-started))
        raise
    finally:
        for lock in reversed(held):
            if lock.exists() and read(lock).get("pid") == os.getpid() and read(lock).get("root") == str(root):
                lock.unlink()
        save(root / "runtime-ended.json", dict(complete=complete, elapsed_seconds=time.monotonic()-started, ports_free=runner.free_ports()))


def choose(args):
    root = campaign_path(args.name)
    m, ledger = read(root / "manifest.json"), read(root / "ledger.json")
    verify_frozen(root, m)
    if m["stage"] not in ("threads", "slots") or ledger["quality"] != "PASS" or not read(root / "runtime-ended.json")["complete"]:
        raise ValueError("only a completed, audited screening stage can be manually selected")
    allowed = (8, 12, 16) if m["stage"] == "threads" else (4, 8, 16)
    if args.value not in allowed:
        raise ValueError("value is outside the frozen screening grid")
    output = root / "manual-selection.json"
    if output.exists():
        raise FileExistsError("selection is immutable; do not overwrite")
    save(output, dict(status="MANUALLY_SELECTED_NOT_QUALIFIED", stage=m["stage"], value=args.value, reason=args.reason,
        campaign=str(root), manifest_sha256=sha(root / "manifest.json"), ledger_sha256=sha(root / "ledger.json"), created_unix=time.time()))
    print(str(output))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    planned = commands.add_parser("plan", help="offline layout only; no files, locks or subprocesses")
    planned.add_argument("--stage", required=True, choices=("cache-recheck", "threads", "slots", "features"))
    planned.add_argument("--threads", type=int, default=16, choices=(8, 12, 16))
    planned.add_argument("--slots", type=int, default=16, choices=(4, 8, 16))
    planned.add_argument("--feature", choices=tuple(FEATURES))
    frozen = commands.add_parser("prepare", help="freeze one new campaign without starting anything")
    frozen.add_argument("--name", required=True)
    frozen.add_argument("--stage", required=True, choices=("cache-recheck", "threads", "slots", "features"))
    frozen.add_argument("--gateway", required=True)
    frozen.add_argument("--source-receipt", required=True)
    frozen.add_argument("--selection")
    frozen.add_argument("--feature", choices=tuple(FEATURES))
    frozen.add_argument("--supersedes", help="prior failed campaign/receipt; retained, never overwritten")
    executing = commands.add_parser("run", help="root operator only; preserves original global exclusive runtime lock")
    executing.add_argument("--name", required=True)
    executing.add_argument("--execute", action="store_true")
    chosen = commands.add_parser("choose", help="manual screening selection only; no automatic winner or next-stage execution")
    chosen.add_argument("--name", required=True)
    chosen.add_argument("--value", type=int, required=True)
    chosen.add_argument("--reason", required=True)
    args = parser.parse_args()
    if args.command == "plan":
        _, arms, _, _ = design(args.stage, args.threads, args.slots, args.feature)
        print(json.dumps(dict(status="OFFLINE_PLAN_ONLY", windows=len(arms), arms=arms), ensure_ascii=False, indent=2))
    else:
        {"prepare": prepare, "run": run, "choose": choose}[args.command](args)


if __name__ == "__main__":
    main()
