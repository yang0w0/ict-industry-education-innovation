"""Render the finalized or partial local evidence; no network or service calls."""
import csv, html, json, time
from pathlib import Path
from prepare import R, save

def esc(value):
    return html.escape(str(value))

def fmt(value):
    if value is None:
        return 'UNKNOWN'
    return f'{value:.3f}' if isinstance(value, float) else str(value)

def table(headers, rows):
    return '<table><thead><tr>' + ''.join('<th>' + esc(x) + '</th>' for x in headers) + '</tr></thead><tbody>' + ''.join(
        '<tr>' + ''.join('<td>' + esc(fmt(x)) + '</td>' for x in row) + '</tr>' for row in rows) + '</tbody></table>'

def main():
    begin = time.perf_counter()
    summary = json.loads((R / 'summary.json').read_text('utf-8-sig'))
    arms = summary['arms']
    parts = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>L3 延迟修复对照</title>',
             '<style>body{font:15px system-ui,sans-serif;margin:28px;color:#17212b}table{border-collapse:collapse;margin:15px 0;font-variant-numeric:tabular-nums}th,td{border:1px solid #c9d2dc;padding:7px;text-align:right}th:first-child,td:first-child{text-align:left}th{background:#eaf0f6}h1,h2{margin-top:26px}code{overflow-wrap:anywhere}p{max-width:1150px;line-height:1.6}</style>',
             '<h1>L3 延迟修复：隔离模块与全开场景对照</h1>',
             '<p>已完成 ' + esc(summary['completed']) + '/' + esc(summary['planned']) + ' 组。每组 AIPerf 发压窗口 60 秒、宽限 120 秒，固定 32/128 并发；两快两慢 Mock、冻结输入按序消费，语义重复与 NEW 交替。原版与候选以 manifest 中二进制 SHA256、配置及源码快照绑定。</p>',
             '<p>阶段 A 的基线是可选模块全关、轮询；阶段 B 的条件控制是其他主模块全开、仅关闭 L3。二者不可混称同一基线。候选源码的改动以 source_snapshot 为准，不把整个新旧 binary 的差异归为单一代码修复。100ms 是预定实验预算，不是已知最优值。</p>',
             '<p>TTFT 为原生 AIPerf 首个非空正文；分位数使用 nearest-rank。TPOT 为 ms/Mock 工作单位；全请求均值包含缓存回放，另列实际回源请求均值。不同阶段统计分母可能不同，平均值和分位数不能相加或相减来证明阶段因果。</p>']
    for concurrency in [32, 128]:
        for phase in ['A-isolated', 'B-full']:
            selected = [a for a in arms if a['concurrency'] == concurrency and a['phase'] == phase]
            if not selected:
                continue
            parts.append(f'<h2>C{concurrency} · {esc(phase)}</h2>')
            parts.append(table(['组', 'N', '错误', 'TTFT P99 ms', 'P95 ms', 'P55 ms', 'TPOT均值', '回源TPOT均值', 'RPS', 'HIT N', 'NEW复用', '实测峰并发'], [
                [a['name'], a['requests'], a['errors'], a['all']['ttft_ms']['p99'], a['all']['ttft_ms']['p95'],
                 a['all']['ttft_ms']['p55'], a['all']['tpot_ms']['mean'], a['origin']['tpot_ms']['mean'], a['success_rps'],
                 sum(n for path, n in a['cache_paths'].items() if path.startswith(('HIT/', 'MERGED/'))),
                 a['audit'].get('new_reused', 0), a['audit']['peak_client_inflight']] for a in selected]))
            for relation, label in [('improvements', '相对本阶段控制'), ('vs_change_reference', '相对改动前组'), ('vs_ending_l3_off', '相对结束L3关闭控制')]:
                rows = []
                for a in selected:
                    change = a.get(relation)
                    if not change:
                        continue
                    rows.append([a['name'], a.get('change_reference') if relation == 'vs_change_reference' else
                                 (f'C{concurrency}_FULL_NO_L3_END' if relation == 'vs_ending_l3_off' else a['reference'])] +
                                [change[k]['percent'] for k in ['ttft_p99_ms', 'ttft_p95_ms', 'ttft_p55_ms', 'tpot_mean_ms', 'origin_tpot_mean_ms', 'success_rps']])
                if rows:
                    parts.append('<p>' + label + '：正值代表改善；负值代表退化，单位 %。</p>')
                    parts.append(table(['组', '对照组', 'P99', 'P95', 'P55', 'TPOT均值', '回源TPOT均值', 'RPS'], rows))
    parts.append('<h2>NEW/REPEAT 与回源路径</h2>')
    parts.append(table(['组', '分组', 'N', 'TTFT P99 ms', 'P95 ms', 'P55 ms', 'TPOT均值'], [
        [a['name'], name, g['n'], g['ttft_ms']['p99'], g['ttft_ms']['p95'], g['ttft_ms']['p55'], g['tpot_ms']['mean']]
        for a in arms for name, g in list(a['cohorts'].items()) + [('ORIGIN', a['origin'])]]))
    parts.append('<h2>重叠回源成本与终止边界</h2>')
    parts.append('<p>下列数字来自能按请求 ID 关联的 Mock 终端记录；缺记录不代表未调用适配器。被取消工作缺失的耗时保留 UNKNOWN，本地取消也不证明远端算力已释放。各节点前后计数原值、差值与最后在途量均保存在 summary.json。</p>')
    parts.append(table(['组', '缓存命中但有Mock终端记录', '终端状态', '这些记录decode平均ms', '客户端结束后在途'], [
        [a['name'], a['origin_cost_accounting']['observed_cache_origin_terminal_records'],
         json.dumps(a['origin_cost_accounting']['cache_origin_terminal_statuses'], ensure_ascii=False),
         a['origin_cost_accounting']['observed_cache_origin_decode_ms']['mean'],
         json.dumps(a['origin_cost_accounting']['post_client_inflight'])] for a in arms]))
    parts.append('<h2>每组各部分实际耗时</h2>')
    keys = ['semantic_dependency_start_seconds', 'mock_start_seconds', 'proxy_start_seconds', 'warmup_seconds', 'settle_seconds',
            'client_start_to_first_request_seconds', 'request_dispatch_span_seconds', 'drain_after_configured_window_seconds',
            'last_response_to_client_exit_seconds', 'post_client_origin_drain_seconds', 'final_snapshots_seconds', 'teardown_seconds', 'total_seconds']
    parts.append(table(['组'] + keys, [[a['name']] + [a['timings'].get(k) for k in keys] for a in arms]))
    parts.append('<p>client进程总耗时另见 phase-times.csv；表中原生请求时间与进程阶段存在包含关系，不能把全部列相加。整合准备、构建与测试耗时由集成回执记录。</p>')
    parts.append('<h2>原始证据与限制</h2><p><a href="manifest.json">manifest</a> · <a href="summary.json">summary</a> · <a href="metrics.csv">metrics.csv</a> · <a href="phase-times.csv">耗时CSV</a> · <a href="comparisons.csv">全部对照改善CSV</a> · <a href="requests.csv">逐请求CSV</a> · <a href="verification.json">完整性验证</a></p>')
    parts.append('<p>' + '<br>'.join(esc(x) for x in summary['manifest']['limitations']) + '</p></html>')
    (R / 'report.html').write_text('\n'.join(parts), encoding='utf-8')
    with (R / 'comparisons.csv').open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, ['arm', 'relation', 'reference', 'metric', 'absolute_improvement', 'improvement_percent'])
        writer.writeheader()
        for a in arms:
            for relation in ['improvements', 'vs_change_reference', 'vs_ending_l3_off']:
                reference = a.get('change_reference') if relation == 'vs_change_reference' else (f"C{a['concurrency']}_FULL_NO_L3_END" if relation == 'vs_ending_l3_off' else a['reference'])
                for metric, values in a.get(relation, {}).items():
                    writer.writerow(dict(arm=a['name'], relation=relation, reference=reference, metric=metric,
                                         absolute_improvement=values['absolute'], improvement_percent=values['percent']))
    save('report-generation.json', dict(seconds=time.perf_counter() - begin))
    print('REPORT', R / 'report.html')

if __name__ == '__main__':
    main()
