"""Render completed cache-stability metadata only; no analysis or service calls.

The pure renderer has a synthetic-schema test. Actual rendering requires both
the runner's final receipt and the independent statistics completion marker.
"""
import argparse
import hashlib
import html
import json
import math
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
METRICS = {'ttft_p99': 'TTFT P99', 'ttft_p95': 'TTFT P95', 'ttft_p55': 'TTFT P55',
           'tpot_all': 'TPOT 全量均值', 'tpot_origin': 'TPOT 回源均值', 'rps': 'RPS'}
NATIVE = {'native_ttft_p99': 'native TTFT P99', 'native_ttft_p95': 'native TTFT P95', 'native_ttft_p55': 'native TTFT P55'}
STATES = {'PASS_MOCK_PERFORMANCE_STABILITY': '固定 Mock 性能重复验证通过', 'REGRESSION': '观察到显著退化',
          'TRADEOFF_NOT_OVERALL_STABLE': '护栏退化，整体稳定收益未通过', 'P99_ONLY_SUPPORTED': '仅支持 P99 改善',
          'NOT_DEMONSTRATED': '尚未证实缓存客户端性能稳定改善', 'NO_REUSE_EVIDENCE': '没有缓存复用证据',
          'REUSE_OBSERVED_UPSTREAM_AVOIDANCE_UNKNOWN': '已有复用，回源避免证据不足',
          'STABLE_GAIN': '四对同向且区间下界大于 0', 'NOT_AVAILABLE': '未导出',
          'BASIS_SENSITIVE_NOT_DEMONSTRATED': '受统计口径影响，未证实', 'CONCORDANT': '口径方向一致',
          'OBSERVED_UNDISPATCHED_CACHE_HITS': '观察到 HIT 未派发上游',
          'OBSERVED_PARTIAL_MOCK_OUTPUT_WITH_CANCEL_EVIDENCE': '观察到取消相关的不完整 Mock 输出',
          'OBSERVED_INCOMPLETE_MOCK_OUTPUT_CAUSE_UNKNOWN': '已见不完整输出，原因 UNKNOWN', 'NO_CACHE_HITS': '没有缓存命中'}

def load(path):
    return json.loads(Path(path).read_text('utf-8-sig'))

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def fmt(value):
    if value is None or isinstance(value, float) and not math.isfinite(value):
        return 'UNKNOWN'
    if isinstance(value, bool):
        return '是' if value else '否'
    if isinstance(value, float):
        return f'{value:.3f}'
    return str(value)

def pct(value):
    return 'UNKNOWN' if value is None else fmt(value) + '%'

def state(value):
    return STATES.get(value, value or 'UNKNOWN')

def gain(value):
    return 'UNKNOWN' if value is None else ('改善 ' if value > 0 else '退化 ' if value < 0 else '持平 ') + pct(value)

def ratio(n, denominator):
    return f'{n}/{denominator} (' + (pct(100 * n / denominator) if denominator else 'UNKNOWN') + ')'

def observed_cost(facts):
    n = facts.get('observed_requests', 0)
    return 'UNKNOWN（0 个可观测）' if not n else f"{fmt(facts.get('sum'))}；可观测 N={n}"

def sections(analysis, summary, manifest, ready, protocol, marker, attempts):
    nodes = []
    def heading(text, level=2): nodes.append(('h', level, text))
    def paragraph(text): nodes.append(('p', text))
    def table(headers, rows): nodes.append(('table', headers, rows))
    heading('固定 Mock 缓存客户端性能稳定性报告', 1)
    status = analysis['performance_stability_status']
    paragraph('结论：' + state(status) + '（' + status + '）。结论采用全部四个 cell 的预注册多指标规则；池化描述值或某一个有利指标不替代四对窗口的不确定性。')
    paragraph('本轮比较同一候选二进制的缓存开/关客户端响应与吞吐变化；净资源收益保持 UNKNOWN，工作证据另列。prefill 与路由优化均未启动。语义答案正确性和 wrong_reuse 保持 UNKNOWN，真实模型/GPU 性能未验证。')
    paragraph('ISO：轮询 RR，缓存以外的 optional 模块关闭。FULL：其他主模块固定全开，weighted_cost 固定。两场景的完整 cache 子树相同；A 只将 cache.enabled/l3.enabled 置 false，B 将两者置 true。')
    paragraph('每个并发×场景包含 ABBA、BAAB 两块，块内 W1/W2、W3/W4 邻近配对，共 4 对、A/B 各 4 个独立 60 秒窗口；先完成全部 C32，再运行 C128。两快两慢 Mock、输入、4 primes、种子、worker=4、processor=2 固定，所有组注册门禁统一 120 秒。')
    paragraph('冻结输入按 50% 语义重复 REPEAT、50% NEW 交替；闭环窗口停止时两类计数可相差一条，各层命中率均保留实际分母。')
    table(['Mock 固定参数', '值'], [[key, json.dumps(value, ensure_ascii=False)] for key, value in manifest.get('mock', {}).items()])
    paragraph('主 TTFT 来自 raw wire 的 nearest-rank（NR），不是平均窗口 P99；TPOT 单位为 ms/Mock 工作单位，全量包含缓存回放，回源均值另列。改善百分比统一正值为改善；四对均值的 t95 区间使用 df=3，n=4 很小且正态/独立假设尚不能建立。')
    table(['并发', '场景', '客户端性能结论', 'P99', 'TPOT 全量', 'RPS', '工作避免证据', '净资源收益'], [[c['concurrency'], c['scenario'], state(c['performance_stability_status'])] +
          [state(c['paired_nr_metrics'][k]['status']) for k in ['ttft_p99', 'tpot_all', 'rps']] +
          [state(c.get('work_avoidance_evidence_status')), c.get('net_resource_gain_status', 'UNKNOWN')] for c in analysis['cells']])
    for cell in analysis['cells']:
        heading(f"C{cell['concurrency']} · {cell['scenario']}：{state(cell['performance_stability_status'])}")
        paragraph('四对顺序：' + '、'.join(cell['pair_ids']) + '。逐对列展示方向，区间列展示窗口级不确定性。')
        table(['主口径指标', *cell['pair_ids'], '平均改善', '配对 95% 区间', '改善/持平/退化对数', '判定'], [
            [label, *[gain(x) for x in facts['paired_gain_percent']], pct(facts['mean_paired_gain_percent']),
             '[' + ', '.join(pct(x) for x in facts['ci95_percent']) + ']',
             '/'.join(str(facts['direction_counts'][k]) for k in ['gain', 'tie', 'regression']), state(facts['status'])]
            for metric, label in METRICS.items() for facts in [cell['paired_nr_metrics'][metric]]])
        paragraph('以下是跨请求池化的描述值；不替代上面的四对统计。池化 RPS = ΣnativeN / Σ(nativeN/nativeRPS)，不能平均窗口 RPS。TTFT/TPOT 为 ms（TPOT 按 Mock 单位）。')
        table(['池化臂', '请求 N', 'TTFT P99', 'P95', 'P55', 'TPOT 全量', 'TPOT 回源', 'RPS', 'native 时长合计 s'], [
            [arm, pool['requests'], *[pool[k] for k in METRICS], pool['native_elapsed_seconds_sum']]
            for arm, pool in cell['pooled_from_raw_requests'].items()])
        table(['池化描述改善（%）', *METRICS.values()], [['B 相对 A', *[pct(cell['pooled_descriptive_gain_percent'][k]) for k in METRICS]]])
        paragraph('native 导出分位数作为独立敏感性口径列于下表；不拿 NR 数值填缺失 native P55，不混用两种增幅。')
        table(['native 指标', '四对改善（%）', '平均改善', '配对 95% 区间', '状态'], [
            [label, ' / '.join(pct(x) for x in facts.get('paired_gain_percent', [])) or 'UNKNOWN', pct(facts.get('mean_paired_gain_percent')),
             '[' + ', '.join(pct(x) for x in facts['ci95_percent']) + ']' if 'ci95_percent' in facts else 'UNKNOWN', state(facts.get('status'))]
            for key, label in NATIVE.items() for facts in [cell['paired_native_metrics_separate'][key]]])
        table(['NR/native 敏感性', '状态', 'NR 平均改善', 'native 平均改善'], [[k, state(v.get('status')), pct(v.get('nr_mean_gain_percent')), pct(v.get('native_mean_gain_percent'))] for k, v in cell['nr_native_sensitivity'].items()])
        table(['A 基线漂移指标', 'BAAB 块均值相对 ABBA 变化（%）'], [[label, pct(cell['baseline_A_block2_vs_block1_change_percent'][key])] for key, label in METRICS.items()])
        paragraph('基线漂移按块内窗口指标均值计算；其中“窗口分位数的均值”不是池化分位数，不把块间漂移归因为缓存收益。')
        heading('分层命中、分母与实际回源成本', 3)
        layer_rows, layer_cost_rows, dispatch_rows, work_rows, cost_rows = [], [], [], [], []
        for arm, pool in cell['pooled_from_raw_requests'].items():
            facts = pool['reuse_and_cost']
            for layer in ['L1', 'L2', 'L3', 'UNKNOWN']:
                lf = facts['layers'][layer]
                layer_rows.append([arm, layer, ratio(lf.get('hits', 0), facts['success']), ratio(lf.get('repeat_hits', 0), facts['repeat']),
                                   ratio(lf.get('new_hits', 0), facts['new']), lf.get('do0', 0), lf.get('partial_mock_output_avoidance', 0)])
                layer_cost_rows.append([arm, layer, *[observed_cost(dict(observed_requests=lf.get(key + '_observed_requests', 0), sum=lf.get(key + '_observed_sum')))
                                                     for key in ['mock_queue_ms', 'mock_prefill_ms', 'mock_decode_ms', 'mock_output_work_units']]])
            dispatch_rows.append([arm, facts['hits'], ratio(facts['do_observed_requests'], facts['success']), facts['observed_do_calls'], facts['do_calls_per_1000_completed'],
                                  facts['observed_mock_terminal_count'], facts['hit_do0'], facts['hit_partial_mock_output_avoidance'], facts['hit_dispatch_unknown'], facts['avoided_mock_output_units']])
            work_rows.append([arm, facts.get('hit_explicit_cancel_partial_output'), facts.get('hit_local_cancel_requested_matched_incomplete_output'),
                              facts.get('hit_observed_incomplete_output'), facts.get('observed_unemitted_mock_output_units'),
                              facts.get('remote_cancel_causality', 'UNKNOWN'), facts.get('remote_physical_stop_ack', 'UNKNOWN')])
            for key, value in facts['cost_observations'].items():
                cost_rows.append([arm, key, observed_cost(value), value.get('observed_sum_per_1000_completed_partial_if_incomplete') if value.get('observed_requests') else None])
        table(['臂', '层', 'HIT/all', 'REPEAT HIT/REPEAT', 'NEW HIT/NEW', 'HIT Do=0 可证', 'HIT 未完整输出联合证据'], layer_rows)
        table(['臂', '层', 'HIT queue ms 合计/N', 'HIT prefill ms 合计/N', 'HIT decode ms 合计/N', 'HIT 输出单位合计/N'], layer_cost_rows)
        table(['臂', 'HIT N', 'Do 可观测覆盖', '已观测 Do 次数', 'Do/千完成请求（全覆盖才给）', 'Mock 终端数', 'HIT Do=0', 'HIT 输出避免联合证据', 'HIT 派发未知', '少于完整输出的 Mock 单位'], dispatch_rows)
        table(['臂', '明确取消终态且输出不足', 'cache胜出+本地取消请求+混合终态输出不足', '观测到不足完整输出（不归因取消）', '未输出的 Mock 单位（不归因取消）', '远端取消因果', '远端物理停止确认'], work_rows)
        table(['臂', '成本字段', '已观测合计/覆盖 N', '每千完成请求观测合计（覆盖不全为部分值）'], cost_rows)
        paragraph('零生成工作单位不等于零 prefill/排队成本。缺少日志或终态时不补 0；取消且没有首正文的 mock_decode_ms 为 UNKNOWN，原 decode_wall 字段可能混入前置时间。Do=1 不自动等于零收益，也不代表零后台成本；本地 Close 不证明远端/GPU/FLOPs 或费用节省。')
        paragraph('cancelled_or_incomplete 是混合终态，不能单凭它宣称远端实际取消。明确取消证据、cache 胜出与本地取消请求的联合证据、仅观察到输出不足分别列出，远端物理停止仍 UNKNOWN。')
        paragraph('工作证据类可能重叠，不能相加作为独立请求总数；客户端性能判定与资源/工作避免证据分开。')
        paragraph('本 cell B 的 NEW 误复用观测数为 ' + fmt(cell['pooled_from_raw_requests']['B']['reuse_and_cost']['new_reuse']) + '；真实语义 wrong_reuse 与答案正确性仍为 UNKNOWN。零 HIT 的 cell 即使指标正向，也没有缓存复用证据。')
    heading('全部 32 个窗口的原值与 native 敏感性')
    table(['窗口', 'pair', '臂', 'N', 'NR P99', 'NR P95', 'NR P55', 'TPOT 全量', 'TPOT 回源', 'native RPS', 'native P99', 'native P95', 'native P55'], [
        [w['id'], w['pair_id'], w['arm'], w['native_request_count'], *[w[k] for k in METRICS], *[w.get(k) for k in NATIVE]] for w in analysis['windows']])
    heading('每组启动、预热、发压、排空与关闭耗时')
    time_keys = [('semantic_dependency_start_seconds', '语义依赖启动'), ('mock_start_seconds', 'Mock 启动'), ('proxy_start_seconds', '网关启动'),
                 ('warmup_seconds', '4 primes'), ('settle_seconds', '稳定等待'), ('client_start_to_first_request_seconds', '客户端准备'),
                 ('request_dispatch_span_seconds', '实际发压跨度'), ('drain_after_configured_window_seconds', '60s 后排空'),
                 ('last_response_to_client_exit_seconds', '客户端收尾'), ('post_client_origin_drain_seconds', '回源归零等待'),
                 ('final_snapshots_seconds', '最终快照'), ('teardown_seconds', '关停'), ('total_seconds', '组总时长')]
    table(['窗口', *[label + ' s' for _, label in time_keys]], [[a['name'], *[a['timings'].get(key) for key, _ in time_keys]] for a in summary['arms']])
    paragraph('每组配置发压窗口为 60 秒、宽限为 120 秒；实际发压跨度与收尾时间分别保留。以上部分列有包含关系，不把全部列相加作为总时长。')
    paragraph('未开启逐阶段观察时，embedding/向量检索/rerank 的独立耗时保持 UNKNOWN，不从总 lookup 或总体分位数中拆估。')
    heading('身份、完整性与失败 attempt')
    identity = [('候选 binary SHA256', manifest['candidate_binary_sha256']), ('source snapshot SHA256', manifest['source_snapshot_sha256']),
                ('inputs SHA256', manifest['inputs_sha256']), ('labels SHA256', manifest['labels_sha256']), ('4 primes SHA256', manifest['prime_sha256']),
                ('manifest SHA256', ready['manifest_sha256']), ('windows SHA256', ready['windows_sha256']), ('summary SHA256', ready['summary_sha256']),
                ('statistics protocol SHA256', marker['protocol_sha256']), ('statistics analysis SHA256', marker['analysis_sha256']),
                ('最终统计脚本 SHA256', marker.get('analysis_script_sha256')),
                ('离线主分析器 SHA256 集合', '、'.join(sorted({a['analyzer_sha256'] for a in summary['arms'] if a.get('analyzer_sha256')})) or 'UNKNOWN'),
                ('最终离线 verifier SHA256', ready.get('verifier_sha256')),
                ('32 组配置集合 SHA256', hashlib.sha256(json.dumps(manifest['config_sha256'], sort_keys=True, separators=(',', ':')).encode()).hexdigest())]
    table(['身份', '值'], identity)
    table(['固定 artifact 路径', 'SHA256'], list(manifest['artifacts'].items()))
    paragraph('逐组配置原始 SHA、owned process 的关闭证据和原始请求摘要由 manifest、verification 与 statistics-ready 绑定。性能统计只使用完成门接纳的 32 个窗口，失败 attempt 及其额外耗时保留，不包装为成功请求。')
    heading('离线分析方法纠错审计', 3)
    paragraph('压力执行与离线分析分开记账。冻结 analyze.py 曾因 tuple 类型 counter 键在 JSON 序列化时抛错；该错误发生在压力窗口全部闭合之后，不属于业务请求失败或压力窗口执行失败。原离线失败 metadata 与冻结脚本均保留。')
    paragraph('analyze_offline_v2.py 只将 mock_echo_mismatch 恢复为独立字符串键，精确纠正一行；duplicate_do_calls_observed 的独立计数保持原样。verify_offline_v2.py 额外严格核验每组 analyzer SHA 与已声明纠错版本一致，原 manifest/harness 的冻结 SHA 校验不放宽。纠错不改原始数据、运行配置、指标算法或统计规则，没有重复压测。')
    nodes.append(('links', [('原离线失败 metadata', 'analysis-failure-01.json'), ('精确 diff、父/新 SHA 与 counter 回归证据', 'offline-analysis-correction.json'),
                            ('离线主分析 v2', 'analyze_offline_v2.py'), ('严格校验 v2', 'verify_offline_v2.py')]))
    paragraph('统计阶段另有一次 NR 排名实现纠错：数学定义始终是 ceil(N×q)。旧二进制浮点实现对 N=1640、q=0.55 误取第 903 项；精确十进制分数应取第 902 项。原 windows 的 1078.4399ms 已与第 902 项一致，错误只发生在离线复核实现。定义、阈值、raw/windows、完成回执和压力运行配置均未改变。')
    paragraph('旧统计脚本、该次统计失败回执、精确纠错与 N=20/100/1640 的分位数回归独立保留；最终统计实现按 analysis-complete 中的脚本 SHA 绑定。该统计失败也不计作业务请求或压力窗口失败。')
    nodes.append(('links', [('原统计失败回执', 'statistics/execution-attempt-01-failure.json'),
                            ('原统计脚本 attempt 01', 'statistics/analyze_stability-attempt-01.py'),
                            ('NR 计算纠错及回归证据', 'statistics/statistics-calculation-correction.json')]))
    table(['attempt/声明', '阶段', '逻辑组', '状态', 'client exit', '总耗时 s', '错误/备注'], [[a['path'], a.get('phase', '压测'), a.get('name'), a.get('state'), a.get('aiperf_exit_code'), a.get('total_seconds'), a.get('note')] for a in attempts] or [['无额外失败 attempt', '—', '—', '—', '—', '—', '以本轮目录与完成回执为准']])
    paragraph('离线分析若发生纠错，原失败 metadata、冻结 analyze.py 与纠错声明均保留。纠错版本的 SHA 与最终 verifier 资格检查单独可追溯，不修改压测原始数据、配置或统计规则。')
    heading('判定边界与下一步')
    paragraph('该结论仅是冻结 Mock、同一候选、同一输入和固定并发下的性能重复证据。四对窗口为小样本，多指标/多 cell 区间不是同时置信保证；缓存语义正确性、真实模型、真实 GPU 与生产长期稳定性均未据此验收。')
    for limit in protocol['limitations']: paragraph(limit)
    paragraph('下一步状态：prefill 优化未启动；路由优化未启动。本报告不自动授权或执行后续实验。')
    paragraph('证据入口：manifest.json；verification.json；statistics-ready.json；statistics/protocol.json；statistics/analysis.json；statistics/analysis-complete.json；statistics/paired-metrics.csv；statistics/pooled-metrics.csv；phase-times.csv。')
    return nodes

def render(nodes):
    md, body = [], []
    for node in nodes:
        if node[0] == 'h':
            _, level, text = node; md.append('#' * level + ' ' + text); body.append(f'<h{level}>' + html.escape(text) + f'</h{level}>')
        elif node[0] == 'p':
            md.append(node[1]); body.append('<p>' + html.escape(node[1]) + '</p>')
        elif node[0] == 'links':
            md.append(' · '.join('[' + label + '](' + target + ')' for label, target in node[1]))
            body.append('<p>' + ' · '.join('<a href="' + html.escape(target, quote=True) + '">' + html.escape(label) + '</a>' for label, target in node[1]) + '</p>')
        else:
            _, headers, rows = node
            safe = lambda value: fmt(value).replace('|', '\\|').replace('\n', '<br>')
            md.extend(['| ' + ' | '.join(safe(h) for h in headers) + ' |', '| ' + ' | '.join('---' for _ in headers) + ' |',
                       *['| ' + ' | '.join(safe(v) for v in row) + ' |' for row in rows]])
            body.append('<div class="table"><table><thead><tr>' + ''.join('<th>' + html.escape(fmt(h)) + '</th>' for h in headers) +
                        '</tr></thead><tbody>' + ''.join('<tr>' + ''.join('<td>' + html.escape(fmt(v)) + '</td>' for v in row) + '</tr>' for row in rows) + '</tbody></table></div>')
        md.append('')
    css = 'body{font:15px system-ui,sans-serif;color:#162435;margin:28px;line-height:1.65}p{max-width:1200px}h1,h2{margin-top:28px}.table{overflow-x:auto;margin:16px 0}table{border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{border:1px solid #c8d2dd;padding:7px 10px;text-align:right;white-space:nowrap}th{background:#eaf0f7}td:first-child,th:first-child{text-align:left;white-space:normal;min-width:150px;max-width:460px;overflow-wrap:anywhere}'
    return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>缓存稳定性报告</title><style>' + css + '</style><body>' + '\n'.join(body) + '</body></html>', '\n'.join(md)

def gated_load(root):
    ready, marker = load(root / 'statistics-ready.json'), load(root / 'statistics/analysis-complete.json')
    assert ready.get('status') == marker.get('status') == 'COMPLETE' and ready.get('groups') == marker.get('groups') == 32
    assert ready.get('closed') is True and ready.get('all_audits_pass') is True and marker.get('cells') == 4
    assert all(ready.get(key) == 0 for key in ['errors', 'new_reuse', 'payload_mismatch', 'origin_mock_echo_mismatch'])
    for file, digest in [('statistics/analysis.json', marker['analysis_sha256']), ('statistics/protocol.json', marker['protocol_sha256']),
                         ('statistics-ready.json', marker['statistics_ready_sha256']), ('statistics/paired-metrics.csv', marker['paired_metrics_sha256']),
                         ('statistics/pooled-metrics.csv', marker['pooled_metrics_sha256']), ('manifest.json', ready['manifest_sha256']),
                         ('summary.json', ready['summary_sha256']), ('windows.json', ready['windows_sha256']), ('verification.json', ready['verification_sha256'])]:
        assert sha(root / file) == digest, 'completed evidence changed: ' + file
    analysis, summary, manifest, protocol = [load(root / file) for file in ['statistics/analysis.json', 'summary.json', 'manifest.json', 'statistics/protocol.json']]
    assert analysis['schema'] == 'cache-stability-analysis-v1' and len(analysis['cells']) == 4 and len(analysis['windows']) == 32
    assert analysis['candidate_sha256'] == manifest['candidate_binary_sha256'] == protocol['candidate_sha256']
    assert analysis['protocol_sha256'] == marker['protocol_sha256']
    if marker.get('analysis_script_sha256'):
        assert sha(root / 'statistics/analyze_stability.py') == marker['analysis_script_sha256']
    attempts = []
    for directory in root.glob('runs*'):
        if directory.is_dir():
            for path in directory.rglob('receipt.json'):
                receipt = load(path)
                if receipt.get('state') != 'complete':
                    attempts.append(dict(path=str(path.relative_to(root)), name=receipt.get('name'), state=receipt.get('state'),
                                         aiperf_exit_code=receipt.get('aiperf_exit_code'), total_seconds=receipt.get('timings', {}).get('total_seconds'),
                                         note=str(receipt.get('error', 'UNKNOWN'))[:350]))
    for path in sorted(root.glob('analysis-failure-*.json')):
        failure = load(path)
        attempts.append(dict(path=path.name, phase='离线分析失败', name='主分析', state='FAILED',
                             total_seconds=failure.get('elapsed_seconds'), note=str(failure.get('error', failure.get('exception', '详见保留 metadata')))[:350]))
    for path in sorted((root / 'statistics').glob('*failure*.json')):
        failure = load(path)
        attempts.append(dict(path=str(path.relative_to(root)), phase='离线统计失败', name='稳定性统计', state='FAILED',
                             total_seconds=failure.get('elapsed_seconds'), note=str(failure.get('error', failure.get('exception', '详见保留统计回执')))[:350]))
    correction_path = root / 'offline-analysis-correction.json'
    if correction_path.exists():
        correction = load(correction_path)
        attempts.append(dict(path=correction_path.name, phase='离线纠错声明', name=correction.get('corrected_analyzer'), state=correction.get('status'),
                             note=correction.get('exact_behavior_change', '详见 SHA 与精确 diff')))
    return analysis, summary, manifest, ready, protocol, marker, attempts

def self_test():
    facts = dict(a=[100] * 4, b=[99] * 4, paired_gain_percent=[1, -1, 1, -1], mean_paired_gain_percent=0., ci95_percent=[-2., 2.],
                 direction_counts=dict(gain=2, tie=0, regression=2), status='NOT_DEMONSTRATED')
    reuse = dict(success=100, repeat=50, new=50, hits=0, new_reuse=0, do_observed_requests=0, observed_do_calls=0, do_calls_per_1000_completed=None,
                 observed_mock_terminal_count=100, hit_do0=0, hit_partial_mock_output_avoidance=0, hit_dispatch_unknown=0, avoided_mock_output_units=0,
                 layers={layer: dict(hits=0) for layer in ['L1', 'L2', 'L3', 'UNKNOWN']}, cost_observations={'mock_decode_ms': dict(observed_requests=0, sum=0)})
    pool = dict(requests=100, **{k: 100. for k in METRICS}, native_elapsed_seconds_sum=60., reuse_and_cost=reuse)
    cells = [dict(concurrency=c, scenario=s, performance_stability_status='NOT_DEMONSTRATED', pair_ids=['ABBA_P1','ABBA_P2','BAAB_P1','BAAB_P2'],
                  paired_nr_metrics={k: facts for k in METRICS}, pooled_from_raw_requests={'A': pool, 'B': pool},
                  pooled_descriptive_gain_percent={k: 1. for k in METRICS}, paired_native_metrics_separate={k: {'status':'NOT_AVAILABLE'} for k in NATIVE},
                  nr_native_sensitivity={}, baseline_A_block2_vs_block1_change_percent={k:0. for k in METRICS}) for c in [32,128] for s in ['ISO','FULL']]
    windows = [dict(id=f'synthetic_{i}',pair_id='pair',arm='A',native_request_count=100,**{k:100. for k in METRICS}) for i in range(32)]
    analysis = dict(performance_stability_status='NOT_DEMONSTRATED',cells=cells,windows=windows)
    summary = dict(arms=[dict(name='synthetic',timings={})])
    manifest = {k:'synthetic_sha' for k in ['candidate_binary_sha256','source_snapshot_sha256','inputs_sha256','labels_sha256','prime_sha256']}
    manifest.update(config_sha256={'synthetic':'sha'},artifacts={'<script>':'sha'})
    ready = {k:'synthetic_sha' for k in ['manifest_sha256','windows_sha256','summary_sha256']}
    marker = dict(protocol_sha256='synthetic_sha',analysis_sha256='synthetic_sha')
    page, markdown = render(sections(analysis,summary,manifest,ready,{'limitations':['合成 schema 测试，非实测结果']},marker,[]))
    assert '尚未证实缓存客户端性能稳定改善' in page and 'prefill 优化未启动' in page and 'UNKNOWN' in page and '&lt;script&gt;' in page and '<script>' not in page
    assert '| 主口径指标 |' in markdown and 'native TTFT P55' in markdown
    assert all(len(node[1]) == len(row) for node in sections(analysis,summary,manifest,ready,{'limitations':[]},marker,[]) if node[0]=='table' for row in node[2])
    print('SYNTHETIC_SCHEMA_RENDER_PASS: no completed data read or report files written')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        self_test(); return
    assert args.root.resolve() == ROOT, 'renderer is scoped to its own artifact root'
    started = time.perf_counter()
    page, markdown = render(sections(*gated_load(ROOT)))
    for filename, text in [('report.html', page), ('report.md', markdown)]:
        temp = ROOT / (filename + '.tmp')
        temp.write_text(text, encoding='utf-8'); os.replace(temp, ROOT / filename)
    (ROOT / 'report-generation.json').write_text(json.dumps(dict(status='COMPLETE', seconds=time.perf_counter()-started,
        generator_sha256=sha(Path(__file__)), html_sha256=sha(ROOT/'report.html'), markdown_sha256=sha(ROOT/'report.md'),
        statistics_ready_sha256=sha(ROOT/'statistics-ready.json'), analysis_complete_sha256=sha(ROOT/'statistics/analysis-complete.json'),
        next_step='prefill/route NOT_STARTED'),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('REPORT_COMPLETE', ROOT / 'report.html')

if __name__ == '__main__':
    main()
