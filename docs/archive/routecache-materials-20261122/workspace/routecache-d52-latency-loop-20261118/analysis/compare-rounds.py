"""Compare same-protocol completed gateway arms while displaying each round's direct baseline."""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name):
    report = json.loads((HERE/f"{name}-summary.json").read_bytes())
    return {p["concurrency"]:p for p in report["pairs"]}


def number(x):
    return f"{x:.2f}"


def decode_clock_rows(prefix, pairs, levels):
    rows = []
    for level in levels:
        path = HERE / f"{prefix}-C{level}-engine-stages.json"
        if not path.is_file():
            continue
        engines = json.loads(path.read_bytes())
        for role, window in zip(("D", "G"), pairs[level]["windows"], strict=True):
            client = json.loads((HERE / f"{prefix}-C{level}-{role}.json").read_bytes())
            if client["window"] != window:
                raise ValueError("Decode clock belongs to a different native window")
            model = engines[role]
            stats = model["window_histogram_delta"].get("request_decode_time_seconds", {})
            outputs = client["overall"]["origin_output_tokens"]
            visible = client["overall"]["decode_ms"]
            n = client["overall"]["origin_successful"]
            if (not n or stats.get("count") != n or outputs["n"] != n or visible["n"] != n or
                    model["successful_origin"] != n or model["before_vs_start_ms"] >= 0 or
                    model["last_scrape_vs_drain_ms"] < 0):
                rows.append(f"| C{level} {role} | {n} | — | — | — |")
                continue
            tokens = round(outputs["mean"] * n) - n
            if tokens <= 0:
                rows.append(f"| C{level} {role} | {n} | {tokens} | — | — |")
                continue
            rows.append(f"| C{level} {role} | {n} | {tokens} | {stats['mean_ms'] * n / tokens:.2f} | "
                        f"{visible['mean'] * n / tokens:.2f} |")
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("candidate")
    p.add_argument("--control", default="control")
    p.add_argument("--diagnostics", help="Shared storage and JIT report prefix for a multi-round job.")
    args = p.parse_args()
    control, trial = load(args.control), load(args.candidate)
    cs = sorted(control.keys() & trial.keys())
    lines = [f"# D52 {args.candidate} 与 {args.control} 实测对照（{'、'.join(f'C{c}' for c in cs)}）", "",
        "每档对应各一对实测窗口。先列每轮独立直连 D，再列网关 G，时延单位为毫秒。正收益表示 G 低于当轮 D。", "",
        "| 并发 | D TTFT P99 原 → 新 | G TTFT P99 原 → 新 | G 对当轮 D 收益 | G 回源 TPOT 均值原 → 新 | G 对当轮 D 收益 | G 回源 TPOT P99 原 → 新 |",
        "|---:|---:|---:|---:|---:|---:|---:|"]
    for c in cs:
        old,new = control[c],trial[c]
        def change(role,metric):
            return " → ".join(number(v["arms"][role][metric]) for v in (old,new))
        def gains(metric):
            return " → ".join(f"{100*v['gain'][metric]:+.2f}%" for v in (old,new))
        lines.append(f"| {c} | {change('D','ttft_p99_ms')} | {change('G','ttft_p99_ms')} | {gains('ttft_p99_ms')} | {change('G','origin_tpot_mean_ms')} | {gains('origin_tpot_mean_ms')} | {change('G','origin_tpot_p99_ms')} |")
    lines += ["", "开场按客户端首秒发起的真实回源记录计数。“冷改派”取最终路由日志中因候选策略改变选点的记录。探测单独计数。最慢 1% 按同批请求计算。主导阶段按实测总耗时除以慢请求总数排序，命中和回源混合时保留统一分母。", "",
        "| 并发 | 候选开场回源 | 冷改派 | 冷 / 过期探测 | 四副本分布 0a / 0b / 1a / 1b | 慢请求数原 → 新 | 主导阶段均值原 → 新 |",
        "|---:|---:|---:|---:|---:|---:|---|"]
    for c in cs:
        old,new = control[c],trial[c]
        routes = new["origin_route_strategy_by_backend"]["first_second"]
        count = lambda key:sum(routes.get(key,{}).values())
        endpoints = [sum(d.get("qwen-gpu"+n,0) for d in routes.values()) for n in ("0-a","0-b","1-a","1-b")]
        tops = []
        for window in (old,new):
            stages = window["slow_ttft_cohort"]["ranked_pretoken_stage_ms"]
            top = next(iter(stages))
            tops.append(f"{top} {number(stages[top]['observed_sum_divided_by_tail_n_ms'])}")
        lines.append(f"| {c} | {sum(endpoints)} | {count('first_token_cold_gpu')} | {count('first_token_cold_probe')} / {count('first_token_stale_probe')} | {' / '.join(map(str,endpoints))} | {old['slow_ttft_cohort']['n']} → {new['slow_ttft_cohort']['n']} | {' → '.join(tops)} |")
    lines += ["", "### 网关首字各阶段 P99", "",
              "每格给出新窗口的 P99 毫秒数和记录该阶段的成功请求数。空白表示缺测。连接等待等上游子阶段可能嵌套，不能把表内各列相加。", "",
              "| 阶段 | " + " | ".join(f"C{c}（成功 {trial[c]['arms']['G']['successful']}）" for c in cs) + " |",
              "|---|" + "---:|" * len(cs)]
    observations = [trial[c]["gateway_pretoken_p99"]["overall"]["stages"] for c in cs]
    for key in sorted({k for stages in observations for k in stages}):
        cells = [f"{v[key]['p99_ms']:.2f}（{v[key]['n']}）" if key in v else "" for v in observations]
        lines.append(f"| {key} | " + " | ".join(cells) + " |")
    clocks = decode_clock_rows(args.candidate, trial, cs)
    if clocks:
        lines += ["", "### 回源解码的引擎与客户端计时", "",
                  "将整窗引擎解码时间和客户端首个至末个内容的时间分别求和，再除以回源的首 token 之后的总 token 数，"
                  "单位为 ms/token。两个时钟的起止定义不同。验收表中的 TPOT 仍按请求取算术均值。缺测表示完整计数或采样边界未核齐。", "",
                  "| 并发和路径 | 成功回源 | 首 token 后的 token 总数 | 引擎 | 客户端 |",
                  "|---|---:|---:|---:|---:|", *clocks]
    diagnostics = args.diagnostics or args.candidate
    selected_windows = {name for c in cs for name in trial[c]["windows"]}
    storage_file = HERE/f"{diagnostics}-storage-health.json"
    if storage_file.is_file():
        for arm, health in json.loads(storage_file.read_bytes())["windows"].items():
            if arm in selected_windows and health["collection_descriptor_error_log_lines"]:
                counter = health["after_prime_counter_delta"]
                lines += ["", f"{arm} 出现 Qdrant 文件描述符耗尽。预热后记录到 {counter['stores']} 次语义写入、"
                          f"{counter['failures']} 次依赖失败、{counter['hits']} 次命中。"
                          f"该窗用于存储故障诊断。[存储回执]({storage_file.name})"]
    jit_file = HERE/f"{diagnostics}-jit-events.json"
    if jit_file.is_file():
        jit = json.loads(jit_file.read_bytes())["windows"]
        for c in cs:
            d,g = trial[c]["windows"]
            counts = [sum(v["count"] for v in jit[x].values()) for x in (d,g) if x in jit]
            if len(counts)==2 and counts[0]!=counts[1]:
                lines += ["", f"C{c} 的 D/G 窗分别记录 {counts[0]}/{counts[1]} 条推理期即时编译警告。"
                          f"解释首轮首字差异时须计入这个开场条件。[逐副本记录]({jit_file.name})"]
    lines += ["", f"[原协议逐层统计]({args.control}-summary.json) [候选逐层统计]({args.candidate}-summary.json)", ""]
    (HERE/f"{args.candidate}-vs-{args.control}.md").write_text("\n".join(lines),encoding="utf-8")


if __name__ == "__main__":
    main()
