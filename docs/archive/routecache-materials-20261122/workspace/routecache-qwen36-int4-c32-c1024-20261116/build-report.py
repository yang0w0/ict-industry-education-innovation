import csv
import html
import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent
results = json.loads((ROOT / "all-results.json").read_text(encoding="utf-8"))
runtime = json.loads((ROOT / "runtime-spec.json").read_text(encoding="utf-8"))
live = json.loads((ROOT / "live-service-receipt.json").read_text(encoding="utf-8"))
levels = [32, 64, 128, 256, 512, 1024]
index = {(r["concurrency"], r["role"]): r for r in results}
labels = {"ttft_ms": "首正文 TTFT · ms", "native_ttft_ms": "AIPerf TTFT · ms", "delivery_tpot_ms": "客户端交付 TPOT · ms/token", "tpot_ms": "多片段交付 TPOT · ms/token", "itl_ms": "AIPerf ITL · ms", "e2e_ms": "端到端延迟 · ms", "decode_ms": "正文交付跨度 · ms", "inter_chunk_latency_ms": "相邻正文片段间隔 · ms", "input_tokens": "输入 token 数", "output_tokens": "输出 token 数", "input_chars": "输入字符数", "content_chunks": "正文片段数", "completion_rps_1s": "每秒成功完成 RPS · req/s", "completion_output_tokens_per_second_1s": "每秒已完成请求输出 token 数 · token/s"}
stats = ["n", "min", "mean", "stddev", "p1", "p5", "p10", "p25", "p50", "p75", "p90", "p95", "p99", "p99.9", "max"]
labels.update(aiperf_ttft_ms="AIPerf 原生 TTFT · ms", aiperf_tpot_ms="AIPerf 原生 TPOT / inter_token_latency · ms/token", aiperf_overall_rps="AIPerf 原生整体 RPS · req/s（不提供分位数）")
flat_rows = []


def value(v):
    if v is None:
        return "—"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        if not math.isfinite(v):
            return "—"
        return f"{v:,.4f}".rstrip("0").rstrip(".")
    return html.escape(str(v))


def percent(b, g, direction="lower"):
    if not isinstance(b, (int, float)) or not isinstance(g, (int, float)) or b == 0:
        return None
    return 100 * (1 - g / b) if direction == "lower" else 100 * (g / b - 1)


def pct(v):
    return "—" if v is None else f"{v:+.2f}%"


def numtree(obj, prefix=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from numtree(v, prefix + ("." if prefix else "") + str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from numtree(v, prefix + "[" + str(i) + "]")
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        yield prefix, obj


def row(level, metric, stat, b, g, direction="change", source="derived"):
    p = percent(b, g, "higher" if direction == "change" else direction)
    flat_rows.append({"concurrency": level, "source": source, "metric": metric, "statistic": stat, "baseline": b, "gateway": g, "percentage": p, "meaning": "relative change" if direction == "change" else "improvement"})
    css = "good" if p is not None and p > 0 and direction != "change" else "bad" if p is not None and p < 0 and direction != "change" else ""
    hint = "降低率" if direction == "lower" else "提升率" if direction == "higher" else "相对变化"
    return f'<tr data-level="{level}"><td>{level}</td><td>{html.escape(metric)}</td><td>{html.escape(str(stat))}</td><td>{value(b)}</td><td>{value(g)}</td><td class="{css}">{pct(p)}</td><td>{hint}</td></tr>'


def detail_table(rows):
    return '<div class="scroll"><table><thead><tr><th>并发</th><th>指标</th><th>统计位置</th><th>基线 D</th><th>网关全开 G</th><th>百分比</th><th>百分比口径</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>"


summary_rows = []
improvement_rows = []
details = []
resource_rows = []
native_rows = []
count_rows = []
for level in levels:
    if (level, "D") not in index or (level, "G") not in index:
        continue
    b, g = index[level, "D"], index[level, "G"]
    bt, gt = b["metrics"]["aiperf_ttft_ms"], g["metrics"]["aiperf_ttft_ms"]
    bp, gp = b["metrics"]["aiperf_tpot_ms"], g["metrics"]["aiperf_tpot_ms"]
    improvement_rows.append("<tr>" + f"<td>{level}</td>" + "".join(f"<td>{pct(v)}</td>" for v in [percent(bt.get("p50"), gt.get("p50")), percent(bt.get("p99"), gt.get("p99")), percent(bp.get("mean"), gp.get("mean")), percent(bp.get("p99"), gp.get("p99")), percent(b["native_request_rps"], g["native_request_rps"], "higher")]) + "</tr>")
    for r in [b, g]:
        c, m = r["counts"], r["metrics"]
        nt, np = m["aiperf_ttft_ms"], m["aiperf_tpot_ms"]
        values = [level, "基线 D" if r["role"] == "D" else "全开 G", c["requests"], c["successful"], c["failed"], r["oracle_accuracy_pct"], r["semantic_hit_pct"], nt.get("p50"), nt.get("p95"), nt.get("p99"), np.get("mean"), np.get("p50"), np.get("p99"), r["native_request_rps"], r["completion_rps_issue_window"], m["completion_rps_1s"].get("p50"), m["completion_rps_1s"].get("p99"), r["drain_seconds"]]
        summary_rows.append(f'<tr data-level="{level}">' + "".join("<td>" + value(v) + "</td>" for v in values) + "</tr>")
    for metric in sorted(b["metrics"].keys() | g["metrics"].keys()):
        direction = "higher" if "per_second" in metric or "rps" in metric else "lower" if metric.endswith("_ms") else "change"
        for stat in stats:
            bd, gd = b["metrics"].get(metric, {}), g["metrics"].get(metric, {})
            details.append(row(level, labels.get(metric, metric), stat, bd.get(stat), gd.get(stat), "change" if stat == "n" else direction))
    for group in sorted(b["groups"].keys() | g["groups"].keys()):
        bd, gd = b["groups"].get(group, {}), g["groups"].get(group, {})
        details.append(row(level, "分组 " + group + " / 请求数", "count", bd.get("requests"), gd.get("requests")))
        for metric in ["ttft_ms", "delivery_tpot_ms", "e2e_ms", "input_tokens", "output_tokens"]:
            for stat in stats:
                details.append(row(level, "分组 " + group + " / " + labels.get(metric, metric), stat, bd.get(metric, {}).get(stat), gd.get(metric, {}).get(stat), "lower" if metric.endswith("_ms") and stat != "n" else "change"))
    for metric in sorted(b["resources"].keys() | g["resources"].keys()):
        for stat in stats:
            resource_rows.append(row(level, metric, stat, b["resources"].get(metric, {}).get(stat), g["resources"].get(metric, {}).get(stat), source="resource telemetry"))
    bn, gn = dict(numtree(b["native_summary"])), dict(numtree(g["native_summary"]))
    for path in sorted(bn.keys() | gn.keys()):
        unit = (b["native_summary"].get(path.split(".")[0]) or {}).get("unit") if isinstance(b["native_summary"].get(path.split(".")[0]), dict) else None
        native_rows.append(row(level, path + (" · " + unit if unit else ""), "native", bn.get(path), gn.get(path), source="native AIPerf full export"))
    audit_skip = ["native_summary", "metrics", "groups", "resources", "prometheus", "gateway_observations", "completion_rps_by_second", "output_tokens_by_second"]
    ba = dict(numtree({k: v for k, v in b.items() if k not in audit_skip}))
    ga = dict(numtree({k: v for k, v in g.items() if k not in audit_skip}))
    for path in sorted(ba.keys() | ga.keys()):
        count_rows.append(row(level, path, "count/value", ba.get(path, 0 if path.startswith("counts.") else None), ga.get(path, 0 if path.startswith("counts.") else None), source="audit counters"))
    for metric in sorted(g.get("gateway_observations", {})):
        for stat in stats:
            details.append(row(level, "网关请求日志 / " + metric, stat, None, g["gateway_observations"][metric].get(stat), source="gateway request log joined by request_id"))
    for i, (br, gr) in enumerate(zip(b["completion_rps_by_second"], g["completion_rps_by_second"])):
        count_rows.append(row(level, "逐秒完成 RPS", "second " + str(i), br, gr, "higher", source="60 one-second completion buckets"))

with (ROOT / "all-metrics.csv").open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=["concurrency", "source", "metric", "statistic", "baseline", "gateway", "percentage", "meaning"])
    writer.writeheader()
    writer.writerows(flat_rows)

doc = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Qwen3.6-27B INT4 · RouteCache 真实 GPU 压测</title><style>
body{font-family:system-ui,"Microsoft YaHei",sans-serif;background:#f3f6fa;color:#17263c;margin:0}main{max-width:1500px;margin:auto;padding:32px}h1{font-size:28px;margin-bottom:8px}h2{font-size:21px;margin-top:32px}.lead{color:#536279;line-height:1.8}.card{background:white;border:1px solid #dce4ee;border-radius:12px;padding:20px;margin:20px 0}.scroll{overflow:auto;max-height:650px;border:1px solid #e2e8f0;border-radius:7px}table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:13px;font-variant-numeric:tabular-nums}th,td{padding:9px 12px;border-bottom:1px solid #e9eef4;text-align:right}th{background:#eaf0f7;position:sticky;top:0;color:#30435d;z-index:1}td:nth-child(2),th:nth-child(2){text-align:left}tr:hover{background:#f4f8ff}.good{color:#107d61;font-weight:600}.bad{color:#b63c43;font-weight:600}a{color:#2869ae}input,select{padding:10px;border:1px solid #c8d3e2;border-radius:6px}nav{position:sticky;top:0;background:#f3f6faf5;z-index:3;padding:12px 0;display:flex;gap:12px;flex-wrap:wrap}.note{font-size:13px;color:#607086;line-height:1.8}code{background:#edf2f7;padding:2px 5px;border-radius:3px}details{margin:12px 0}summary{cursor:pointer;font-weight:600}</style><main>
<h1>Qwen3.6-27B INT4 · RouteCache 真实 GPU 压测</h1>
<p class="lead">32 → 64 → 128 → 256 → 512 → 1024 并发，每档 D/G 各发压 60 秒。四个独立 vLLM 副本共享一张 RTX PRO 6000 Blackwell 96GB；D 为 AIPerf 原生直连轮询，G 为网关全开。完整结果保留错误、超时、正确率、缓存命中及排空时间。</p>
<nav><select id="level"><option value="">全部并发</option>''' + "".join(f'<option value="{n}">{n}</option>' for n in levels) + '''</select><input id="search" placeholder="搜索指标，如 TTFT、p99、gpu、throughput"><a href="all-metrics.csv">全部数值 CSV</a><a href="all-results.json">完整结果 JSON</a></nav>
<div class="card"><b>统计口径</b><p class="note">主测输入严格交替 50% 语义改写与 50% 从未出现的新事实，不包含原文重复；50% 是输入比例，实际缓存命中率按记录统计。每个 G 窗口先用真实模型生成 64 个种子答案，预热不计入主测；两组在发压前重置相同四副本的引擎前缀缓存。输出上限 128 token，temperature=0，关闭 thinking。</p>
<p class="note">首正文 TTFT 从请求发起计至第一段非空 content；客户端交付 TPOT=(最后正文时间−最早正文时间)/(服务端 completion_tokens−1)，缓存单片段交付可为 0，生成请求另行分组。它不等于缓存命中的 GPU 解码时间。AIPerf 原生 TTFT、ITL 及其全部数值字段在后表保留。派生分位数使用 nearest-rank；原生 AIPerf 统计原样保留。</p>
<p class="note">RPS 同时列出含排空整体吞吐、60 秒内实际完成吞吐，以及 60 个一秒完成桶的全部分位数；不把整体 RPS 伪装成逐请求分位数。在途请求允许最多 180 秒排空，超时和失败单列。延迟改善率=(D−G)/D；吞吐提升率=(G−D)/D；基线为 0 时百分比记为“—”。资源/数量只显示相对变化，不据此宣称性能提升。</p></div>
<h2>主要指标</h2><div class="scroll"><table><thead><tr>''' + "".join("<th>" + x + "</th>" for x in ["并发", "组别", "请求数", "成功", "失败", "答案正确率 %", "语义命中率 %", "TTFT P50 ms", "TTFT P95 ms", "TTFT P99 ms", "交付 TPOT均值 ms/token", "TPOT P50", "TPOT P99", "整体 RPS 含排空", "60秒内完成 RPS", "逐秒 RPS P50", "逐秒 RPS P99", "排空秒数"]) + "</tr></thead><tbody>" + "".join(summary_rows) + "</tbody></table></div>" + '<h2>相对基线改善</h2><div class="scroll"><table><thead><tr><th>并发</th><th>TTFT P50降低</th><th>TTFT P99降低</th><th>交付 TPOT均值降低</th><th>TPOT P99降低</th><th>整体 RPS提升</th></tr></thead><tbody>' + "".join(improvement_rows) + "</tbody></table></div>" + '<h2>全部派生指标与分组分位数</h2>' + detail_table(details) + '<h2>GPU、显存、CPU、内存全部统计</h2><p class="note">资源按一秒采样并对齐实际发压窗口；CPU 使用量单位为占用核数，容器配额 22 核；memory_bytes 为容器内存占用，配额 110 GiB。GPU显存单位 MiB、功耗 W、温度 °C、频率 MHz，利用率为 %。</p>' + detail_table(resource_rows) + '<h2>请求、错误、正确性、缓存和逐秒吞吐明细</h2>' + detail_table(count_rows) + '<h2>AIPerf 原生导出全部数值字段</h2><p class="note">以下保留原生 JSON 的完整数值字段路径，包括所有原生分位数、汇总、配置与计数。此表百分比为数值相对变化；是否代表收益请结合字段含义。原生等值配置字段显示 0%。</p>' + detail_table(native_rows) + '''<div class="card note">每档为单次 60 秒窗口，不能据此推导长期稳定性或置信区间。负提升、错误和正确率下降均保留；完整原始证据与配置哈希见随附 JSON、原生导出和证据压缩包。</div>
<script>const level=document.querySelector('#level'),search=document.querySelector('#search');function filter(){let l=level.value,q=search.value.toLowerCase();document.querySelectorAll('tbody tr').forEach(r=>{r.hidden=!!(l&&r.dataset.level&&r.dataset.level!==l)||!!(q&&!r.textContent.toLowerCase().includes(q))})}level.onchange=filter;search.oninput=filter;</script></main></html>'''
doc = doc.replace('派生分位数使用 nearest-rank；原生 AIPerf 统计原样保留。', '主表采用 AIPerf 原生 TTFT、inter_token_latency（按输出 token 计的 TPOT）和整体 RPS；派生分位数使用与 AIPerf 一致的线性插值，并补算 P99.9。原生统计原样保留。')
doc = doc.replace('整体 RPS 含排空', 'AIPerf 原生 RPS')
total_requests = sum(r["counts"]["requests"] for r in results)
total_failed = sum(r["counts"]["failed"] for r in results)
wrong_integer = sum(r["counts"]["oracle_error_types"].get("wrong_integer_result", 0) for r in results)
truncated = sum(r["counts"]["truncated"] for r in results)
quality_note = f'<div class="card"><b>本次校验结果</b><p class="note">主测共 {total_requests:,} 次请求，HTTP/SSE 失败 {total_failed} 次；独立整数答案不符 {wrong_integer:,} 次，输出上限导致的截断 {truncated} 次，严格 JSON 算术正确率 {min(r["oracle_accuracy_pct"] for r in results):.2f}%–{max(r["oracle_accuracy_pct"] for r in results):.2f}%。截断输出同时被计入 JSON 校验错误。新事实缓存复用为 0；每条记录均有服务端 token usage，原生 token 数与 usage 的不符计数为 0。HTTP 成功不代表答案正确。</p><p class="note">1024 并发全开组语义命中率为 43.63%；门控拒绝及所有决策原因计数在下表保留。低并发和 512 并发存在 TTFT P99 退化，负百分比按实测保留。单轮闭环运行中两组完成数量不同，按相同冻结输入顺序发压，未声称完成了完全相同的请求集合。</p></div>'
env_text = json.dumps({"GPU": runtime["gpu"], "CPU": runtime["cpu"], "container_limits": runtime["container_limits"], "packages": runtime["packages"], "torch_build": runtime["torch_build"], "disk": runtime["disk"]}, ensure_ascii=False, indent=2)
environment = '<div class="card"><b>运行环境与交付状态</b><p class="note">模型 <a href="https://huggingface.co/GotoAI-Inc/Qwen3.6-27B-W4A16">GotoAI-Inc/Qwen3.6-27B-W4A16</a>，revision <code>60e136a88dd52cb1a47958d91e5f4ae3624def24</code>，INT4 权重、BF16 激活；28 个模型文件均通过发布者哈希核验。四副本每个 max-num-seqs=16，max-model-len=4096，GPU memory fraction=0.235；高并发包含后端排队。</p><p class="note">全程固定网关二进制 SHA256 <code>' + html.escape(live["gateway_binary_sha256"]) + '</code>；本报告以此哈希绑定实测版本。网关已留在服务器 <code>' + html.escape(live["gateway_url"]) + '</code>，model=<code>qwen3.6-27b-int4</code>，原鉴权保留。该地址是服务器本机地址，可通过 SSH 隧道访问。</p><details><summary>查看环境全部已采集数值与版本</summary><pre>' + html.escape(env_text) + '</pre></details><p class="note"><a href="runtime-spec.json">环境与完整启动参数 JSON</a> · <a href="live-service-receipt.json">服务交付校验</a> · <a href="final-validation.json">12窗口数据核对</a> · <a href="inputs/manifest.json">输入分布与哈希</a> · <a href="evidence.zip">完整原始证据 ZIP</a></p></div>'
doc = doc.replace('<h2>主要指标</h2>', quality_note + environment + '<h2>主要指标</h2>')
doc = doc.replace('<a href="all-results.json">完整结果 JSON</a>', '<a href="all-results.json">完整结果 JSON</a><a href="server-metrics.html">四副本与网关全部 Prometheus 指标</a>')
(ROOT / "report.html").write_text(doc, encoding="utf-8")
print(json.dumps({"windows": len(results), "numeric_comparisons": len(flat_rows), "html_bytes": len(doc.encode()), "report": str(ROOT / "report.html")}, ensure_ascii=False))
