#!/usr/bin/env python3
"""聚合 4-Mock 异构压测多轮结果，输出基线 vs 网关对比表。

用法：python tools/bench/aggregate-4mock.py <产物目录>
"""
import json
import os
import statistics
import sys


def load(out_dir):
    rows = []
    for name in sorted(os.listdir(out_dir)):
        if not name.startswith("summary_") or not name.endswith(".json"):
            continue
        with open(os.path.join(out_dir, name), encoding="utf-8") as f:
            d = json.load(f)
        if "error" in d:
            print(f"  [跳过] {name}: {d['error']}")
            continue
        rows.append(d)
    return rows


def agg(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return {
        "mean": round(statistics.mean(values), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "median": round(statistics.median(values), 3),
    }


def main():
    out_dir = sys.argv[1]
    rows = load(out_dir)
    if not rows:
        print("没有可用结果")
        return 1

    by = {}
    for r in rows:
        by.setdefault((r["concurrency"], r["face"]), []).append(r)

    print(f"产物目录: {out_dir}")
    print(f"轮次样本: {len(rows)}")
    print()

    table = []
    for conc in sorted({k[0] for k in by}):
        for face in ("baseline", "gateway"):
            rs = by.get((conc, face))
            if not rs:
                continue
            row = {
                "concurrency": conc,
                "face": face,
                "rounds": len(rs),
                "rps": agg([r["rps"] for r in rs]),
                "ttft_p99": agg([r["ttft_ms"]["p99"] for r in rs]),
                "ttft_p50": agg([r["ttft_ms"]["p50"] for r in rs]),
                "ttft_avg": agg([r["ttft_ms"]["avg"] for r in rs]),
                "tpot_p99": agg([r["tpot_ms"]["p99"] for r in rs]),
                "tpot_avg": agg([r["tpot_ms"]["avg"] for r in rs]),
                "latency_p99": agg([r["latency_ms"]["p99"] for r in rs]),
                "slow_share": agg([r["slow_share"] for r in rs]),
                "req_count": agg([r["request_count"] for r in rs]),
                "error_rate": agg([r["error_rate"] for r in rs]),
                "duration_s": agg([r["benchmark_duration"] for r in rs]),
                "output_tput": agg([r["output_token_throughput"] for r in rs]),
            }
            table.append(row)

    hdr = (f"{'并发':>5} {'面':>9} {'轮':>2} {'RPS':>9} {'TTFT_p99':>10} {'TTFT_p50':>9} "
           f"{'TPOT_p99':>9} {'TPOT_avg':>9} {'总延迟p99':>10} {'慢节点占比':>10} {'请求数':>8} {'失败率':>7}")
    print(hdr)
    print("-" * len(hdr))
    for row in table:
        print(f"{row['concurrency']:>5} {row['face']:>9} {row['rounds']:>2} "
              f"{row['rps']['mean']:>9.2f} {row['ttft_p99']['mean']:>10.1f} {row['ttft_p50']['mean']:>9.1f} "
              f"{row['tpot_p99']['mean']:>9.2f} {row['tpot_avg']['mean']:>9.2f} {row['latency_p99']['mean']:>10.1f} "
              f"{row['slow_share']['mean'] * 100:>9.1f}% {row['req_count']['mean']:>8.0f} "
              f"{row['error_rate']['mean']:>6.2f}%")

    print()
    print("=" * 78)
    print("基线（轮询直连） vs 网关（动态路由开启）")
    print("=" * 78)
    for conc in sorted({k[0] for k in by}):
        b = by.get((conc, "baseline"))
        g = by.get((conc, "gateway"))
        if not b or not g:
            continue

        def m(rs, path):
            vals = []
            for r in rs:
                cur = r
                for p in path:
                    cur = cur.get(p) if isinstance(cur, dict) else None
                    if cur is None:
                        break
                if cur is not None:
                    vals.append(cur)
            return statistics.mean(vals) if vals else None

        print(f"\n【{conc} 并发】")
        for label, path in (("RPS", ["rps"]),
                            ("TTFT p99 (ms)", ["ttft_ms", "p99"]),
                            ("TTFT p50 (ms)", ["ttft_ms", "p50"]),
                            ("TPOT p99 (ms)", ["tpot_ms", "p99"]),
                            ("TPOT avg (ms)", ["tpot_ms", "avg"]),
                            ("总延迟 p99 (ms)", ["latency_ms", "p99"]),
                            ("慢节点流量占比", ["slow_share"])):
            bv, gv = m(b, path), m(g, path)
            if bv is None or gv is None:
                continue
            if path == ["slow_share"]:
                print(f"  {label:<18} 基线 {bv * 100:6.1f}%   →   网关 {gv * 100:6.1f}%   "
                      f"(下降 {(bv - gv) * 100:5.1f} 个百分点)")
            elif path == ["rps"]:
                print(f"  {label:<18} 基线 {bv:8.2f}   →   网关 {gv:8.2f}   "
                      f"({(gv - bv) / bv * 100:+.1f}%)")
            else:
                delta = (gv - bv) / bv * 100 if bv else 0
                better = "改善" if delta < 0 else "劣化"
                print(f"  {label:<18} 基线 {bv:8.2f}   →   网关 {gv:8.2f}   "
                      f"({delta:+.1f}% {better})")

    out_path = os.path.join(out_dir, "aggregate_result.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"out_dir": out_dir, "table": table, "raw": rows}, f, ensure_ascii=False, indent=2)
    print(f"\n聚合结果已写入: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
