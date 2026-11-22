"""Offline whole-provider slot-residence analysis for closed semantic windows.

Works with any arm label (including S) and setting. It never reads a provider
log before receipt/process/runtime/closure validation. No HTTP, Go or services.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
CLOCK_BINARY_SHA256 = "997a4cd6e70d517f51e3200ee39ece05a66b6c3b4e5aee10516ee6c5bf4ea425"
CLOCK_VERSION = "0.5.0-dev build11175 commit4de092659"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def nr(values, percentile):
    return sorted(values)[(len(values) * percentile + 99) // 100 - 1] / 1e6 if values else None


def stats(values):
    return dict(n=len(values), p55_ms=nr(values, 55), p95_ms=nr(values, 95), p99_ms=nr(values, 99),
                mean_ms=sum(values) / len(values) / 1e6 if values else None,
                max_ms=max(values) / 1e6 if values else None,
                ge_70ms=sum(value >= 70_000_000 for value in values),
                ge_100ms=sum(value >= 100_000_000 for value in values))


def option(args, key):
    positions = [index for index, value in enumerate(args) if value == key]
    if len(positions) != 1 or positions[0] + 1 == len(args):
        raise ValueError("missing or duplicated argv option " + key)
    value = int(args[positions[0] + 1])
    if value <= 0:
        raise ValueError("nonpositive argv option " + key)
    return value


def eligibility(arm, receipt):
    if arm.get("semantic") is not True:
        return "EXCLUDED_NONSEMANTIC_OR_UNPROVED"
    if receipt is None:
        return "PENDING_NO_RECEIPT"
    if receipt.get("state") != "complete":
        return "PENDING_NOT_COMPLETE"
    if receipt.get("semantic") is not True:
        return "RECEIPT_SEMANTIC_MISMATCH"
    return "ELIGIBLE_CLOSED_SEMANTIC"


def validate_runtime(arm, receipt, processes, runtime, closures, binary):
    if receipt.get("name") != arm["name"]:
        raise ValueError("receipt/window identity mismatch")
    candidates = [row for row in processes if row.get("name") == "reranker"]
    if len(candidates) != 1:
        raise ValueError("ambiguous or absent reranker process")
    proc = candidates[0]
    if type(proc.get("pid")) is not int or proc["pid"] <= 0 or not isinstance(proc.get("args"), list):
        raise ValueError("invalid producer PID/argv")
    args = proc["args"]
    if not args or Path(args[0]).resolve() != binary.resolve() or runtime.get("pid") != proc["pid"] or runtime.get("args") != args:
        raise ValueError("producer binary/PID/full argv disagreement")
    profile = runtime.get("profile", {})
    if Path(profile.get("executable", "")).resolve() != binary.resolve() or profile.get("args") != args[1:]:
        raise ValueError("runtime profile/full argv disagreement")
    terminal = [row for row in closures if row.get("name") == "reranker" and row.get("pid") == proc["pid"]]
    if len(terminal) != 1 or terminal[0].get("forced") is not False or terminal[0].get("exit_code") is None:
        raise ValueError("closed producer receipt missing or forced")
    actual = dict(cpu_threads=option(args, "-t"), cpu_batch_threads=option(args, "-tb"),
                  parallel_slots=option(args, "-np"), total_context_tokens=option(args, "-c"))
    if actual["total_context_tokens"] % actual["parallel_slots"]:
        raise ValueError("nonintegral per-slot context")
    actual["context_tokens_per_slot"] = actual["total_context_tokens"] // actual["parallel_slots"]
    for key in ("cpu_threads", "parallel_slots", "context_tokens_per_slot"):
        if arm.get(key) is not None and arm[key] != actual[key]:
            raise ValueError("window label differs from actual argv: " + key)
    return proc, actual


def selftest():
    # S is intentionally supported without a B-arm assumption.
    assert eligibility(dict(semantic=True, arm="S"), dict(state="complete", semantic=True)) == "ELIGIBLE_CLOSED_SEMANTIC"
    assert eligibility(dict(semantic=True), dict(state="running", semantic=True)) == "PENDING_NOT_COMPLETE"
    assert eligibility(dict(semantic=True), None) == "PENDING_NO_RECEIPT"
    assert eligibility(dict(semantic=False), None) == "EXCLUDED_NONSEMANTIC_OR_UNPROVED"
    assert nr([1_000_000, 2_000_000, 3_000_000, 4_000_000], 55) == 3
    for threads in (8, 12, 16):
        assert option(["-t", str(threads), "-np", "16"], "-t") == threads
    try:
        option(["-t", "8", "-t", "16"], "-t")
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate argv accepted")
    binary = HERE / "synthetic-never-executed-binary"
    argv = [str(binary), "-t", "8", "-tb", "8", "-np", "16", "-c", "4096"]
    arm = dict(name="synthetic-S", semantic=True, cpu_threads=8, parallel_slots=16, context_tokens_per_slot=256)
    receipt = dict(name=arm["name"], semantic=True, state="complete")
    processes = [dict(name="reranker", pid=7, args=argv)]
    runtime = dict(pid=7, args=argv, profile=dict(executable=str(binary), args=argv[1:]))
    closures = [dict(name="reranker", pid=7, forced=False, exit_code=0)]
    assert validate_runtime(arm, receipt, processes, runtime, closures, binary)[1]["cpu_threads"] == 8
    bad = dict(runtime, pid=8)
    try:
        validate_runtime(arm, receipt, processes, bad, closures, binary)
    except ValueError:
        pass
    else:
        raise AssertionError("conflicting PID accepted")
    return dict(status="PASS", covered=["arm_S", "nonsemantic_exclusion", "pending_no_log_read", "NR", "threads_8_12_16", "duplicate_argv_rejection", "full_runtime_binding", "PID_conflict"])


def analyze(campaign, output, observer):
    if output.exists():
        raise FileExistsError("new output required; preserve previous partial or full report")
    output.mkdir(parents=True)
    pins, inventory, windows, groups = {}, [], [], {}

    def read(path):
        raw = path.read_bytes()
        pins[str(path)] = sha(raw)
        return json.loads(raw)

    manifest_path = campaign / "manifest.json"
    manifest = read(manifest_path)
    matches = [(Path(path), value) for path, value in manifest["artifacts"].items() if Path(path).name.lower() == "llama-server.exe"]
    if len(matches) != 1:
        raise ValueError("ambiguous producer manifest entry")
    binary, binary_sha = matches[0]
    if sha(binary.read_bytes()) != binary_sha:
        raise ValueError("current producer binary differs from campaign manifest")
    if binary_sha != CLOCK_BINARY_SHA256:
        raise ValueError("binary version/clock source not independently bound for this SHA; do not guess units")
    observer_seal = read(observer.parent / "DELIVERY.json")
    observer_sha = sha(observer.read_bytes())
    if observer_seal["files"].get(observer.name) != observer_sha:
        raise ValueError("frozen slot observer changed")
    spec = importlib.util.spec_from_file_location("slot_observer_frozen", observer)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    write(output / "selftest.json", selftest())
    for arm in sorted(manifest["arms"], key=lambda row: row.get("sequence_global", 0)):
        item = dict(name=arm["name"], arm=arm.get("arm"), concurrency=arm.get("concurrency"), setting=arm.get("setting"))
        if arm.get("semantic") is not True:
            item["state"] = eligibility(arm, None)
            inventory.append(item)
            continue
        run = campaign / "runs" / arm["name"]
        receipt_path = run / "receipt.json"
        receipt = read(receipt_path) if receipt_path.exists() else None
        item["state"] = eligibility(arm, receipt)
        inventory.append(item)
        if item["state"] != "ELIGIBLE_CLOSED_SEMANTIC":
            continue
        if not (run / "reranker.log").is_file():
            item["state"] = "INVALID_COMPLETE_WINDOW_LOG_MISSING"
            continue
        try:
            processes, runtime, closures = (read(run / name) for name in ("processes.json", "reranker-runtime-observed.json", "closures.json"))
            proc, actual = validate_runtime(arm, receipt, processes, runtime, closures, binary)
        except (KeyError, ValueError, OSError, TypeError) as exc:
            item.update(state="INVALID_PRODUCER_BINDING", error=str(exc))
            continue
        # No provider log bytes are read until all closure/binding checks pass.
        log_path = run / "reranker.log"
        log_raw = log_path.read_bytes()
        pins[str(log_path)] = sha(log_raw)
        evidence = dict(format="M.s.ms.us", clock="system_clock_relative_not_monotonic", source_commit="4de092659",
                        log_sha256=sha(log_raw), producer_binary_sha256=binary_sha,
                        producer_binding_basis="Coordinator verified every window's manifest.artifacts before launch; complete/process/runtime/closure pins bind actual PID and full argv; current SHA rechecked.",
                        version_verification_basis="Coordinator directly ran llama-server --version: " + CLOCK_VERSION,
                        manifest_sha256=pins[str(manifest_path)], producer_pid=proc["pid"], process_args=proc["args"], actual=actual,
                        receipt_sha256={str(run / name): pins[str(run / name)] for name in
                                        ("receipt.json", "processes.json", "reranker-runtime-observed.json", "closures.json")},
                        source_reference=module.REFERENCE)
        evidence_path = output / (arm["name"] + ".clock-evidence.json")
        write(evidence_path, evidence)
        per_window = output / arm["name"]
        result = subprocess.run([sys.executable, str(observer), "--log", str(log_path), "--output", str(per_window),
                                 "--clock-evidence", str(evidence_path), "--producer-binary", str(binary)],
                                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1"),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        with (output / (arm["name"] + ".parser.log")).open("xb") as stream:
            stream.write(result.stdout)
        if result.returncode:
            item["state"] = "INVALID_OBSERVER_EXIT"
            continue
        provider = json.loads((per_window / "summary.json").read_text(encoding="utf-8"))
        spans = [json.loads(line) for line in (per_window / "task-spans.jsonl").read_text(encoding="utf-8").splitlines()]
        values = [row["releases"][0]["timestamp_ns"] - row["launches"][0]["timestamp_ns"]
                  for row in spans if row["state"] == "PAIRED_VALID_CLOCK"]
        window = dict(item, actual=actual, process_pid=proc["pid"], log_sha256=sha(log_raw),
                      slot_residency=stats(values), task_keys=provider["task_keys"], launch_events=provider["launch_events"],
                      release_events=provider["release_events"], span_states=provider["states"],
                      duplicate_launch_events_excess=provider["duplicate_launch_events_excess"], duplicate_release_events_excess=provider["duplicate_release_events_excess"],
                      malformed_task_event_lines=provider["malformed_task_event_lines"], cancellation_mentions=provider["cancellation_mentions"],
                      clock_backwards_lines=provider["clock_backwards_lines"], invalid_task_clock_lines=provider["invalid_task_clock_lines"])
        windows.append(window)
        item["state"] = "ANALYZED_CLOSED_SEMANTIC"
        key = f"C{arm['concurrency']}|{arm.get('setting', 'UNSPECIFIED')}"
        group = groups.setdefault(key, dict(concurrency=arm["concurrency"], setting=arm.get("setting"), windows=[], actual=actual, values=[]))
        if group["actual"] != actual:
            raise ValueError("same C/setting has different actual runtime configurations")
        group["windows"].append(arm["name"])
        group["values"].extend(values)
    for path, expected in pins.items():
        if sha(Path(path).read_bytes()) != expected:
            raise ValueError("input receipt or closed provider log changed during analysis")
    if sha(binary.read_bytes()) != binary_sha or sha(observer.read_bytes()) != observer_sha:
        raise ValueError("producer or observer changed during analysis")
    pooled = []
    for key, group in groups.items():
        children = [row for row in windows if row["name"] in group["windows"]]
        states = Counter()
        for row in children:
            states.update(row["span_states"])
        pooled.append(dict(key=key, concurrency=group["concurrency"], setting=group["setting"], windows=group["windows"], actual=group["actual"],
                           slot_residency=stats(group["values"]), span_states=dict(states),
                           **{name: sum(row[name] for row in children) for name in ("task_keys", "launch_events", "release_events", "duplicate_launch_events_excess", "duplicate_release_events_excess", "malformed_task_event_lines", "cancellation_mentions")}))
    counts = dict(Counter(row["state"] for row in inventory))
    invalid = sum(count for state, count in counts.items() if state.startswith("INVALID_") or state == "RECEIPT_SEMANTIC_MISMATCH")
    report = dict(schema="generic_reranker_stage_analysis_v1", at_utc=datetime.now(timezone.utc).isoformat(),
                  campaign=str(campaign), stage=manifest.get("stage"), status="FAIL_DATA_BINDING" if invalid else "PASS_OFFLINE_BOUND_LOG_ANALYSIS",
                  planned_windows=len(manifest["arms"]), window_states=counts, analyzed_windows=len(windows),
                  windows=windows, pooled_groups=pooled, full_window_inventory=inventory, input_file_sha256=pins,
                  whole_provider_logs_include_warmup=True, scope="DESCRIPTIVE_TASK_SLOT_RESIDENCE_ONLY",
                  clock="system_clock_relative_not_monotonic", clock_source_reference=module.REFERENCE,
                  producer_binary_sha256=binary_sha, observer_sha256=observer_sha, analyzer_sha256=sha(Path(__file__).read_bytes()),
                  http_task_association="UNKNOWN", http_queue_ms="UNKNOWN", pure_cpu_ms="UNKNOWN", network_return_ms="UNKNOWN", confirmed_cancellations="UNKNOWN",
                  comparison_boundary="Per-C/setting task distributions are descriptive. No task/HTTP association, paired selection or repeated-run confidence is inferred.",
                  actual_http_requests=0, service_starts=0, go_commands=0, load_requests=0)
    write(output / "report.json", report)
    with (output / "README.md").open("x", encoding="utf-8") as stream:
        stream.write("仅已complete且语义启用、producer/manifest SHA/完整argv/PID/closure一致的窗口日志纳入。arm标签不限B，支持S。未闭合日志不读；非语义/待完成/验证失败均保留分母。\n\n")
        for group in pooled:
            value = group["slot_residency"]
            stream.write(f"{group['key']}：{len(group['windows'])}窗口，N={value['n']}；slot驻留P55/P95/P99={value['p55_ms']}/{value['p95_ms']}/{value['p99_ms']}ms，mean={value['mean_ms']}ms。\n\n")
        stream.write("包含整份provider日志与warmup。slot驻留含batch/调度，不是HTTP调用、纯CPU计算或网络耗时；取消提及不证明物理停止。system_clock-relative并非monotonic，负跨度/倒退invalid，未配对和重复均保留。不得用不同总体/时钟分位数相减补HTTP阶段；8/12/16或slots单窗仅作描述性筛选，不自动形成稳定收益或40/30验收。\n")
    write(output / "DELIVERY.json", dict(status=report["status"], files={path.relative_to(output).as_posix(): sha(path.read_bytes())
        for path in sorted(output.rglob("*")) if path.is_file() and "__pycache__" not in path.parts},
        analyzer_path=str(Path(__file__).resolve()), analyzer_sha256=report["analyzer_sha256"], input_file_sha256=pins,
        actual_http_requests=0, service_starts=0, go_commands=0, load_requests=0))
    print(json.dumps(dict(status=report["status"], window_states=counts, pooled_groups=pooled,
                         delivery_sha256=sha((output / "DELIVERY.json").read_bytes())), ensure_ascii=False))
    return 1 if invalid else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--observer", type=Path, default=HERE / "rerank_log_tools/observe_slots.py")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps(selftest()))
        return 0
    if args.campaign is None or args.output is None:
        parser.error("--campaign and --output are required outside --self-test")
    return analyze(args.campaign.resolve(), args.output.resolve(), args.observer.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
