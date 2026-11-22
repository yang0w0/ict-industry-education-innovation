#!/usr/bin/env python3
"""从 aiperf 产物目录汇总 4-Mock 异构压测结果。

慢节点流量占比需要 mock 侧的完成计数增量。采集方式：
  1) 优先读编排脚本写的 <tag>.dist.json（每轮前后计数差）；
  2) 没有时退回读 mock 日志里的 mock_request_stages 事件，按
     backend_id 统计该轮时间窗内的完成数。

用法：python tools/bench/summarize-4mock.py <产物目录>
"""
import json
import os
import re
import statistics
import sys

NODE_KEYS = {
    "mock-fast-1": "fast1",
    "mock-fast-2": "fast2",
    "mock-slow-1": "slow1",
    "mock-slow-2": "slow2",
}
EVENT_RE = re.compile(r'"backend_id":"([^"]+)"')


def parse_mock_log(path):
    """返回 {node_key: 完成请求数}。"""
    counts = {}
    if not os.path.exists(path):
        return counts
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = EVENT_RE.search(line)
            if not m:
                continue
            node = m.group(1)
            key = NODE_KEYS.get(node)
            if key:
                counts[key] = counts.get(key, 0) + 1
    return counts


def load_face(out_dir, tag):
    export = os.path.join(out_dir, tag, "profile_export_aiperf.json")
    if not os.path.exists(export):
        return None
    with open(export, encoding="utf-8") as f:
        d = json.load(f)

    def g(section, key):
        return (d.get(section) or {}).get(key)

    dist = {}
    dist_path = os.path.join(out_dir, f"{tag}.dist.json")
    if os.path.exists(dist_path):
        with open(dist_path, encoding="utf-8") as f:
            dist = json.load(f)

    return {
        "tag": tag,
        "rps": g("request_throughput", "avg"),
        "ttft": {k: g("time_to_first_token", k) for k in ("avg", "p50", "p95", "p99", "max")},
        "tpot": {k: g("inter_token_latency", k) for k in ("avg", "p50", "p95", "p99", "max")},
        "latency_p99": g("request_latency", "p99"),
        "req_count": g("request_count", "avg"),
        "duration": (d.get("benchmark_duration") or {}).get("avg"),
        "error_rate": (d.get("request_error_rate") or {}).get("avg"),
        "is_complete": d.get("is_complete"),
        "output_tput": g("output_token_throughput", "avg"),
        "dist": dist,
    }


def mean(vals):
    vals = [v for v in vals if v is not None]
    return statistics.mean(vals) if vals else None


def main():
    out_dir = sys.argv[1]
    faces = {}
    for name in sorted(os.listdir(out_dir)):
        p = os.path.join(out_dir, name)
        if not os.path.isdir(p):
            continue
        if not os.path.exists(os.path.join(p, "profile_export_aiperf.json")):
            continue
        parts = name.split("_")
        if len(parts) != 3:
            continue
        face, conc_s, round_s = parts
        conc = int(conc_s.replace("c", ""))
        rnd = int(round_s.replace("r", ""))
        rec = load_face(out_dir, name)
        if rec:
            faces.setdefault((conc, face), []).append(rec)

    print(f"产物目录: {out_dir}")
    print()
    hdr = (f"{'并发':>5} {'面':>9} {'轮':>3} {'RPS':>8} {'TTFT_p99':>9} {'TTFT_p50':>9} "
           f"{'TPOT_p99':>9} {'TPOT_avg':>9} {'总延迟p99':>10} {'请求数':>7} {'失败率':>7} {'时长':>6}")
    print(hdr)
    print("-" * len(hdr))
    for (conc, face) in sorted(faces):
        for rec in faces[(conc, face)]:
            print(f"{conc:>5} {face:>9} {rec['tag'][-1]:>3} {rec['rps']:>8.2f} "
                  f"{rec['ttft']['p99']:>9.1f} {rec['ttft']['p50']:>9.1f} "
                  f"{rec['tpot']['p99']:>9.2f} {rec['tpot']['avg']:>9.2f} "
                  f"{rec['latency_p99']:>10.1f} {rec['req_count']:>7.0f} "
                  f"{rec['error_rate']:>6.2f}% {rec['duration']:>6.1f}")

    print()
    print("=" * 84)
    print("汇总对比（各面多轮均值）")
    print("=" * 84)
    out = {}
    for (conc, face) in sorted(faces):
        rs = faces[(conc, face)]
        out.setdefault(str(conc), {})[face] = {
            "rounds": len(rs),
            "rps": mean([r["rps"] for r in rs]),
            "ttft_p99": mean([r["ttft"]["p99"] for r in rs]),
            "ttft_p50": mean([r["ttft"]["p50"] for r in rs]),
            "ttft_avg": mean([r["ttft"]["avg"] for r in rs]),
            "tpot_p99": mean([r["tpot"]["p99"] for r in rs]),
            "tpot_avg": mean([r["tpot"]["avg"] for r in rs]),
            "latency_p99": mean([r["latency_p99"] for r in rs]),
            "req_count": mean([r["req_count"] for r in rs]),
            "error_rate": mean([r["error_rate"] for r in rs]),
            "duration": mean([r["duration"] for r in rs]),
        }

    for conc, sides in sorted(out.items(), key=lambda kv: int(kv[0])):
        b, g = sides.get("baseline"), sides.get("gateway")
        print(f"\n【{conc} 并发】")
        if not b or not g:
            continue
        print(f"  {'指标':<20}{'基线(轮询直连)':>16}{'网关(动态路由)':>16}{'变化':>12}")
        print("  " + "-" * 64)
        for label, key, unit in (("RPS", "rps", ""), ("TTFT p99", "ttft_p99", " ms"),
                                 ("TTFT p50", "ttft_p50", " ms"), ("TTFT 平均", "ttft_avg", " ms"),
                                 ("TPOT p99", "tpot_p99", " ms"), ("TPOT 平均", "tpot_avg", " ms"),
                                 ("总延迟 p99", "latency_p99", " ms")):
            bv, gv = b[key], g[key]
            if bv is None or gv is None:
                continue
            delta = (gv - bv) / bv * 100 if bv else 0
            arrow = "↑" if delta > 0 else "↓"
            better = "" if key == "rps" else ("（改善）" if delta < 0 else "（劣化）")
            print(f"  {label:<20}{bv:>15.2f}{unit}{gv:>15.2f}{unit}   {arrow}{abs(delta):.1f}%{better}")

    # 慢节点流量占比：用 mock 日志按 backend_id 统计（每轮全量日志）
    print()
    print("=" * 84)
    print("各节点完成请求数（来自 Mock 侧计数，按 backend_id 归属）")
    print("=" * 84)
    totals = parse_mock_log(os.path.join(out_dir, "mock-mock-fast-1.log"))
    for node in NODE_KEYS:
        p = os.path.join(out_dir, f"mock-{node}.log")
        c = parse_mock_log(p)
        totals[node] = sum(c.values())
    grand = sum(totals.values())
    print(f"  {'节点':<16}{'完成请求数':>12}{'占比':>10}")
    for node, c in totals.items():
        print(f"  {node:<16}{c:>12}{c / grand * 100:>9.1f}%" if grand else f"  {node:<16}{c:>12}    n/a")
    slow = totals.get("mock-slow-1", 0) + totals.get("mock-slow-2", 0)
    print(f"\n  全程慢节点占比: {slow / grand * 100:.1f}%（基线为 50%，网关占比更低即调度有效）"
          if grand else "")

    with open(os.path.join(out_dir, "summary_result.json"), "w", encoding="utf-8") as f:
        json.dump({"out_dir": out_dir, "summary": out,
                   "mock_node_totals": totals}, f, ensure_ascii=False, indent=2)
    print(f"\n汇总已写入: {os.path.join(out_dir, 'summary_result.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
