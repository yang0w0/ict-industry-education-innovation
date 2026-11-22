"""Create reviewable Markdown and standalone HTML without changing evidence."""
import html,json,re
from pathlib import Path
from prepare import R,read

def f(x):return '未测' if x is None else f'{x:.3f}'
def main():
    s=read(R/'summary.json');p=read(R/'paired-analysis.json');v=read(R/'verification.json') if (R/'verification.json').exists() else {}
    lines=['# 16 并发 / 16 线程严格分块与整体压测','',f'完成 {s["completed"]}/{s["planned"]} 个窗口；证据校验 {v.get("status","未完成")}。',
        '', '生成后端固定 Mock（两快两慢）；L3 使用真实本机 Qdrant 与 CPU embedding/reranker。AIPerf：32/128 并发，每窗口发压 60 秒、排空宽限 120 秒，4 次预热排除。冻结输入为 50% NEW / 50% 语义 REPEAT，完成分母随窗口变化。',
        '', '本轮向量检索池、L3 模型准入、重排槽位、CPU/批处理线程均为 16。总同步预算 100ms，重排候选 2，安全门槛 0.92/0.08，均未放宽。',
        '', '主成绩为原始客户端线缆 TTFT 的精确有理数 nearest-rank P99/P95/P55；原生 AIPerf 分位数另存。TPOT 单位为 ms/Mock 输出工作单元，全请求均值包含单帧缓存零值；回源均值另列。',
        '', '## 模块隔离筛查（单窗口，只作描述）','', '| 并发 / 模块 | N | P99 ms | P95 ms | P55 ms | TPOT 均值 | 回源 TPOT | RPS | 错误 |','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for a in s['arms']:
        if a['phase']!='module-screen':continue
        q=a['raw_wire_ttft_ms'];lines.append(f'| {a["name"]} | {a["requests"]} | {f(q["p99"])} | {f(q["p95"])} | {f(q["p55"])} | {f(a["all"]["tpot_ms"]["mean"])} | {f(a["origin"]["tpot_ms"]["mean"])} | {f(a["native_request_rps"])} | {a["errors"]} |')
    lines+=['','必需 API/适配器/注册/采集仍保留。M9 依赖 M7，以 M7 为对照；该工作负载没有适用共享前缀。精确缓存无精确重复、限流不触发拒绝、重试无后端故障，不能把这些负对照当作命中/恢复能力验收。',
        '', '## 重复对照：ABBA + BAAB','', '每个并发/场景，A/B 各 4 个窗口、4 个相邻配对。ISO_CACHE：其他可选模块关闭、RR，整个缓存关/开；FULL_CACHE：其他模块固定开启、weighted_cost，整个缓存关/开；OVERALL：直连轮询基线 / 网关主模块全开。三类对照不混作同一种收益。',
        '', '| 并发 / 对照 | 条件 | N | P99 | P95 | P55 | 平均 TPOT | 回源 TPOT | RPS | HIT / REPEAT | NEW HIT |','|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for c in p['cells']:
        for letter,a in c['pooled'].items():
            q=a['ttft_ms'];lines.append(f'| {c["concurrency"]} / {c["scenario"]} | {letter} | {a["requests"]} | {f(q["p99"])} | {f(q["p95"])} | {f(q["p55"])} | {f(a["tpot_all"])} | {f(a["tpot_origin"])} | {f(a["rps"])} | {a["repeat_hits"]}/{a["repeat"]} | {a["new_hits"]} |')
    lines+=['','以上合并分位数从全部请求重新计算，未平均窗口 P99。','', '| 并发 / 对照 | 指标 | 四对提升率均值 | 95% 区间 | 判定 |','|---|---|---:|---:|---|']
    for c in p['cells']:
        for key,m in c['metrics'].items():
            lines.append(f'| {c["concurrency"]} / {c["scenario"]} | {key} | {m["mean_gain_percent"]:+.3f}% | [{m["ci95_percent"][0]:+.3f}, {m["ci95_percent"][1]:+.3f}] | {m["status"]} |')
    lines+=['','正值表示改善；t 区间仅 4 对窗口、df=3，依赖近似独立正态假设，样本小。六场景区间为未作多重比较校正的探索性结果，不是正式性能资格。核心 P99/TPOT/RPS 均支持且 P95/回源 TPOT 无确定退化，才标记该场景稳定收益。',
        '', '## 每组运行和每个请求阶段的耗时','', '[完整每组成绩](metrics-primary.csv) · [每组启动/预热/发压/排空/清理秒数](phase-times.csv) · [逐组全部原始证据](runs) · [L3 命中与分段诊断](l3-diagnostics.csv) · [配对提升率](paired-metrics.csv)',
        '', '60 秒是发压窗口，不是进程总耗时。进程注册/启动、预热、结束排空和清理均单列。L3 服务分段计数含 4 次预热且重排时延受 100ms 截止时间截断，不能当成未经截断的模型推理时延。业务请求的命中/超时另按请求记录统计。',
        '', '| 窗口 | 后端排队均值 ms | Prefill 均值 ms | 首块输出等待均值 ms | 完整解码均值 ms |','|---|---:|---:|---:|---:|']
    for a in s['arms']:
        t=a['stage_times'];lines.append('| '+a['name']+' | '+' | '.join(f(t.get(k,{}).get('mean')) for k in ['queue_wall_ms','prefill_wall_ms','first_content_decode_wait_ms','decode_wall_ms'])+' |')
    lines+=['','分段均值的样本按各阶段可观测回源记录计数；不能将各阶段 P99 相加成客户端 P99。缓存 HIT 发起过回源的工作计入原始请求记录，取消数不等于节省算力。',
        '', '## 结论与边界','', f'六个配对场景是否全部支持稳定收益：**{p["all_cells_stable"]}**。',
        '', 'HTTP/SSE、输出工作单元、来源记账与 NEW 复用检查不替代业务语义正确性真值。REPEAT 业务答案正确性 UNKNOWN；真实生成模型/GPU 性能 NOT_RUN。证据校验 PASS 也不等于性能提升 PASS。',
        '', '[冻结协议](protocol.json) · [源码/二进制/输入/配置哈希清单](manifest.json) · [独立校验](verification.json) · [窗口级配对与合并数据](paired-analysis.json)']
    text='\n'.join(lines)+'\n';(R/'report.md').write_text(text,encoding='utf-8')
    def inline(t):
        t=html.escape(t)
        t=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'<a href="\2">\1</a>',t)
        return re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',t)
    pieces=[];in_table=False;table_row=0
    for line in lines:
        if line.startswith('|'):
            if re.fullmatch(r'[| :\-]+',line):continue
            if not in_table:pieces.append('<table>');in_table=True;table_row=0
            tag='th' if table_row==0 else 'td'
            pieces.append('<tr>'+''.join(f'<{tag}>{inline(cell.strip())}</{tag}>' for cell in line.strip('|').split('|'))+'</tr>');table_row+=1
        else:
            if in_table:pieces.append('</table>');in_table=False
            if line.startswith('#'):
                level=len(line)-len(line.lstrip('#'));pieces.append(f'<h{level}>{inline(line[level:].strip())}</h{level}>')
            elif line:pieces.append('<p>'+inline(line)+'</p>')
    if in_table:pieces.append('</table>')
    body='\n'.join(pieces)
    page='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>L3 16 严格压测</title><style>body{font:16px system-ui;max-width:1500px;margin:2em auto;padding:0 1em;color:#17212b;background:#fff}table{border-collapse:collapse;display:block;overflow:auto;margin:1em 0}th,td{padding:.5em .7em;border-bottom:1px solid #ccd4dc;text-align:right}th:first-child,td:first-child{text-align:left}a{color:#005ea8}p{line-height:1.65}</style>'+body+'</html>'
    (R/'report.html').write_text(page,encoding='utf-8')
    print(json.dumps(dict(status='REPORT_WRITTEN',completed=s['completed'],planned=s['planned'],evidence=v.get('status'),all_cells_stable=p['all_cells_stable'])))

if __name__=='__main__':main()
