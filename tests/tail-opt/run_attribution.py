#!/usr/bin/env python3
"""Fresh-process, fixed-arrival controls; never modifies gateway/Mock behavior."""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import threading
import time
import urllib.request
from pathlib import Path

import reproduce as base
import run_baseline_ledger as frozen


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def make_trace(source, target, count, rate, bimodal=False):
    """Preserve frozen request bodies; change only the explicit arrival schedule.

    The separate bimodal fixture changes max_tokens, never the frozen baseline.
    """
    with source.open(encoding="utf-8") as src, target.open("w", encoding="utf-8") as dst:
        for index in range(count):
            try:
                row = json.loads(next(src))
            except StopIteration:
                raise ValueError(f"source contains fewer than {count} records") from None
            row.update(i=index + 1, at_ms=round(index * 1000 / rate), warmup=False)
            if bimodal:
                row["max_tokens"] = 64 if index % 2 == 0 else 512
            dst.write(json.dumps(row, ensure_ascii=False) + "\n")


def summarize(folder, ports, seconds, expected_count=None, direct=False):
    import analyze_baseline_ledger as ledger

    logs = ledger.load_log(folder / "gateway.log") if (folder / "gateway.log").exists() else {}
    rows = ledger.load_rows(folder, {}, logs)
    for row in rows:
        if row["_node_pool"] == "unassigned":
            for index, port in enumerate(ports):
                if f":{port}" in row.get("target_url", ""):
                    row["backend_id"] = f"node-{index + 1}"
                    row["_node_pool"] = ledger.node_pool(row)
    result = ledger.summarize_round(rows)
    result["load"] = ledger.load_rho(folder)
    result["dispatch_lag_ms"] = ledger.quantiles([
        float(row["dispatch_lag_ns"]) / 1e6 for row in rows if row.get("dispatch_lag_ns")
    ])
    result["client_connection_wait_ms"] = ledger.quantiles([
        float(row["connection_wait_ns"]) / 1e6 for row in rows if row.get("connection_wait_ns")
    ])
    result["scheduled_rate"] = len(rows) / seconds
    result["backend_counts"] = {
        name: sum(row.get("backend_id") == name for row in rows)
        for name in [f"node-{i}" for i in range(1, 5)]
    }
    result["audit"] = {
        "expected_count": expected_count,
        "observed_count": len(rows),
        "count_matches": expected_count is None or len(rows) == expected_count,
        "unique_request_ids": len({row.get("request_id") for row in rows if row.get("request_id")}),
        "known_request_ids": sum(bool(row.get("request_id")) for row in rows),
        "request_id_expected": not direct,
        "unique_trace_indices": len({row.get("trace_index") or row.get("index") for row in rows}),
        "gateway_log_expected": not direct,
        "gateway_log_join_n": sum(row.get("_log") is not None for row in rows),
        "missing_ttft_n": sum(row.get("_ttft") is None for row in rows),
        "missing_dispatch_lag_n": sum(not row.get("dispatch_lag_ns") for row in rows),
        "short_output_n": sum(ledger.num(row, "completion_tokens") != ledger.num(row, "max_tokens") for row in rows if row["_ok"]),
    }
    result["audit"]["identity_valid"] = (
        result["audit"]["count_matches"]
        and result["audit"]["unique_request_ids"] == result["audit"]["known_request_ids"]
        and result["audit"]["unique_trace_indices"] == len(rows)
    )
    result["by_output"] = {}
    for units in sorted({row.get("max_tokens") for row in rows if row.get("max_tokens")}):
        group = [row for row in rows if row.get("max_tokens") == units]
        result["by_output"][units] = {
            "n": len(group),
            "ttft": ledger.quantiles([r["_ttft"] for r in group if r["_ok"] and r["_ttft"] is not None]),
            "tpot": ledger.quantiles([r["_tpot"] for r in group if r["_tpot"] is not None]),
        }
    # CDF arrays belong in raw evidence, not the compact campaign summary.
    for item in result["cdf"].values():
        item.pop("ttft", None)
        item.pop("tpot", None)
    return result


def run_arm(out, binaries, trace, warm, arm, number, count, rate, concurrency, env, threshold=256, queue_attempts=None):
    folder = out / f"r{number}-{arm}-{rate:g}rps"
    folder.mkdir()
    (folder / "warm").mkdir()
    (folder / "measured").mkdir()
    ports = []
    while len(ports) < 5:
        port = base.free_port()
        if port not in ports:
            ports.append(port)
    gp, ports = ports[0], ports[1:]
    owned, scraper = [], None
    stop = threading.Event()
    try:
        for index, port in enumerate(ports):
            proc = base.spawn(frozen.mock_cmd(binaries / "mock.exe", port, index), folder / f"mock-{index+1}.log", env)
            owned.append(proc)
            base.wait_http(f"http://127.0.0.1:{port}/health", proc, 20)
        url = f"http://127.0.0.1:{gp}"
        direct = arm == "direct_rr"
        if not direct:
            corpus = folder / "independent-corpus.jsonl"
            corpus.write_text("", encoding="utf-8")
            cfg = frozen.gateway_config(gp, ports, corpus)
            cfg["routing"]["strategy"] = "first_token"
            if queue_attempts is not None:
                cfg["routing"]["queue"]["max_redispatch_attempts"] = queue_attempts
            if arm == "queue_budget_2001":
                cfg["routing"]["queue"]["max_redispatch_attempts"] = 2001
            if arm.startswith("pools_"):
                overflow = "shared" if arm == "pools_shared_256" else "supplemental"
                cfg["routing"]["pools"] = dict(
                    enabled=True, tpot_output_token_threshold=threshold,
                    ttft=dict(members=["node-1", "node-2"], reserved_slots=64, overflow=overflow),
                    tpot=dict(members=["node-3", "node-4"], reserved_slots=64, overflow=overflow),
                )
            save(folder / "gateway.json", cfg)
            override = ["-routing=round_robin"] if arm == "gateway_rr" else []
            proc = base.spawn([str(binaries / "gateway.exe"), "-config", str(folder / "gateway.json"), *override], folder / "gateway.log", env)
            owned.append(proc)
            base.wait_http(url + "/readyz", proc, 60)
            save(folder / "config-hash.json", {"semantic_sha256": frozen.config_hash(cfg), "routing_override": override})
        targets = ["-direct-targets", ",".join(f"http://127.0.0.1:{p}" for p in ports)] if direct else ["-url", url]
        common = [str(binaries / "loadgen.exe"), *targets, "-key", base.KEY, "-model", "mock", "-request-timeout", "30s"]
        base.run([*common, "-trace", str(warm), "-concurrency", "64", "-out-dir", str(folder / "warm"), "-label", "warm"], base.ROOT, env, folder / "warm.log")
        # Warmup is fully drained before opening the measured arrival clock.
        scraper = threading.Thread(target=frozen.scrape_loop,
            args=(folder, ports, url if not direct else "http://127.0.0.1:0", stop, lambda **_: None), daemon=True)
        scraper.start()
        started = time.time()
        base.run([*common, "-trace", str(trace), "-concurrency", str(concurrency),
            "-connection-warm", "0", "-dial-concurrency", "128",
            "-trace-timeout", f"{int(count/rate)+90}s", "-drain", "30s",
            "-out-dir", str(folder / "measured"), "-csv", str(folder / "measured/requests.csv"), "-label", arm],
            base.ROOT, env, folder / "measured.log")
        metrics_scraped = False
        if not direct:
            request = urllib.request.Request(url + "/metrics", headers={"Authorization": "Bearer " + base.KEY})
            try:
                with urllib.request.urlopen(request, timeout=5) as response:
                    (folder / "metrics.prom").write_bytes(response.read())
                metrics_scraped = True
            except Exception as exc:
                save(folder / "metrics-error.json", {"error": str(exc)})
        stop.set()
        scraper.join(timeout=5)
        meta = dict(arm=arm, round=number, rate=rate, count=count, trace_sha256=base.sha256(trace),
                    wall_seconds=time.time()-started, ports=ports, folder=folder.name, metrics_scraped=metrics_scraped)
        save(folder / "run.json", meta)
    finally:
        stop.set()
        if scraper:
            scraper.join(timeout=5)
        for proc in reversed(owned):
            base.stop(proc)
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
                proc.wait(timeout=10)
    # Logs are closed before joining request IDs.
    meta["summary"] = summarize(folder, ports, count / rate, count, direct)
    save(folder / "summary.json", meta["summary"])
    if not meta["summary"]["audit"]["identity_valid"]:
        raise RuntimeError(f"request identity/count audit failed: {folder.name}")
    return meta


def report(out, protocol, runs):
    import analyze_baseline_ledger as ledger

    lines = ["# 固定开环归因对照", "", "本报告独立于冻结全冷基线，不作为 50/30 达标证据。", "",
        "直连面使用 loadgen 静态轮询直接访问四个 Mock，无额外代理。gateway_rr 与直连的差异含连接、协议与实际分配时序，不能仅凭两个 P99 相减归为纯转发开销。",
        "每个 arm 使用新进程、同一测量轨迹及相同预热；开环完整回放，不使用 trace-send-for。失败、超时和客户端派发滞后独立报告。", "",
        "| 轮 | arm | RPS | n | 错误率 | 超时率 | TTFT P99 ms | 客户端 TPOT P99 ms | Mock TPOT P99 ms/单位 | 派发滞后 P99 ms |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for run in runs:
        s = run["summary"]
        lines.append(f"| {run['round']} | {run['arm']} | {run['rate']:g} | {s['rates']['offered']} | {ledger.pct(s['rates']['error_rate'])} | {ledger.pct(s['rates']['timeout_rate'])} | {ledger.f(s['ttft']['cold']['p99'])} | {ledger.f(s['tpot']['cold']['p99'],3)} | {ledger.f(s['tpot']['cold']['mock']['p99'],3)} | {ledger.f(s['dispatch_lag_ms']['p99'])} |")
    lines += ["", "## 每节点在途占比及后端等待", "", "在途÷max_inflight 是准入槽占比，不是 GPU 利用率。稳态裁剪按真实采样时间完成。", "",
              "| 轮/arm/RPS | 节点 | 平均在途 | 槽占比均值 | 后端 waiting 均值 |", "| --- | --- | ---: | ---: | ---: |"]
    for run in runs:
        for node, values in run["summary"]["load"].get("nodes", {}).items():
            lines.append(f"| {run['round']}/{run['arm']}/{run['rate']:g} | {node} | {ledger.f(values['inflight']['mean'])} | {ledger.pct(values['rho']['mean'])} | {ledger.f(values['waiting']['mean'])} |")
    lines += ["", "## 限制", "", "- 完整逐请求数据、输出档、连接等待、网关阶段和配对窗口诊断见 summary.json；缺测不填零。",
              "- 直连 Mock 不回传 request_id，客户端以固定 trace_index/target_url 保留身份；Mock 阶段日志无法逐请求连接，窗口配对缺失明确报告。CSV 内完整 Mock decode 诊断仍与该请求同行。",
              "- 少于一万条的 arm 标为探索性；三轮也不自动代表显著性或真实引擎性能。",
              "- Mock/客户端 TPOT 计时窗口不同，仅并列展示；配对正文窗口差值仍是边界近似，不是纯网关开销。",
              "- 普通分流仍可能全部落在 weak 曲线封顶区；节点在途超过 56 后 TPOT 对进一步分流不敏感。", ""]
    (out / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    save(out / "results.json", dict(protocol=protocol, runs=runs))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True, help="frozen evidence directory containing bin, measured and warm traces")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--stage", choices=["comparison", "gradient", "pools", "pools-shared", "queue-budget"], default="comparison")
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--rate", type=float, default=80)
    parser.add_argument("--rates", default="40,60,80,120,160")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--concurrency", type=int, default=4096)
    parser.add_argument("--warm-count", type=int, default=0, help="0 keeps the complete frozen warm trace; positive values are smoke-only")
    args = parser.parse_args()
    if args.count < 1 or args.rate <= 0 or args.rounds < 1 or args.concurrency < 1:
        parser.error("count, rate, rounds and concurrency must be positive")
    source = args.source.resolve()
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    root = Path(os.environ.get("MAAS_GATEWAY_ARTIFACTS_ROOT", base.ROOT.parent))
    out = (args.out or root / f"tail-attribution-{args.stage}-{stamp}").resolve()
    out.mkdir(parents=True, exist_ok=False)
    rates = [float(v) for v in args.rates.split(",")] if args.stage == "gradient" else [args.rate]
    if not all(r > 0 for r in rates):
        parser.error("rates must be positive")
    binaries = source / "bin"
    warm = source / "warm.jsonl"
    if args.warm_count:
        if args.warm_count < 1:
            parser.error("warm-count must be nonnegative")
        warm = out / "smoke-warm.jsonl"
        with (source / "warm.jsonl").open(encoding="utf-8") as src, warm.open("w", encoding="utf-8") as dst:
            for index, line in enumerate(src):
                if index >= args.warm_count:
                    break
                dst.write(line)
    protocol = dict(stage=args.stage, count=args.count, rates=rates, rounds=args.rounds,
        concurrency=args.concurrency, exploratory=args.count < 10000, gomaxprocs=1, connection_warm=0,
        source_trace_sha256=base.sha256(source / "measured.jsonl"),
        warm_sha256=base.sha256(warm), warm_count_override=args.warm_count,
        binaries={name: base.sha256(binaries / f"{name}.exe") for name in ["gateway", "mock", "loadgen"]},
        scripts={name: base.sha256(Path(__file__).parent / name) for name in ["run_attribution.py", "analyze_baseline_ledger.py"]},
        pool_distribution_threshold=288 if args.stage == "pools" else None,
        pool_overflow="shared" if args.stage == "pools-shared" else "supplemental" if args.stage == "pools" else None,
        pool_threshold_note="64/512 fixture: thresholds 256 and midpoint 288 classify identically; third arm is a repeat, not independent evidence" if args.stage == "pools" else None,
        explicit_redispatch_attempts=2001 if args.stage == "queue-budget" else None,
        mock=dict(base_latency_ms=[438,876,438,876], tpot_ns=9500000, max_inflight=512,
            queue_threshold=16, queue_slope_ms=4, max_queue_delay_ms=400, batch_profile="weak", prefix_cache_capacity=0))
    save(out / "protocol.json", protocol)
    env = dict(GOMAXPROCS="1", MAAS_GATEWAY_PROJECT_ROOT=str(base.ROOT))
    runs = []
    arms = {"comparison": ["direct_rr", "gateway_rr", "gateway_first"],
            "gradient": ["gateway_first"],
            "pools": ["gateway_first", "pools_256", "pools_distribution"],
            "pools-shared": ["pools_shared_256"],
            "queue-budget": ["queue_budget_2001"]}[args.stage]
    for rate in rates:
        trace = out / f"trace-{rate:g}.jsonl"
        make_trace(source / "measured.jsonl", trace, args.count, rate, args.stage in {"pools", "pools-shared"})
        for number in range(1, args.rounds + 1):
            order = arms[(number-1) % len(arms):] + arms[:(number-1) % len(arms)]
            for arm in order:
                save(out / "status.json", dict(state="running", round=number, arm=arm, rate=rate, completed=len(runs)))
                print(json.dumps(dict(out=str(out), round=number, arm=arm, rate=rate, completed=len(runs))), flush=True)
                try:
                    run = run_arm(out, binaries, trace, warm, arm, number, args.count, rate, args.concurrency, env,
                        threshold=288 if arm == "pools_distribution" else 256)
                except BaseException as exc:
                    save(out / "status.json", dict(state="failed", round=number, arm=arm, rate=rate, completed=len(runs), error=str(exc)))
                    raise
                runs.append(run)
                report(out, protocol, runs)
    save(out / "status.json", dict(state="complete", completed=len(runs)))
    print(str(out / "REPORT.md"), flush=True)


if __name__ == "__main__":
    main()
