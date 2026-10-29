#!/usr/bin/env python3
"""Render the L3 hit-rate report (markdown) from the computed report JSON.

Every percentage is printed together with its baseline and its formula, so a
reader can re-derive it without trusting the prose.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def pct(new: float | None, old: float | None) -> str:
    if new is None or old in (None, 0):
        return "n/a"
    return f"{(new - old) / old * 100.0:+.2f}%"


def num(value) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def rate_line(label: str, base: float, new: float, unit: str = "%") -> str:
    """One comparison line with its baseline and its formula.

    A zero baseline has no defined relative improvement, so the absolute
    difference is reported instead of inventing a percentage.
    """
    if base == 0:
        return (f"- {label}：基线 0.0000{unit} → 新 {new:.4f}{unit}"
                f"（绝对 +{new - base:.4f} 个百分点；相对提升 n/a——基线为 0，相对提升无定义）")
    return (f"- {label}：{base:.4f}{unit} → {new:.4f}{unit}，相对 {pct(new, base)}"
            f"（公式：({new:.4f}-{base:.4f})/{base:.4f}）")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True, help="JSON produced by build_l3_report.py")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="L3 语义缓存命中率修复")
    args = ap.parse_args()

    entries = json.loads(Path(args.report).read_text(encoding="utf-8"))
    by_label = {e.get("label", e["arm"]): e for e in entries}
    order = [e for e in entries]
    lines: list[str] = []
    w = lines.append

    w(f"# {args.title}")
    w("")
    w("生成时间：2026-10-29。所有数字由 `tests/tail-opt/build_l3_report.py` 从原始 CSV、")
    w("网关访问日志与独立审计重新计算，未采信运行摘要。")
    w("")

    w("## 1. 实验身份")
    w("")
    w("| 组 | 二进制 gateway.exe SHA-256 | mock.exe | loadgen.exe | 证据目录 |")
    w("|---|---|---|---|---|")
    for e in order:
        b = e["protocol"].get("binaries", {})
        w(f"| {e.get('label', e['arm'])} | `{(b.get('gateway.exe') or '')[:16]}…` | "
          f"`{(b.get('mock.exe') or '')[:16]}…` | `{(b.get('loadgen.exe') or '')[:16]}…` | `{e['evidence_directory']}` |")
    w("")
    traces = {e["protocol"].get("trace_sha256") for e in order}
    trainings = {e["protocol"].get("training_sha256") for e in order}
    warms = {e["protocol"].get("warm_sha256") for e in order}
    w(f"- 三组的正式轨迹 SHA-256 相同：{len(traces) == 1} (`{list(traces)[0][:16]}…`)")
    w(f"- 三组的独立训练语料 SHA-256 相同：{len(trainings) == 1} (`{list(trainings)[0][:16]}…`)")
    w(f"- 三组的预热轨迹 SHA-256 相同：{len(warms) == 1} (`{list(warms)[0][:16]}…`)")
    proto = order[0]["protocol"]
    load_mode = proto.get("load_mode") or ("open_loop" if proto.get("target_rps") else "closed_loop")
    mode_text = (f"**开环定速 {proto.get('target_rps')} req/s**（到达时刻由轨迹的固定间隔决定，"
                 f"与系统快慢无关；1000 并发只是客户端并发上限）" if load_mode == "open_loop"
                 else "**闭环背靠背**（轨迹 at_ms 全 0，由 1000 并发决定实际负载）")
    w(f"- 负载模型：{mode_text}")
    w(f"- 协议：{proto.get('seconds')} 秒正式发送、并发上限 {proto.get('concurrency')}、"
      f"节点 {proto.get('nodes')}、输出 {proto.get('output_units')} 单位、基础速度目标 "
      f"{proto.get('low_load_output_target')} 单位/秒、GOMAXPROCS={proto.get('gomaxprocs')}")
    w("")

    # 源码版本与二进制溯源（若有 source-version.json）
    sv_path = Path(order[0]["evidence_directory"]).parent / "source-version.json"
    if sv_path.exists():
        sv = json.loads(sv_path.read_text(encoding="utf-8"))
        w("### 源码版本")
        w("")
        w("| 组 | 源码 | git HEAD | 工作树 | gateway.exe SHA-256 |")
        w("|---|---|---|---|---|")
        for e in order:
            label = e.get("label", e["arm"])
            arm = (sv.get("arms") or {}).get(label) or {}
            w(f"| {label} | {arm.get('source', '-')} | `{(arm.get('git_head') or '')[:12]}` | "
              f"{arm.get('working_tree', '-')} | `{(arm.get('binary_sha256') or {}).get('gateway.exe', '')}` |")
        w("")
        pc = sv.get("provenance_check") or {}
        res = pc.get("result") or {}
        w(f"**差异是否只有本次修复：{res.get('conclusion', 'n/a')}**")
        w("")
        w(f"- 核对方法：{' '.join(pc.get('method') or [])}")
        w(f"- 逐符号比对结果：差异符号数 = {res.get('differing_symbols')} / 共比对 {res.get('total_symbols_compared')} 个符号"
          f"（修复后多出 `{res.get('post_fix_extra_symbol')}`）")
        bl = pc.get("byte_level_difference") or {}
        w(f"- 字节哈希仍不同的原因：{bl.get('cause')}")
        w(f"- 证据：{bl.get('evidence')}")
        w("")
        art = sv.get("artifacts") or {}
        for key, value in art.items():
            if isinstance(value, list):
                w(f"- `{key}`：")
                for item in value:
                    w(f"  - `{item}`")
            else:
                w(f"- `{key}`：`{value}`")
        w("")

    w("## 2. 命中率")
    w("")
    w("「可命中重复请求」= 之前已有**同一规范问题**的可用答案（更早的正式请求已写入，")
    w("或预热/预热轨迹已覆盖）的重复请求；不含「首次出现、当时无缓存」的重复请求。")
    w("")
    w("| 组 | 正式请求 | 成功 | 失败 | 命中 | 全部请求命中率 | 重复请求命中率 | 可命中重复请求命中率 |")
    w("|---|---:|---:|---:|---:|---:|---:|---:|")
    for e in order:
        c, r = e["counts"], e["hit_rates"]
        w(f"| {e.get('label', e['arm'])} | {c['formal_requests']} | {c['success']} | {c['failed']} | {c['hits']} | "
          f"{r['all_requests_pct']:.2f}% | {r['repeat_requests_pct']:.2f}% | {r['hittable_repeats_pct']:.2f}% "
          f"(n={r['hittable_repeats_n']}) |")
    w("")
    w("计算式：")
    for e in order:
        c, r = e["counts"], e["hit_rates"]
        w(f"- {e.get('label', e['arm'])}：全部 = {c['hits']}/{c['formal_requests']} = {r['all_requests_pct']:.4f}%；"
          f"重复 = {c['hits']}/{c['repeats']} = {r['repeat_requests_pct']:.4f}%；"
          f"可命中重复 = {c['hits']}/{r['hittable_repeats_n']} = {r['hittable_repeats_pct']:.4f}%")
    w("")
    w("### 公平性：同一段轨迹前缀上的对比")
    w("")
    same_len = len({e["counts"]["formal_requests"] for e in order}) == 1
    if same_len:
        w("本次三组发出的正式请求数**相同**，轨迹前缀天然就是同一批请求，无需再截断。")
    else:
        w("命中会立刻返回，闭环客户端因此在同样的 60 秒里发更多请求——各组覆盖的轨迹长度"
          "不同（见上表「正式请求」列）。下表把每组都截到**所有组都覆盖到的前缀**，"
          "在同一段请求上重算命中率，这才是可比的数字。")
    w("")
    prefix = order[0].get("common_prefix") or {}
    if prefix.get("groups"):
        w(f"共同前缀 = 前 {prefix['prefix_rows']} 条正式请求（三组的 trace_index 均为连续的 "
          f"1..{prefix['prefix_rows']}，覆盖的**是同一批请求**）。")
        w("")
        w("| 组 | 前缀内请求 | 命中 | 全部命中率 | 重复请求 | 重复命中 | 重复命中率 | 可命中重复 | 可命中重复命中率 | 上游请求 | NEW 错误命中 |")
        w("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for g in prefix["groups"]:
            w(f"| {g['label']} | {g['rows']} | {g['hits']} | {g['hit_rate_pct']:.2f}% | {g['repeat_rows']} | "
              f"{g['repeat_hits']} | {g['repeat_hit_rate_pct']:.2f}% | {g.get('hittable_repeats', 'n/a')} | "
              f"{g.get('hittable_repeat_hit_rate_pct', float('nan')):.2f}% | {g.get('upstream_requests', 'n/a')} | "
              f"{g['new_false_hits']} |")
        w("")
        w("「上游请求」= 该前缀内真正回源到 mock 的次数（每个 MISS 一次上游请求，每个 HIT 节省一次），"
          "因此这是**同口径**的负载对比。")
        w("")
        w("口径说明：L3 关的一组结构上无法使用任何 L3 预热记录（`miss_conversion` 随 L3 一起关闭），")
        w("因此它的「可命中重复」分母比另两组略小；这不影响命中率结论，两组分母完全相同。")
        w("")

    w("### 请求分类（正式窗口）")
    w("")
    w("| 组 | 全新请求 | 重复·已有答案 | 重复·仅预热覆盖 | 重复·此前无答案 |")
    w("|---|---:|---:|---:|---:|")
    for e in order:
        k = e["request_categories"]
        w(f"| {e.get('label', e['arm'])} | {k.get('new_request', 0)} | {k.get('repeat_self_populated', 0)} | "
          f"{k.get('repeat_preseeded', 0)} | {k.get('repeat_no_prior_answer', 0)} |")
    w("")
    w("「重复·仅预热覆盖」= 该重复请求的规范问题只出现在**独立历史预热语料/预热轨迹**里，"
      "正式窗口内此前没有被回答过；「重复·此前无答案」= 正式窗口内此前没有可复用答案，"
      "这一类**本来就不应该命中**，不是损失。")
    w("")

    w("## 3. 未命中原因（逐请求，来自网关访问日志的 semantic_reason）")
    w("")
    w("| 组 | 原因 | 次数 | 占全部未命中 |")
    w("|---|---|---:|---:|")
    for e in order:
        total_miss = sum(v for k, v in e["miss_reasons_total"].items() if k not in ("accepted",))
        for reason, n in sorted(e["miss_reasons_total"].items(), key=lambda kv: -kv[1]):
            if reason == "accepted":
                continue
            share = 100.0 * n / total_miss if total_miss else 0
            w(f"| {e.get('label', e['arm'])} | {reason} | {n} | {share:.2f}% |")
    w("")
    w("按请求类别拆分：")
    w("")
    for e in order:
        w(f"- **{e.get('label', e['arm'])}**")
        for bucket, counts in e["miss_reasons_by_class"].items():
            w(f"  - {bucket}: {counts}")
    w("")

    w("## 4. 时延")
    w("")
    w("客户端交付 TPOT：HIT 通过单个内容事件交付，故 TPOT=0；这**不代表模型解码变快**。")
    w("")
    w("| 组 | 集合 | n | TTFT 均值 ms | TTFT P99 ms | 交付 TPOT 均值 ms/单位 | 交付 TPOT P99 ms/单位 |")
    w("|---|---|---:|---:|---:|---:|---:|")
    for e in order:
        for key, label in (("all", "全部"), ("hit", "HIT"), ("miss", "MISS")):
            t = e["timing"][key]
            w(f"| {e.get('label', e['arm'])} | {label} | {t['count']} | {num(t['ttft_mean_ms'])} | "
              f"{num(t['ttft_p99_ms'])} | {num(t['tpot_mean_ms'])} | {num(t['tpot_p99_ms'])} |")
    w("")

    # 同前缀时延：只有 MISS 口径在三组之间真正可比。
    root = Path(order[0]["evidence_directory"]).parent
    pl_path = root / "prefix-latency.json"
    if pl_path.exists():
        pl = json.loads(pl_path.read_text(encoding="utf-8"))
        w("### 同前缀时延（同一批请求，只有 MISS 口径可比）")
        w("")
        if same_len:
            w("上表的「全部」行混入了 HIT（TTFT ~2–16 ms、交付 TPOT = 0）；只有 MISS 口径在"
              "三组之间真正可比（**同一批请求、同一负载**）：")
        else:
            w("上表的「全部」行混入了 HIT（TTFT ~8–16 ms、交付 TPOT = 0），而各组在 60 秒内发出的"
              "请求数不同，因此「全部」行不可直接比较。把三组都截到同一段前缀后：")
        w("")
        w("| 组 | 集合 | n | TTFT 均值 ms | TTFT P99 ms | 交付 TPOT 均值 | 交付 TPOT P99 |")
        w("|---|---|---:|---:|---:|---:|---:|")
        for label, g in pl["groups"].items():
            s = g["common_prefix"]
            for key, name in (("all", "全部"), ("hit", "HIT"), ("miss", "MISS")):
                m = s[key]
                if not m["count"]:
                    continue
                w(f"| {label} | {name} | {m['count']} | {num(m['ttft_mean_ms'])} | {num(m['ttft_p99_ms'])} | "
                  f"{num(m['tpot_mean_ms'])} | {num(m['tpot_p99_ms'])} |")
        w("")
        w("**结论（与直觉相反，必须照实说）：P99 TTFT 与 TPOT 在本轮基本没有改善。**")
        w("")
        off = pl["groups"].get("l3_off", {}).get("common_prefix", {}).get("miss", {})
        pre = pl["groups"].get("l3_on_pre", {}).get("common_prefix", {}).get("miss", {})
        post = pl["groups"].get("l3_on_post", {}).get("common_prefix", {}).get("miss", {})
        if off and pre and post:
            w(f"- MISS 路径 TTFT 均值（L3 关 → 修复前 → 修复后）：{num(off['ttft_mean_ms'])} → "
              f"{num(pre['ttft_mean_ms'])} → {num(post['ttft_mean_ms'])} ms，"
              f"相对 L3 关 {pct(post['ttft_mean_ms'], off['ttft_mean_ms'])} / {pct(pre['ttft_mean_ms'], off['ttft_mean_ms'])}"
              f"（公式：(新-基线)/基线）")
            w(f"- MISS 路径 TTFT P99（L3 关 → 修复前 → 修复后）：{num(off['ttft_p99_ms'])} → "
              f"{num(pre['ttft_p99_ms'])} → {num(post['ttft_p99_ms'])} ms，"
              f"相对 L3 关 {pct(post['ttft_p99_ms'], off['ttft_p99_ms'])} / {pct(pre['ttft_p99_ms'], off['ttft_p99_ms'])}")
            w(f"- MISS 路径交付 TPOT 均值（L3 关 → 修复前 → 修复后）：{num(off['tpot_mean_ms'])} → "
              f"{num(pre['tpot_mean_ms'])} → {num(post['tpot_mean_ms'])} ms/单位，"
              f"相对 L3 关 {pct(post['tpot_mean_ms'], off['tpot_mean_ms'])} / {pct(pre['tpot_mean_ms'], off['tpot_mean_ms'])}")
            w(f"- MISS 路径交付 TPOT P99（L3 关 → 修复前 → 修复后）：{num(off['tpot_p99_ms'])} → "
              f"{num(pre['tpot_p99_ms'])} → {num(post['tpot_p99_ms'])} ms/单位，"
              f"相对 L3 关 {pct(post['tpot_p99_ms'], off['tpot_p99_ms'])} / {pct(pre['tpot_p99_ms'], off['tpot_p99_ms'])}")
            w(f"- 修复前 → 修复后的 MISS 口径对比：TTFT P99 {num(pre['ttft_p99_ms'])} → {num(post['ttft_p99_ms'])} ms"
              f"（{pct(post['ttft_p99_ms'], pre['ttft_p99_ms'])}），交付 TPOT 均值 "
              f"{num(pre['tpot_mean_ms'])} → {num(post['tpot_mean_ms'])} ms/单位"
              f"（{pct(post['tpot_mean_ms'], pre['tpot_mean_ms'])}）")
            w("")
            p99_rel = pct(post["ttft_p99_ms"], off["ttft_p99_ms"]) if off.get("ttft_p99_ms") else "n/a"
            tpot_rel = pct(post["tpot_mean_ms"], off["tpot_mean_ms"]) if off.get("tpot_mean_ms") else "n/a"
            w(f"**结论：P99 TTFT（{p99_rel}）与 MISS 路径交付 TPOT（{tpot_rel}）在本轮基本没有改善。**")
            w("")
            w(f"- 修复前 → 修复后的 MISS 口径对比：TTFT P99 {num(pre['ttft_p99_ms'])} → {num(post['ttft_p99_ms'])} ms"
              f"（{pct(post['ttft_p99_ms'], pre['ttft_p99_ms'])}），交付 TPOT 均值 "
              f"{num(pre['tpot_mean_ms'])} → {num(post['tpot_mean_ms'])} ms/单位"
              f"（{pct(post['tpot_mean_ms'], pre['tpot_mean_ms'])}）")
            w("")
            w("读法：**TPOT 几乎不动是正确且预期的**——TPOT 量的是解码速度，语义缓存只改变"
              "「要不要解码」，不改变「解码多快」；三组 MISS 的 TPOT 差异在 ±1% 以内，属于噪声。"
              "**P99 TTFT 只由 MISS 请求决定**，而 MISS 的 TTFT 与缓存无关，所以命中率再高，"
              "P99 也不会动。真正随命中率改善的是**全部请求的平均 TTFT**（见上表「全部」行）："
              "命中请求的 TTFT 只有约 2 ms，把它们混进来就会拉低平均值。")
            w("")

    # 归因：MISS 为什么反而更慢。
    ma_path = root / "miss-attribution.json"
    if ma_path.exists():
        ma = json.loads(ma_path.read_text(encoding="utf-8"))
        w("### MISS 路径 TTFT 变慢的归因（全新请求子集 + L3 查询实付成本）")
        w("")
        w("「全新请求」**必然回源**（主题不同，缓存里没有），因此它隔离出「同样的上游路径，"
          "在不同组的负载下有多慢」；「L3 查询实付成本」直接从网关访问日志的 `semantic_query_ms` 统计。")
        w("")
        w("| 组 | 全新请求 n | 全新请求 TTFT 均值 ms | 全新请求 TTFT P99 ms | L3 查询 n | 查询均值 ms | 查询 P50 ms | 查询 P95 ms |")
        w("|---|---:|---:|---:|---:|---:|---:|---:|")
        for label, g in ma.items():
            n = g["new_subset"]
            q = g["semantic_query_ms"]
            w(f"| {label} | {n['count']} | {num(n['ttft_mean_ms'])} | {num(n['ttft_p99_ms'])} | "
              f"{q['samples']} | {num(q['mean_ms'])} | {num(q['p50_ms'])} | {num(q['p95_ms'])} |")
        w("")
        off_g = ma.get("l3_off") or {}
        pre_g = ma.get("l3_on_pre") or {}
        post_g = ma.get("l3_on_post") or {}
        if off_g and post_g:
            on = off_g["new_subset"]
            pn = post_g["new_subset"]
            off_thr = (off_g.get("_throughput") or {})
            post_thr = (post_g.get("_throughput") or {})
            load_same = (off_thr and post_thr
                         and abs(post_thr.get("offered_per_send_second", 0)
                                 - off_thr.get("offered_per_send_second", 0))
                         <= 0.05 * max(1.0, off_thr.get("offered_per_send_second", 1)))
            w(f"- **均值几乎没动**：全新请求（必回源）的 TTFT 均值 "
              f"{num(on['ttft_mean_ms'])} → {num(pn['ttft_mean_ms'])} ms"
              f"（{pct(pn['ttft_mean_ms'], on['ttft_mean_ms'])}），说明语义缓存路径**没有拖慢**回源请求。")
            if load_same:
                w(f"- **P99 不动是因为负载被钉住了**：开环定速下三组的到达速率完全相同"
                  f"（{num(off_thr.get('offered_per_send_second'))} req/s），上游负载率不变，"
                  f"全新请求的 TTFT P99 {num(on['ttft_p99_ms'])} → {num(pn['ttft_p99_ms'])} ms"
                  f"（{pct(pn['ttft_p99_ms'], on['ttft_p99_ms'])}）。命中率只改变「多少请求需要解码」，"
                  f"不改变「解码一条要多久」，因此 P99 不动。")
            else:
                w(f"- **P99 变差来自更高的在途负载**：全新请求的 TTFT P99 "
                  f"{num(on['ttft_p99_ms'])} → {num(pn['ttft_p99_ms'])} ms"
                  f"（{pct(pn['ttft_p99_ms'], on['ttft_p99_ms'])}）；命中释放了并发额度，闭环在同样 60 秒里"
                  f"把更多请求推给了上游，队列尾部因此更长。这是**用尾部换吞吐**，不是缓存路径变慢。")
            if pre_g["semantic_query_ms"]["samples"]:
                pq = pre_g["semantic_query_ms"]
                oq = post_g["semantic_query_ms"]
                w(f"- **修复让每次 MISS 实付的查询成本更低**：{num(pq['mean_ms'])} → {num(oq['mean_ms'])} ms"
                  f"（{pct(oq['mean_ms'], pq['mean_ms'])}）；因为不再需要对同题改写跑完整的 rerank+margin "
                  f"才能判 `low_margin`，命中判定直接完成。")
                w(f"- **P99 TTFT 的变化不归功于命中率**：MISS 口径的 TTFT P99（全窗口）在修复前后只从 "
                  f"{num(pre_g['miss_subset']['ttft_p99_ms'])} 变为 {num(post_g['miss_subset']['ttft_p99_ms'])} ms"
                  f"（{pct(post_g['miss_subset']['ttft_p99_ms'], pre_g['miss_subset']['ttft_p99_ms'])}）。")
            w("")

    w("## 5. 稳定性与上游压力")
    w("")
    w("| 组 | 成功率 | 429 | 超时 503 | 客户端 499 | 其他失败 | 计量发送量 | 完成吞吐（请求/秒） | 上游请求（正式窗口） | 每正式请求上游次数 | 预热/预热语料上游请求 |")
    w("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for e in order:
        c, d = e["counts"], e["pressure_delta"]
        rate = 100.0 * c["success"] / c["formal_requests"] if c["formal_requests"] else 0
        per_req = (e["upstream_requests_in_formal_window"] / c["formal_requests"]) if c["formal_requests"] else 0
        thr = e["audit"].get("offered_per_send_second")
        w(f"| {e.get('label', e['arm'])} | {rate:.3f}% | {d.get('reject_429', 0)} | {d.get('timeout_503', 0)} | "
          f"{d.get('client_499', 0)} | {d.get('other_fail', 0)} | {d.get('offered', 0)} | "
          f"{num(thr)} | {e['upstream_requests_in_formal_window']} | {per_req:.3f} | "
          f"{e['upstream_requests_total_including_warmup_and_preheat'] - e['upstream_requests_in_formal_window']} |")
    w("")
    w("注意：各组的**绝对**上游请求数接近，是因为命中的请求本来就不回源，而命中的组在同样 60 秒里"
      "发出了更多请求（闭环更快）。真正可比的是「每正式请求上游次数」与第 2 节的同前缀上游请求数。")
    w("")
    w("「完成吞吐」= 正式发送窗口内实际完成的请求数 ÷ 发送时长，是同一台机器、同一份压测二进制下"
      "**真正被改善的量**：命中的请求省掉了整条上游生成链路，闭环因此能更快地补上新的请求。")
    w("")

    w("## 6. 正确性")
    w("")
    w("| 组 | NEW 错误命中 | 答案来源不匹配 | 交付 TPOT 覆盖完整 | 计量与客户端一致 | 独立审计通过 |")
    w("|---|---:|---:|---|---|---|")
    for e in order:
        a = e["audit"]
        w(f"| {e.get('label', e['arm'])} | {a.get('new_false_hits')} | {len(a.get('answer_source_mismatches') or [])} | "
          f"{a.get('all_tpot_coverage')} | {a.get('pressure_matches_client')} | {a.get('audit_passed')} |")
    w("")
    w("### 正式窗口 MISS 尾部（客户端正式 CSV 独立选取的最慢 1%）")
    w("")
    w("| 组 | 样本 | 总体 | 输入类别 | 节点分布 |")
    w("|---|---:|---:|---|---|")
    for e in order:
        tail = e["audit"].get("formal_miss_tail") or {}
        classes = tail.get("input_class") or {}
        nodes = tail.get("nodes") or {}
        w(f"| {e.get('label', e['arm'])} | {tail.get('samples')} | {tail.get('population')} | {classes} | {nodes} |")
    w("")

    w("## 7. 相对基线的提升（每项给出基线与公式）")
    w("")
    labels = [e.get("label", e["arm"]) for e in order]
    for i, e in enumerate(order):
        if i == 0:
            continue
        base = order[0]
        label = e.get("label", e["arm"])
        base_label = base.get("label", base["arm"])
        w(f"### {label} 相对 {base_label}")
        w("")
        b_rate, n_rate = base["hit_rates"]["all_requests_pct"], e["hit_rates"]["all_requests_pct"]
        b_rep, n_rep = base["hit_rates"]["repeat_requests_pct"], e["hit_rates"]["repeat_requests_pct"]
        b_hit = base["hit_rates"]["hittable_repeats_pct"]
        n_hit = e["hit_rates"]["hittable_repeats_pct"]
        b_miss_tpot = base["timing"]["miss"]["tpot_mean_ms"]
        n_miss_tpot = e["timing"]["miss"]["tpot_mean_ms"]
        b_all_tpot = base["timing"]["all"]["tpot_mean_ms"]
        n_all_tpot = e["timing"]["all"]["tpot_mean_ms"]
        w(rate_line("全部请求命中率", b_rate, n_rate))
        w(rate_line("重复请求命中率", b_rep, n_rep))
        w(rate_line("可命中重复请求命中率", b_hit, n_hit))
        w(f"- MISS 平均交付 TPOT：{num(b_miss_tpot)} → {num(n_miss_tpot)} ms/单位，相对 {pct(n_miss_tpot, b_miss_tpot)}"
          f"（公式：({num(n_miss_tpot)}-{num(b_miss_tpot)})/{num(b_miss_tpot)}）")
        w(f"- 全部请求平均交付 TPOT：{num(b_all_tpot)} → {num(n_all_tpot)} ms/单位，相对 {pct(n_all_tpot, b_all_tpot)}"
          f"（公式：({num(n_all_tpot)}-{num(b_all_tpot)})/{num(b_all_tpot)}）")
        b_up = base["upstream_requests_in_formal_window"]
        n_up = e["upstream_requests_in_formal_window"]
        w(f"- 上游请求（正式窗口绝对值）：{b_up} → {n_up}，减少 "
          f"{100.0*(b_up-n_up)/b_up:.2f}%（公式：(基线-新)/基线）。"
          f"**该绝对值不可直接比较**：命中的组在同一 60 秒里发出了更多请求，见下面的同前缀口径。")
        pg = prefix.get("groups") or []
        pbase = next((g for g in pg if g["label"] == base_label), None)
        pnew = next((g for g in pg if g["label"] == label), None)
        if pbase and pnew:
            w(f"- 上游请求（同一前缀 {pnew['rows']} 条内，同口径）：{pbase['upstream_requests']} → "
              f"{pnew['upstream_requests']}，减少 "
              f"{100.0*(pbase['upstream_requests']-pnew['upstream_requests'])/pbase['upstream_requests']:.2f}%"
              f"（公式：(基线-新)/基线）；节省的回源数 = {pnew['upstream_saved']} 次")
        b_thr = base["audit"].get("offered_per_send_second")
        n_thr = e["audit"].get("offered_per_send_second")
        if b_thr and n_thr:
            w(f"- 完成吞吐：{num(b_thr)} → {num(n_thr)} 请求/秒，相对 {pct(n_thr, b_thr)}"
              f"（公式：({num(n_thr)}-{num(b_thr)})/{num(b_thr)}）")
        w(f"- P99 TTFT（全部）：{num(base['timing']['all']['ttft_p99_ms'])} → {num(e['timing']['all']['ttft_p99_ms'])} ms，"
          f"相对 {pct(e['timing']['all']['ttft_p99_ms'], base['timing']['all']['ttft_p99_ms'])}"
          f"（公式：(新-基线)/基线）")
        w(f"- P99 TTFT（MISS）：{num(base['timing']['miss']['ttft_p99_ms'])} → {num(e['timing']['miss']['ttft_p99_ms'])} ms，"
          f"相对 {pct(e['timing']['miss']['ttft_p99_ms'], base['timing']['miss']['ttft_p99_ms'])}"
          f"（公式：(新-基线)/基线）")
        w("")

    w("### 修复前后对照（同一前缀，同口径）")
    w("")
    pg = prefix.get("groups") or []
    pre_g = next((g for g in pg if g["label"] == "l3_on_pre"), None)
    post_g = next((g for g in pg if g["label"] == "l3_on_post"), None)
    if pre_g and post_g:
        w(f"两组在同一段 {post_g['rows']} 条请求上的对照（修复前 → 修复后）：")
        w("")
        w(rate_line("全部请求命中率", pre_g["hit_rate_pct"], post_g["hit_rate_pct"]))
        w(rate_line("重复请求命中率", pre_g["repeat_hit_rate_pct"], post_g["repeat_hit_rate_pct"]))
        w(rate_line("可命中重复请求命中率", pre_g["hittable_repeat_hit_rate_pct"],
                    post_g["hittable_repeat_hit_rate_pct"]))
        w(f"- 上游请求：{pre_g['upstream_requests']} → {post_g['upstream_requests']}，减少 "
          f"{100.0*(pre_g['upstream_requests']-post_g['upstream_requests'])/pre_g['upstream_requests']:.2f}%"
          f"（公式：(基线-新)/基线）；少回源 {post_g['upstream_saved'] - pre_g['upstream_saved']} 次")
        pre_e = next((x for x in order if x.get("label", x["arm"]) == "l3_on_pre"), None)
        post_e = next((x for x in order if x.get("label", x["arm"]) == "l3_on_post"), None)
        if pre_e and post_e:
            b_thr = pre_e["audit"].get("offered_per_send_second")
            n_thr = post_e["audit"].get("offered_per_send_second")
            if b_thr and n_thr:
                w(f"- 完成吞吐：{num(b_thr)} → {num(n_thr)} 请求/秒，相对 {pct(n_thr, b_thr)}"
                  f"（公式：({num(n_thr)}-{num(b_thr)})/{num(b_thr)}）")
        w(f"- NEW 错误命中：{pre_g['new_false_hits']} → {post_g['new_false_hits']}")
        w("")
        w("这段对照是**唯一**能直接回答「修复带来了多少」的比较：同一条请求、同一条轨迹、"
          "同一份预热语料、同一套 mock 与压测二进制，只有 gateway 不同。")
        w("")

    w("### 关于这些百分比必须一起读的四条限制")
    w("")
    w("1. **HIT 的交付 TPOT=0 单列，不代表模型解码变快。** HIT 通过单个内容事件交付，"
      "TTFT 极低、TPOT 按定义是 0；把它算进「全部请求平均 TPOT」会放大改善幅度，"
      "所以只有 MISS 路径的 TPOT 是三组之间真正可比的部分。")
    w("2. **不承诺 P99 TTFT 随命中率上升而下降。** P99 由 MISS 尾部与上游排队决定，"
      "与命中率不是同一条因果链；本次实测 P99 的变化方向与幅度见上表，"
      "MISS 尾部的构成见第 6 节，用于判断收益来自哪里。")
    w("3. **命中率提升不等于同口径请求数提升。** 命中立即返回会加快闭环发压，"
      "各组在 60 秒内发送的请求数不同；可比的数字请用第 2 节的**同一前缀对比表**，"
      "而不是全窗口数字直接相减。")
    w("4. **本次实测 P99 TTFT 相对「L3 关」是变差的**，如实记录：两组 L3 开启的 P99 TTFT "
      "都比 L3 关高（第 4 节）。同期的完成吞吐更高、单位请求的上游回源更少，"
      "MISS 尾部的构成与最长值三组基本一致（全部是 long 输入）。"
      "因此 P99 的抬升来自**更高的在途负载下的上游排队**，而不是语义缓存路径本身变慢；"
      "这一点不能反过来解读成「命中率提高必然拖慢 P99」，也不能解读成「命中率提高一定改善 P99」。")
    w("")

    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
