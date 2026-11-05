#!/usr/bin/env python3
"""Fresh-process, fixed-arrival controls; never modifies gateway/Mock behavior."""
from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import json
import os
import threading
import time
import urllib.request
from pathlib import Path

import reproduce as base
import run_baseline_ledger as frozen
import compact_evidence
import compact_for_report

# The direct baseline distributes over the same Mock nodes with the client's own
# static round robin (`loadgen -direct-targets`, protocol manifest
# `access_mode=direct_static_round_robin`).  No proxy process sits between the
# client and the Mock, so the baseline is the competition's "direct backend"
# wording rather than a second gateway.
ARM_DIRECT = "direct_rr"
ARM_GATEWAY_RR = "gateway_rr"
ARM_GATEWAY_FIRST = "gateway_first"
ARM_GATEWAY_DELIVERY = "gateway_delivery"

# Local admin credential for the derived delivery configuration. It is a
# placeholder for the experiment only and never leaves the loopback host.
ADMIN_KEY = "sk-tail-opt-admin"

# Calibrations applied to a delivery template so that the optimised arm faces
# the same backend resources as the direct arm.  Every entry is recorded in
# protocol.json and in the per-round `gateway.json`.
DELIVERY_CALIBRATIONS = [
    "server.listen -> the round's ephemeral loopback port",
    "auth.api_keys / auth.admin_api_keys -> the local test keys (no real credential)",
    "models -> one model named 'mock' with four endpoints on this round's four Mock ports",
    "collector.metrics_label_filters -> [model_name=mock] (the Mock's -model-name is mock)",
    "routing.max_concurrency_per_instance -> 512 (the Mock's own -max-inflight; the templates ship a demo placeholder)",
    "routing.queue -> enabled / short 2048 / long 2048 / max_wait 2000ms / retry_interval 1ms (only when the template omits it)",
    "routing.admission -> disabled (only when the template omits it; no admission rejection the direct arm cannot experience)",
    "routing.input_isolation -> disabled (only when the template omits it)",
    "cache.l2.driver -> memory (no Redis service exists in this local experiment; one gateway process, so the hit semantics are the same)",
    "cache.l3 -> disabled and its environment placeholders removed (this round measures the L3-off main path)",
]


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


def trim_mock_log(path: Path) -> dict:
    """Keep only the per-request Mock stage fields the analysis reads.

    `compact_evidence.compact_mock_log` already folds the bulky dump.  This
    second pass drops the fields no analysis touches, which keeps the retained
    evidence inside the disk budget.  The kept set covers everything the
    paired-window computation and the per-node attribution read, so the
    recomputed metrics are unchanged.
    """
    keep = ("status", "request_id", "backend_id", "output_unit",
            "first_content_elapsed_ms", "decode_start_elapsed_ms", "decode_wall_ms",
            "output_work_units", "queue_end_elapsed_ms", "prefill_start_elapsed_ms",
            "prefill_end_elapsed_ms", "batch_profile", "stream")
    if not path.exists():
        return {"skipped": "missing"}
    before = path.stat().st_size
    lines, kept, other = [], 0, 0
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            start = line.find("{")
            record = None
            if start >= 0:
                try:
                    parsed = json.loads(line[start:])
                except json.JSONDecodeError:
                    parsed = None
                if isinstance(parsed, dict):
                    record = parsed
            if record is None or record.get("event") != "mock_request_stages":
                other += 1
                lines.append(line.rstrip("\n"))
                continue
            lines.append(json.dumps({key: record[key] for key in keep if key in record},
                                    ensure_ascii=False, separators=(",", ":")))
            kept += 1
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"file": path.name, "records": kept, "other_lines": other,
            "bytes_before": before, "bytes_after": path.stat().st_size,
            "kept_fields": list(keep)}


def git_state() -> dict:
    """Version identity of the measured tree: commit, dirty state and patch hash.

    The commit alone does not describe the measured binary; the worktree patch
    hash and the binary hashes do.
    """
    import subprocess

    def run(*args: str) -> str:
        proc = subprocess.run(["git", *args], cwd=base.ROOT, capture_output=True, text=True)
        return proc.stdout.strip()

    status = run("status", "--porcelain")
    diff = subprocess.run(["git", "diff", "HEAD"], cwd=base.ROOT, capture_output=True).stdout
    return {
        "commit": run("rev-parse", "HEAD"),
        "branch": run("rev-parse", "--abbrev-ref", "HEAD"),
        "dirty": bool(status),
        "status_porcelain": status.splitlines(),
        "untracked_files": [line[3:] for line in status.splitlines() if line.startswith("??")],
        "worktree_patch_sha256": hashlib.sha256(diff).hexdigest(),
        "worktree_patch_bytes": len(diff),
        "note": "the commit alone does not describe the measured binary; the patch hash and the binary hashes do",
    }


def semantic_config_hash(cfg: dict) -> str:
    """Port-independent hash of a gateway configuration.

    The listen address, the per-round upstream URLs and the corpus path are
    replaced by stable placeholders so that two rounds that differ only in
    their ephemeral ports hash the same.  Delivery templates do not carry a
    `cache.miss_conversion` block, so the lookup is optional.
    """
    cloned = json.loads(json.dumps(cfg))
    cloned.setdefault("server", {})["listen"] = "127.0.0.1:0"
    for model in cloned.get("models", []):
        for endpoint in model.get("endpoints", []):
            endpoint["url"] = "http://mock/" + str(endpoint.get("id"))
    conversion = cloned.get("cache", {}).get("miss_conversion")
    if isinstance(conversion, dict) and "corpus" in conversion:
        conversion["corpus"] = "independent-corpus.jsonl"
    raw = json.dumps(cloned, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def derive_delivery_config(template_path: Path, gp: int, ports: list[int]) -> tuple[dict, list[str]]:
    """Apply the documented calibrations to a delivery configuration template.

    The template is a repository file so its SHA-256 identifies the profile.
    Only the calibrations listed in DELIVERY_CALIBRATIONS are applied; every
    other key keeps the template's value.
    """
    import yaml  # PyYAML: already required by tests/l3-acceptance in CI.

    raw = yaml.safe_load(template_path.read_text(encoding="utf-8")) or {}
    cfg = json.loads(json.dumps(raw))
    applied: list[str] = []

    cfg.setdefault("server", {})["listen"] = f"127.0.0.1:{gp}"
    applied.append("server.listen")
    auth = cfg.setdefault("auth", {})
    auth["api_keys"] = [base.KEY]
    auth["admin_api_keys"] = [ADMIN_KEY]
    auth["allow_anonymous"] = False
    auth["allow_admin_with_api_key"] = False
    applied.append("auth keys")
    cfg["models"] = [dict(
        name="mock", backend_model="mock", cache_revision="mock-ac-r1", max_context=32768,
        endpoints=[dict(id=f"node-{index + 1}", url=f"http://127.0.0.1:{port}",
                        weight=1, metrics_adapter="vllm") for index, port in enumerate(ports)],
    )]
    applied.append("models -> 4 Mock endpoints (ids node-1..node-4 so the fast/slow attribution stays comparable)")
    cfg.setdefault("collector", {})["metrics_label_filters"] = ["model_name=mock"]
    applied.append("collector.metrics_label_filters")
    routing = cfg.setdefault("routing", {})
    routing["max_concurrency_per_instance"] = 512
    applied.append("routing.max_concurrency_per_instance=512")
    if "queue" not in routing:
        routing["queue"] = dict(enabled=True, short_capacity=2048, long_capacity=2048,
                                max_wait_ms=2000, retry_interval_ms=1)
        applied.append("routing.queue")
    if "admission" not in routing:
        routing["admission"] = dict(enabled=False, fallback="off",
                                    default=dict(max_inflight_requests=512, max_conns=512))
        applied.append("routing.admission=off")
    if "input_isolation" not in routing:
        routing["input_isolation"] = dict(enabled=False)
        applied.append("routing.input_isolation=off")
    cache = cfg.setdefault("cache", {})
    cache["enabled"] = True
    cache.setdefault("l1", dict(max_entries=10000, ttl_seconds=300))
    l2 = cache.setdefault("l2", dict(ttl_seconds=1800))
    l2["driver"] = "memory"
    l2.pop("redis_addr", None)
    applied.append("cache.l2.driver=memory")
    cache["l3"] = {"enabled": False}
    applied.append("cache.l3 disabled")
    return cfg, applied


def run_arm(out, binaries, trace, warm, arm, number, count, rate, concurrency, env, threshold=256, queue_attempts=None,
           delivery_template=None):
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
        direct = arm == ARM_DIRECT
        if not direct:
            corpus = folder / "independent-corpus.jsonl"
            corpus.write_text("", encoding="utf-8")
            if arm == ARM_GATEWAY_DELIVERY:
                cfg, applied = derive_delivery_config(delivery_template, gp, ports)
                save(folder / "delivery-calibrations.json", applied)
            else:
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
            save(folder / "config-hash.json", {"semantic_sha256": semantic_config_hash(cfg), "routing_override": override})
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
            # Release the parent's handle on the log file so the round's logs can
            # be compacted in place after the round is finished.
            handle = getattr(proc, "stdout", None)
            if handle is not None:
                try:
                    handle.close()
                except Exception:
                    pass
    # Logs are closed before joining request IDs.
    meta["summary"] = summarize(folder, ports, count / rate, count, direct)
    save(folder / "summary.json", meta["summary"])
    # Fold the bulky per-candidate dumps in place once the round is summarised.
    # The compaction keeps every request row, the identity fields and the timing
    # fields the audit and the report read; it never deletes a failed request.
    meta["compaction"] = compact_evidence.compact_folder(folder)
    meta["compaction"]["mocks_deep_trim"] = [trim_mock_log(path) for path in sorted(folder.glob("mock-*.log"))]
    meta["compaction"]["report_trim"] = compact_for_report.trim(folder / "gateway.log")
    save(folder / "run.json", meta)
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
    parser.add_argument("--stage", choices=["comparison", "gradient", "pools", "pools-shared", "queue-budget", "ac"], default="comparison")
    parser.add_argument("--binaries", type=Path, default=None,
                        help="directory holding gateway.exe / mock.exe / loadgen.exe; defaults to <source>/bin")
    parser.add_argument("--arms", default="",
                        help="comma-separated arm list overriding the stage default; known arms: "
                             "direct_rr, gateway_rr, gateway_first, gateway_delivery")
    parser.add_argument("--delivery-template", default="config/final.example.yaml",
                        help="repository delivery configuration template for the delivery arm")
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--rate", type=float, default=80)
    parser.add_argument("--rates", default=None,
                        help="comma-separated rates; only the 'gradient' and 'ac' stages use more than one")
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
    stage_arms = {"comparison": [ARM_DIRECT, ARM_GATEWAY_RR, ARM_GATEWAY_FIRST],
                  "gradient": [ARM_GATEWAY_FIRST],
                  "pools": [ARM_GATEWAY_FIRST, "pools_256", "pools_distribution"],
                  "pools-shared": ["pools_shared_256"],
                  "queue-budget": ["queue_budget_2001"],
                  "ac": [ARM_DIRECT, ARM_GATEWAY_DELIVERY]}[args.stage]
    if args.arms:
        arms = [item.strip() for item in args.arms.split(",") if item.strip()]
        known = set(stage_arms) | {ARM_DIRECT, ARM_GATEWAY_RR, ARM_GATEWAY_FIRST, ARM_GATEWAY_DELIVERY}
        unknown = [arm for arm in arms if arm not in known]
        if unknown:
            parser.error(f"unknown arm(s): {unknown}")
    else:
        arms = stage_arms
    if args.stage == "ac":
        # The A/C stage runs one frozen rate unless a list is given explicitly.
        rates = [float(v) for v in args.rates.split(",")] if args.rates else [args.rate]
    elif args.stage == "gradient":
        rates = [float(v) for v in (args.rates or "40,60,80,120,160").split(",")]
    else:
        rates = [args.rate]
    if not all(r > 0 for r in rates):
        parser.error("rates must be positive")
    binaries = (args.binaries or (source / "bin")).resolve()
    template = (base.ROOT / args.delivery_template).resolve()
    if ARM_GATEWAY_DELIVERY in arms and not template.exists():
        parser.error(f"delivery template not found: {template}")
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
    # The arrival schedule is part of the frozen workload, so every generated
    # trace is written and hashed **before** the protocol is frozen.
    traces = {}
    for rate in rates:
        trace = out / f"trace-{rate:g}.jsonl"
        make_trace(source / "measured.jsonl", trace, args.count, rate, args.stage in {"pools", "pools-shared"})
        traces[rate] = {"path": trace.name, "sha256": base.sha256(trace),
                        "arrival": "fixed open-loop schedule: at_ms = round(index * 1000 / rate)",
                        "request_bodies": "frozen source records; only i / at_ms / warmup are rewritten"}

    protocol = dict(stage=args.stage, arms=arms, count=args.count, rates=rates, rounds=args.rounds,
        concurrency=args.concurrency, exploratory=args.count < 10000, gomaxprocs=1, connection_warm=0,
        source_trace_sha256=base.sha256(source / "measured.jsonl"),
        warm_sha256=base.sha256(warm), warm_count_override=args.warm_count,
        generated_traces={f"{rate:g}": value for rate, value in traces.items()},
        git=git_state(),
        binaries={name: base.sha256(binaries / f"{name}.exe") for name in ["gateway", "mock", "loadgen"]},
        scripts={name: base.sha256(Path(__file__).parent / name) for name in ["run_attribution.py", "analyze_baseline_ledger.py"]},
        delivery_template=(str(template.relative_to(base.ROOT)) if template.is_relative_to(base.ROOT) else str(template)),
        delivery_template_sha256=(base.sha256(template) if template.exists() else None),
        delivery_calibrations=DELIVERY_CALIBRATIONS,
        arm_definitions={
            ARM_DIRECT: "loadgen -direct-targets over the same four Mock nodes (static round robin by global trace index); no proxy, no cache, no scheduler",
            ARM_GATEWAY_DELIVERY: "the current gateway with the delivery template plus the recorded calibrations",
            ARM_GATEWAY_RR: "the gateway with routing forced to round_robin",
            ARM_GATEWAY_FIRST: "the gateway with routing.strategy=first_token on the frozen experiment config",
        },
        phases=dict(warmup="the complete frozen warm trace, concurrency 64, fully drained before the measured clock",
                    measured="the complete generated trace, open loop, no -trace-send-for window",
                    drain="in-flight requests drain for 30s after the last dispatch"),
        reset=dict(cache="a fresh gateway process per round; the gateway cache starts empty and is warmed only by the warm trace",
                   backend="a fresh Mock set per round; no shared cache is reset and no shared resource is touched",
                   order="the arm order is rotated by one position per round so the wall-clock slot does not favour one arm"),
        criteria=dict(quantile="nearest-rank (the repository-wide convention)",
                       ttft="client-side first non-empty content; the first byte is reported separately and never mixed in",
                       tpot="same-request first-to-last content window divided by (completion_tokens - 1); cache replays are excluded",
                       success="HTTP 200 and request_state=completed; failures stay in the denominator and are reported next to the latency",
                       feasibility="dispatch lag P99 <= 10ms, zero failed requests, identity audit passes, TTFT/TPOT samples classified correctly"),
        pool_distribution_threshold=288 if args.stage == "pools" else None,
        pool_overflow="shared" if args.stage == "pools-shared" else "supplemental" if args.stage == "pools" else None,
        pool_threshold_note="64/512 fixture: thresholds 256 and midpoint 288 classify identically; third arm is a repeat, not independent evidence" if args.stage == "pools" else None,
        explicit_redispatch_attempts=2001 if args.stage == "queue-budget" else None,
        mock=dict(base_latency_ms=[438,876,438,876], tpot_ns=9500000, max_inflight=512,
            queue_threshold=16, queue_slope_ms=4, max_queue_delay_ms=400, batch_profile="weak", prefix_cache_capacity=0))
    save(out / "protocol.json", protocol)
    env = dict(GOMAXPROCS="1", MAAS_GATEWAY_PROJECT_ROOT=str(base.ROOT))
    runs = []
    for rate in rates:
        trace = out / f"trace-{rate:g}.jsonl"
        for number in range(1, args.rounds + 1):
            order = arms[(number-1) % len(arms):] + arms[:(number-1) % len(arms)]
            for arm in order:
                save(out / "status.json", dict(state="running", round=number, arm=arm, rate=rate, completed=len(runs)))
                print(json.dumps(dict(out=str(out), round=number, arm=arm, rate=rate, completed=len(runs))), flush=True)
                try:
                    run = run_arm(out, binaries, trace, warm, arm, number, args.count, rate, args.concurrency, env,
                        threshold=288 if arm == "pools_distribution" else 256,
                        delivery_template=template)
                except BaseException as exc:
                    save(out / "status.json", dict(state="failed", round=number, arm=arm, rate=rate, completed=len(runs), error=str(exc)))
                    raise
                runs.append(run)
                report(out, protocol, runs)
    save(out / "status.json", dict(state="complete", completed=len(runs)))
    print(str(out / "REPORT.md"), flush=True)


if __name__ == "__main__":
    main()
