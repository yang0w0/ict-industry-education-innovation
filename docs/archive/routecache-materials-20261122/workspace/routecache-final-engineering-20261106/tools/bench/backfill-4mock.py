#!/usr/bin/env python3
"""从已完成的 aiperf 产物回填汇总 JSON。

用途：压测跑完后（或中途）扫描产物目录，对每个 face 目录读取
profile_export_aiperf.json，并结合各 mock 的完成计数增量，算出
RPS / TTFT / TPOT / 慢节点流量占比。

慢节点占比无法从 aiperf 导出里读出来（导出不含实例维度），必须用
mock 侧 mock:requests_completed_total 的增量按节点归属统计。
因此本脚本读取每个轮次前后由编排脚本写下的 .dist.json 快照。

用法：python tools/bench/backfill-4mock.py <产物目录>
"""
import json
import os
import sys


def read_dist(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    out_dir = sys.argv[1]
    summaries = []
    for name in sorted(os.listdir(out_dir)):
        if not (name.startswith("summary_") and name.endswith(".json")):
            continue
        with open(os.path.join(out_dir, name), encoding="utf-8") as f:
            d = json.load(f)
        if "error" in d:
            continue
        summaries.append(d)
    print(f"已有汇总: {len(summaries)} 个")

    # 产物目录下的 <face>_c<conc>_r<round> 子目录里取 aiperf 导出
    for name in sorted(os.listdir(out_dir)):
        sub = os.path.join(out_dir, name)
        if not os.path.isdir(sub):
            continue
        export = os.path.join(sub, "profile_export_aiperf.json")
        if not os.path.exists(export):
            continue
        with open(export, encoding="utf-8") as f:
            d = json.load(f)

        # 解析 face/conc/round
        parts = name.split("_")
        if len(parts) != 3:
            continue
        face, conc_s, round_s = parts
        conc, rnd = int(conc_s.replace("c", "")), int(round_s.replace("r", ""))
        tag = f"{face}_c{conc}_r{rnd}"
        out_path = os.path.join(out_dir, f"summary_{tag}.json")
        if os.path.exists(out_path):
            with open(out_path, encoding="utf-8") as f:
                if "error" not in json.load(f):
                    continue

        def g(section, key):
            return (d.get(section) or {}).get(key)

        dist = read_dist(os.path.join(out_dir, f"{tag}.dist.json")) or {}
        d1 = dist.get("fast1", 0)
        d2 = dist.get("fast2", 0)
        d3 = dist.get("slow1", 0)
        d4 = dist.get("slow2", 0)

        out = {
            "face": face,
            "concurrency": conc,
            "round": rnd,
            "rps": g("request_throughput", "avg"),
            "ttft_ms": {k: g("time_to_first_token", k) for k in ("avg", "p50", "p95", "p99", "max", "count")},
            "tpot_ms": {k: g("inter_token_latency", k) for k in ("avg", "p50", "p95", "p99", "max", "count")},
            "latency_ms": {k: g("request_latency", k) for k in ("avg", "p50", "p95", "p99", "max")},
            "output_token_throughput": g("output_token_throughput", "avg"),
            "request_count": g("request_count", "avg"),
            "error_rate": (d.get("request_error_rate") or {}).get("avg"),
            "completed_request_count": (d.get("completed_request_count") or {}).get("avg"),
            "is_complete": d.get("is_complete"),
            "benchmark_duration": (d.get("benchmark_duration") or {}).get("avg"),
            "total_isl": (d.get("total_isl") or {}).get("avg"),
            "total_osl": (d.get("total_osl") or {}).get("avg"),
            "backend_distribution": {"fast1": d1, "fast2": d2, "slow1": d3, "slow2": d4},
        }
        tot = d1 + d2 + d3 + d4
        out["slow_share"] = round((d3 + d4) / tot, 4) if tot else None
        out["fast_share"] = round((d1 + d2) / tot, 4) if tot else None
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print(f"回填 {tag}: RPS={out['rps']} TTFT_p99={out['ttft_ms']['p99']} "
              f"TPOT_p99={out['tpot_ms']['p99']} 慢节点={out['slow_share']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
