import csv
import hashlib
import html
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def field_ms(arm, key, quantile):
    value = arm['gateway_observed_fields'].get(key, {}).get(quantile)
    return None if value is None else value / 1e6

def table(head, rows):
    def cell(value):
        return html.escape('UNKNOWN' if value is None else f'{value:.3f}' if isinstance(value, float) else str(value))
    return '<div class="scroll"><table><thead><tr>' + ''.join('<th>' + cell(x) + '</th>' for x in head) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join('<td>' + cell(x) + '</td>' for x in row) + '</tr>' for row in rows) + '</tbody></table></div>'

def main():
    summary = read(ROOT / 'bench-combined/summary.json')
    policy = read(ROOT / 'audit_execution_policy.json')
    functional = read(ROOT / 'functional-regression-03/functional-receipt.json')
    checks = read(ROOT / 'validation/checks.json')
    snapshot = read(ROOT / 'source_snapshot.json')
    manifest = summary['manifest']
    source = Path(manifest['source'])
    assert policy['status'] == 'PASS_SCOPED_OBSERVED_EXECUTION_POLICY'
    assert functional['state'] == 'complete' and functional['run_all_exit_code'] == 0 and functional['closure_pass']
    assert all(sha(source / name) == digest for name, digest in snapshot['changed_files'].items())
    assert all(x['exit_code'] == 0 for x in checks)
    arms = summary['arms']
    indexed = {a['name']: a for a in arms}
    rows = []
    for a in arms:
        nt = a['native_percentiles']['time_to_first_token']
        rows.append(dict(name=a['name'], requests=a['requests'], errors=a['errors'],
                         ttft_mean_ms=nt['avg'], ttft_p99_native_ms=nt['p99'], ttft_p95_native_ms=nt['p95'],
                         ttft_p55_nearest_rank_ms=a['all']['ttft_ms']['p55'],
                         ttft_min_ms=nt['min'], ttft_max_ms=nt['max'],
                         tpot_all_ms=a['all']['tpot_ms']['mean'], tpot_origin_ms=a['origin']['tpot_ms']['mean'],
                         latency_mean_ms=a['all']['latency_ms']['mean'], rps=a['native_request_rps'],
                         hits=sum(v for k, v in a['cache_paths'].items() if k.startswith('HIT/')),
                         group_wall_seconds=a['timings']['total_seconds']))
    with (ROOT / 'metrics-native.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    metrics = {r['name']: r for r in rows}
    comparisons = []
    for a in arms:
        refs = [a.get('reference'), a.get('change_reference')]
        if a['phase'] == 'B-full':
            refs.append(f"C{a['concurrency']}_ISO_B0")
        if a['name'].endswith('CAND_BOUNDED_OVERLAP') and a['phase'] == 'B-full':
            refs.append(f"C{a['concurrency']}_FULL_NO_L3_END")
        for ref in dict.fromkeys(x for x in refs if x and x != a['name']):
            before, after = metrics[ref], metrics[a['name']]
            row = dict(case=a['name'], reference=ref)
            for key in ['ttft_mean_ms', 'ttft_p99_native_ms', 'ttft_p95_native_ms', 'ttft_p55_nearest_rank_ms', 'tpot_all_ms', 'tpot_origin_ms', 'latency_mean_ms', 'rps']:
                b, v = before[key], after[key]
                row[key + '_improvement_percent'] = None if b in (None, 0) or v is None else 100 * (v / b - 1) * (1 if key == 'rps' else -1)
            comparisons.append(row)
    with (ROOT / 'comparisons-native.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(comparisons[0])); writer.writeheader(); writer.writerows(comparisons)
    full = []
    for c in [32, 128]:
        old, new = metrics[f'C{c}_ORIG_FULL_STAGED'], metrics[f'C{c}_CAND_BOUNDED_OVERLAP']
        full.append([c, old['ttft_p99_native_ms'], new['ttft_p99_native_ms'], 100 * (1 - new['ttft_p99_native_ms'] / old['ttft_p99_native_ms']), old['rps'], new['rps'], old['tpot_all_ms'], new['tpot_all_ms']])
    timing_keys = ['semantic_dependency_start_seconds', 'mock_start_seconds', 'proxy_start_seconds', 'warmup_seconds', 'settle_seconds', 'aiperf_process_seconds', 'post_client_origin_drain_seconds', 'final_snapshots_seconds', 'teardown_seconds', 'total_seconds']
    parts = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>L3 等待与反馈修复：实现和实测</title><style>body{font:15px/1.6 system-ui;margin:28px;color:#182637}h1{font-size:26px}h2{margin-top:28px}.scroll{overflow:auto}table{border-collapse:collapse;white-space:nowrap;font-size:13px}th,td{padding:6px 9px;border:1px solid #ccd6df;text-align:right}th:first-child,td:first-child{text-align:left}th{background:#edf3f8}.note{background:#fff4dc;padding:12px}a{color:#075da8}</style><h1>L3 等待与路由反馈修复：实现和实测</h1>',
             '<p>版本 1 · 2026-11-15 · 实现/集成协调 · 本地候选，未发布。来源：冻结源快照、原生 AIPerf、逐请求网关与 Mock 日志。</p>',
             '<p><strong>工程修复及官方功能回归通过。32 并发尾延迟明显改善；128 并发尚未建立稳定净收益。</strong>100ms 是本轮候选，未更改全局默认、查询并发 4 或 0.92/0.08 复用门槛。</p>',
             '<h2>已实现</h2><ul><li>M11：客户端完整 TTFT 与实际回源派发到首可见内容分开；重试归属最终实际节点。元数据、取消、非流式完整响应和被语义决策遮挡的首字不补造后端样本。</li><li>M7：显式识别回源派发口径，避免再次扣除独立网关排队；旧调用方保持兼容。</li><li>M8：总预算提前覆盖生命周期发布等锁，后续继承剩余截止时间；该生命周期选项在主压测中关闭，不能把此修复归因为提速来源。</li><li>M0：新增明确选择的 staged + overlap + 100ms 配置样例。预算为协作式 context 截止，不能硬抢占不响应取消的 CPU 工作。</li></ul>',
             '<h2>原版全网关与预算加并行候选</h2>',
             table(['并发', '原版 P99 ms', '候选 P99 ms', 'P99 改善 %', '原版 RPS', '候选 RPS', '原版 TPOT ms', '候选 TPOT ms'], full),
             '<div class="note">32 并发候选 1111 请求中 L3 HIT 为 0；更短预算换来了尾延迟保护，也损失了原版的缓存交付收益。128 并发无 L3 控制组 P99 从 1458.074ms 漂移到 1579.464ms（约 8.3%）；候选的约 7% 改善不足以证明稳定优势。低命中流量可仅关闭 L3，保留动态路由和精确缓存；需要复用的业务应单独验证预算、命中损失与真实回源成本。</div>',
             '<h2>测试条件和统计口径</h2><p>两快两慢 Mock：120/260ms 基础延迟，8/14ms 配置 TPOT，固定 128 个 Mock 工作单位；原种子与输入 SHA 不变。每档先隔离基线和 L3，再测全网关中仅关闭 L3、原版、反馈修正、预算、预算加并行和结束控制。每组发压 60 秒，允许排空 120 秒，预热 4 请求不计入业务结果。固定并发闭环，各组消费的输入前缀长度不同；配置间差值不是逐请求配对因果分解。</p><p>P99/P95 和 RPS 用原生 AIPerf；P55 从逐请求记录按 nearest-rank 计算。原报告另外保留全部 nearest-rank 分位数。TPOT 为 ms/Mock 工作单位，全量含缓存交付；回源列只统计回源交付请求，不把取消且未生成正文的工作补为零 TPOT。</p>',
             '<h2>所有组指标</h2>']
    for c in [32, 128]:
        parts += [f'<h3>{c} 并发</h3>', table(['组', '请求', 'HIT', 'P99 原生 ms', 'P95 原生 ms', 'P55 NR ms', 'TPOT 全量', 'TPOT 回源', 'RPS', '整组秒'], [[r['name'], r['requests'], r['hits'], r['ttft_p99_native_ms'], r['ttft_p95_native_ms'], r['ttft_p55_nearest_rank_ms'], r['tpot_all_ms'], r['tpot_origin_ms'], r['rps'], r['group_wall_seconds']] for r in rows if indexed[r['name']]['concurrency'] == c])]
    parts += ['<p><a href="metrics-native.csv">原生指标 CSV</a> · <a href="comparisons-native.csv">各参考组全部提升率 CSV</a> · <a href="bench-combined/report.html">逐组完整原始报告</a></p>',
              '<h2>回源成本与审计</h2><p>18 个有效组共 24148 请求，业务错误 0，NEW 复用 0，逐请求在途峰值为 32/128。230 个 HIT 中 31 个实际启动 Mock 回源，不能算作零后台工作。7 个 staged/escalate 提前派发、24 个显式并行均保留真实取消成本；纯 decode 和真实模型远端释放仍为 UNKNOWN。</p><p>原冻结检查器误将 overlap=false 的任何 HIT 回源视为违规，原 FAIL 未覆盖。独立策略审计按公开契约和逐请求证据核验 7 个 escalate 分支，224 项断言通过，1673 个原始文件与分析视图 SHA 相同。<a href="audit_execution_policy.html">独立策略审计</a> · <a href="upstream-feedback-analysis.html">后端首字覆盖与时钟分析</a></p>',
              '<h2>L3 编排耗时（毫秒）</h2>',
              table(['组', '派发等待均值', '派发等待 P99', '查询结束相对入口均值', '查询结束相对入口 P99'], [[a['name'], field_ms(a, 'request_execution_dispatch_wait_ns', 'mean'), field_ms(a, 'request_execution_dispatch_wait_ns', 'p99'), field_ms(a, 'request_execution_lookup_finished_elapsed_ns', 'mean'), field_ms(a, 'request_execution_lookup_finished_elapsed_ns', 'p99')] for a in arms if a['full'] and a['semantic']]),
              '<p>查询结束列是访问日志记录的相对请求入口时刻，含前置路径，不是某个依赖的纯执行时间；与并行回源存在重叠，不能直接相加。未知值不补零。独立 embedding/vector/reranker 本轮未开启重型阶段观察器，不以聚合差值伪造其耗时。</p>',
              '<h2>完整回源请求的 Mock 阶段耗时（毫秒）</h2>',
              table(['组', '回源 N', '排队均值', '排队 P99', 'Prefill 均值', 'Prefill P99', '首正文解码等待均值', '解码墙钟均值', '生成完成均值'], [[a['name'], a['origin']['n']] + [a['stage_times'][k][q] for k, q in [('queue_wall_ms', 'mean'), ('queue_wall_ms', 'p99'), ('prefill_wall_ms', 'mean'), ('prefill_wall_ms', 'p99'), ('first_content_decode_wait_ms', 'mean'), ('decode_wall_ms', 'mean'), ('generation_done_elapsed_ms', 'mean')]] for a in arms]),
              '<p>此表只含完整回源交付请求，各阶段有各自样本数；不将取消请求中带默认起点的 decode_wall_ms 解释为纯解码。取消回源的已知队列/Prefill/终端成本另见策略审计；阶段 P99 不可相加。</p>',
              '<h2>每组各部分耗时（秒）</h2><p>18 组整组累计 ' + f"{sum(r['group_wall_seconds'] for r in rows):.3f}" + ' 秒，其中正式发压合计 1080 秒。另有一次 AIPerf 启动注册超时，90.062 秒、仅 4 次预热、0 正式请求；失败目录原样保留。恢复仅将服务注册期限 30→120 秒，其他发压参数不变，初始化/可能重注册的边界见独立报告。</p>',
              table(['组', '语义依赖', 'Mock', '网关', '预热', '静置', 'AIPerf 进程', '末尾回源排空', '最终快照', '关闭', '总计'], [[a['name']] + [a['timings'].get(k) for k in timing_keys] for a in arms]),
              '<p>AIPerf 进程时长包含客户端初始化、60 秒发压及排空；回源排空是最终快照的子项，不应重复相加。不能用聚合分位数相减构造 embedding/rerank 等阶段耗时。</p>',
              '<h2>验证</h2>', table(['检查', '退出码', '耗时秒'], [[x['name'], x['exit_code'], x['seconds']] for x in checks]),
              '<p>官方 tests/run-all.ps1：退出码 0，完成且自有进程闭合；耗时 ' + f"{functional['elapsed_seconds']:.3f}" + ' 秒。attempt01 被私有进程归属检查器提前中断；attempt02 完整执行后仅两个调试接口因夹具管理员权限缺失返回 403，其余 8 项通过。原执行器、夹具、记录和调用标记均保留，修正私有夹具后在全新 attempt03 完成。生产鉴权和官方测试断言未更改。P1 脚本部分阶段出现 unknown 后端并仍判 PASS，因此命令通过不代表路由降权场景充分验收；路由反馈修正另有定向单测与本轮真实回源日志。Windows -race 在测试执行前以 0xc0000139 退出，本次没有竞态检测通过结论。</p>',
              '<p><a href="candidate-full.patch">完整源码补丁（含新文件）</a> · <a href="source_snapshot.json">冻结源码和候选身份</a> · <a href="delivery-verification.json">交付核验</a> · <a href="functional-regression-03/functional-receipt.json">官方回归收据</a></p>',
              '<p>源码基线 ' + snapshot['base_commit'] + '，候选二进制 SHA256 ' + snapshot['candidate_binary_sha256'] + '。全部源改动与冻结快照一致，未推送或部署。本结果只适用于该单次固定 Mock，不代表真实大模型性能、通用回答正确性或正式性能验收通过。</p></html>']
    (ROOT / 'delivery-report.html').write_text(''.join(parts), encoding='utf-8')
    output = dict(engineering='PASS', functional='PASS', performance='SINGLE_WINDOW_MOCK_OBSERVATION_NOT_FORMAL_ACCEPTANCE',
                  groups=18, requests=sum(a['requests'] for a in arms), errors=sum(a['errors'] for a in arms),
                  new_reuse=sum(a['audit']['new_reused'] for a in arms), source_unchanged=True,
                  candidate_binary_sha256=snapshot['candidate_binary_sha256'], original_audit='FAIL_RETAINED',
                  scoped_policy_audit=policy['status'], race='UNAVAILABLE', generated_unix=time.time())
    (ROOT / 'delivery-verification.json').write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(output, ensure_ascii=False))

if __name__ == '__main__':
    main()
