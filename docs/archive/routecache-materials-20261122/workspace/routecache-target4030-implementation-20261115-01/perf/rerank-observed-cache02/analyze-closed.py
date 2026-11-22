"""Read only closed C32 B provider logs; bind the coordinator's clock evidence."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def metrics(durations, nr):
    return dict(n=len(durations), p55_ms=nr(durations, 55), p95_ms=nr(durations, 95), p99_ms=nr(durations, 99),
                mean_ms=sum(durations) / len(durations) / 1e6 if durations else None,
                max_ms=max(durations) / 1e6 if durations else None,
                ge_70ms=sum(value >= 70_000_000 for value in durations),
                ge_100ms=sum(value >= 100_000_000 for value in durations))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--observer", type=Path, required=True)
    args = parser.parse_args()
    campaign, observer = args.campaign.resolve(), args.observer.resolve()
    if (ROOT / "DELIVERY.json").exists():
        raise FileExistsError("delivery already frozen")
    pins = {}

    def read(path):
        raw = path.read_bytes()
        pins[str(path)] = sha(raw)
        return json.loads(raw)

    manifest_path = campaign / "manifest.json"
    manifest = read(manifest_path)
    manifest_sha = pins[str(manifest_path)]
    producer = [(Path(path), expected) for path, expected in manifest["artifacts"].items()
                if Path(path).name == "llama-server.exe"]
    if len(producer) != 1:
        raise ValueError("ambiguous producer in campaign manifest")
    binary, expected_binary_sha = producer[0]
    if sha(binary.read_bytes()) != expected_binary_sha:
        raise ValueError("current llama binary differs from frozen campaign artifacts")
    selected = [arm for arm in manifest["arms"] if arm["concurrency"] == 32 and arm["arm"] == "B"]
    if len(selected) != 4:
        raise ValueError("expected exactly the four completed C32 B windows")
    selected.sort(key=lambda arm: arm["sequence_global"])
    bindings = []
    for arm in selected:
        run = campaign / "runs" / arm["name"]
        receipt = read(run / "receipt.json")
        if receipt.get("state") != "complete" or receipt.get("name") != arm["name"]:
            raise ValueError("refuse nonclosed or misidentified window")
        processes = read(run / "processes.json")
        runtime = read(run / "reranker-runtime-observed.json")
        closures = read(run / "closures.json")
        candidates = [record for record in processes if record["name"] == "reranker"]
        if len(candidates) != 1:
            raise ValueError("ambiguous reranker process")
        proc = candidates[0]
        if proc["pid"] != runtime["pid"] or proc["args"] != runtime["args"] or Path(proc["args"][0]).resolve() != binary.resolve():
            raise ValueError("reranker producer path/argv/PID mismatch")
        profile = runtime["profile"]
        if Path(profile["executable"]).resolve() != binary.resolve() or proc["args"][1:] != profile["args"]:
            raise ValueError("runtime profile does not match recorded process")
        terminal = [item for item in closures if item["name"] == "reranker" and item["pid"] == proc["pid"]]
        if len(terminal) != 1 or terminal[0].get("forced") is not False or terminal[0].get("exit_code") is None:
            raise ValueError("reranker closure evidence missing")
        # Read a provider log only after its independent closure checks pass.
        log_path = run / "reranker.log"
        log_sha = sha(log_path.read_bytes())
        pins[str(log_path)] = log_sha
        bindings.append(dict(arm=arm, run=run, process=proc, log_path=log_path, log_sha256=log_sha,
                             evidence_pins={str(run / name): pins[str(run / name)] for name in
                                            ("receipt.json", "processes.json", "reranker-runtime-observed.json", "closures.json")}))
    selection = dict(scope="PARTIAL_FOUR_C32_B_CLOSED_WINDOWS_ONLY", manifest_sha256=manifest_sha,
                     windows=[item["arm"]["name"] for item in bindings], current_binary_sha256=expected_binary_sha,
                     version_basis="coordinator directly verified 0.5.0-dev build11175 commit4de092659; no version command run by this analyzer")
    write(ROOT / "selection.json", selection)
    spec = importlib.util.spec_from_file_location("slot_observer_frozen", observer)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pooled, windows = [], []
    for item in bindings:
        name = item["arm"]["name"]
        out = ROOT / name
        evidence = dict(format="M.s.ms.us", clock="system_clock_relative_not_monotonic", source_commit="4de092659",
                        log_sha256=item["log_sha256"], producer_binary_sha256=expected_binary_sha,
                        producer_binding_basis="Coordinator states every window verified manifest.artifacts before launch; manifest SHA " + manifest_sha +
                            "; closed receipt/process/runtime/closure pins provide this PID and exact executable/argv; current binary SHA rechecked.",
                        producer_pid=item["process"]["pid"], process_args=item["process"]["args"],
                        evidence_file_sha256=item["evidence_pins"], manifest_path=str(manifest_path), manifest_sha256=manifest_sha,
                        verified_build="0.5.0-dev build11175 commit4de092659", source_reference=module.REFERENCE)
        evidence_path = ROOT / (name + ".clock-evidence.json")
        write(evidence_path, evidence)
        command = [sys.executable, str(observer), "--log", str(item["log_path"]), "--output", str(out),
                   "--clock-evidence", str(evidence_path), "--producer-binary", str(binary)]
        result = subprocess.run(command, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1"),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        with (ROOT / (name + ".parser.log")).open("xb") as stream:
            stream.write(result.stdout)
        if result.returncode:
            raise RuntimeError("offline observer failed; retained original parser log")
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        rows = [json.loads(line) for line in (out / "task-spans.jsonl").read_text(encoding="utf-8").splitlines()]
        valid = [row for row in rows if row["state"] == "PAIRED_VALID_CLOCK"]
        durations = [row["releases"][0]["timestamp_ns"] - row["launches"][0]["timestamp_ns"] for row in valid]
        pooled.extend(durations)
        child_counts = {}
        for row in rows:
            raw_launch = row["launches"][0]["raw"] if len(row["launches"]) == 1 else ""
            match = re.search(r"\bis_child\s*=\s*([01])\b", raw_launch)
            key = match[1] if match else "UNKNOWN"
            child_counts[key] = child_counts.get(key, 0) + 1
        windows.append(dict(name=name, concurrency=32, scenario=item["arm"]["scenario"], process_pid=item["process"]["pid"],
                            log_sha256=item["log_sha256"], states=summary["states"], launch_events=summary["launch_events"],
                            release_events=summary["release_events"], malformed_task_event_lines=summary["malformed_task_event_lines"],
                            duplicate_launch_events_excess=summary["duplicate_launch_events_excess"], duplicate_release_events_excess=summary["duplicate_release_events_excess"],
                            cancellation_mentions=summary["cancellation_mentions"], clock_backwards_lines=summary["clock_backwards_lines"],
                            task_is_child=child_counts, slot_residency=metrics(durations, module.nr),
                            parser_summary_sha256=sha((out / "summary.json").read_bytes())))
    # Closed inputs must remain stable while another campaign window is active.
    for path, expected in pins.items():
        if sha(Path(path).read_bytes()) != expected:
            raise ValueError("closed input changed during offline analysis")
    if sha(binary.read_bytes()) != expected_binary_sha:
        raise ValueError("producer binary changed during analysis")
    report = dict(schema="partial_cache02_reranker_residence_v1", at_utc=datetime.now(timezone.utc).isoformat(),
                  scope=selection["scope"], selected_windows=4, observed_windows=windows, pooled_slot_residency=metrics(pooled, module.nr),
                  included_warmup=True, observation_population="all raw provider task spans in whole selected process logs; not HTTP calls or benchmark-only tasks",
                  clock="system_clock_relative_not_monotonic", source_reference=module.REFERENCE,
                  http_task_association="UNKNOWN", http_queue_ms="UNKNOWN", pure_compute_ms="UNKNOWN", network_return_ms="UNKNOWN",
                  query_100ms_budget_attribution="NOT_PROVED_BY_TASK_LOG_ALONE", current_candidate_performance_qualification=False,
                  excluded_scope="all C128 and A-window logs; no unclosed log read", input_file_sha256=pins,
                  observer_sha256=sha(observer.read_bytes()), actual_http_requests=0, service_starts=0, go_commands=0,
                  producer_binary_sha256=expected_binary_sha)
    write(ROOT / "report.json", report)
    overall = report["pooled_slot_residency"]
    with (ROOT / "README.md").open("x", encoding="utf-8") as stream:
        stream.write("本次只读分析四个已闭合 C32 ISO_CACHE B 窗口；C128和A窗口日志未读。完整provider日志包含warmup。\n\n"
                     f"合并有效task span {overall['n']} 个；slot驻留 P55={overall['p55_ms']}ms、P95={overall['p95_ms']}ms、P99={overall['p99_ms']}ms；"
                     f"≥70ms {overall['ge_70ms']} 个、≥100ms {overall['ge_100ms']} 个。逐窗分母与异常见report.json。\n\n"
                     "这能测到slot从launch到release的驻留（含batch/调度），不能测到HTTP准入排队、纯CPU计算或网络返回。"
                     "100ms是整个同步查询预算，尚含embedding/向量检索等环节；task与HTTP调用未关联，不能认定同一个请求的总耗时，"
                     "也不能用不同总体或跨时钟的分位数相减补齐缺段。多个task/child也不能当多个HTTP调用或相加为请求耗时。"
                     "本分布能检验provider驻留本身是否已接近预算，不能单独完成100ms预算归因或证明取消导致的资源节省。\n\n"
                     "时钟依据来自协调方核验的4de092659主源：system_clock-relative，非monotonic。"
                     "每窗clock-evidence绑定当前binary SHA、campaign manifest、complete receipt、process/runtime PID/argv及closure SHA；"
                     "负跨度和span内倒退invalid保留。全部原始task事件见各窗task-spans.jsonl。未启动服务、Go、HTTP或负载。\n")
    write(ROOT / "DELIVERY.json", dict(status="PASS_OFFLINE_BOUND_LOG_ANALYSIS", files={path.relative_to(ROOT).as_posix(): sha(path.read_bytes())
        for path in sorted(ROOT.rglob("*")) if path.is_file() and "__pycache__" not in path.parts}, input_file_sha256=pins,
        no_runtime_or_load_commands=True, scope=selection["scope"]))
    print(json.dumps(dict(windows=4, pooled_slot_residency=report["pooled_slot_residency"],
                         per_window=[dict(name=row["name"], **row["slot_residency"]) for row in windows],
                         delivery_sha256=sha((ROOT / "DELIVERY.json").read_bytes()))))


if __name__ == "__main__":
    main()
