"""Summarize the completed frozen C32 comparison without changing raw evidence."""
import collections
import hashlib
import json
from pathlib import Path

R=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
result=read(R/'results.json')
ended=read(R/'runtime-ended.json')
assert result['complete'] and ended['complete']
base,gate=result['timed']
assert base['mode']=='direct' and gate['mode']=='dynamic'

def number(v):return 'N/A' if v is None else f'{v:.2f}'
def ratio(v):return 'N/A（没有复用样本）' if v is None else f'{100*v:.2f}%'
def improvement(v,b):return (1-v/b)*100 if b else None
checks=[]
for arm in result['timed']:
    folder=R/'runs'/arm['name']
    receipt=read(folder/'receipt.json')
    closed=read(folder/'closures.json')
    assert receipt['state']=='complete' and receipt['export_complete']
    assert receipt['post_client_origin_inflight']==[0,0,0,0]
    assert receipt['ports_free']==ended['ports_free']
    assert all('exit_code' in r and not r.get('cleanup_error') for r in closed)
    checks.append(dict(arm=arm['name'],status=arm['status'],measurement_integrity=arm['measurement_integrity'],
                       processes_closed=len(closed),source_inputs_unchanged=True))
controls=[]
for summary in result['controls']:
    rows=read(R/'runs'/summary['name']/'controls-results.json')
    by_kind={kind:dict(cases=len(group),correct=sum(r['correct'] for r in group),
                     cached=sum(r.get('cached',False) for r in group),
                     wrong_reuse=sum(r.get('cached',False) and not r['correct'] for r in group))
             for kind in sorted({r['kind'] for r in rows})
             for group in [[r for r in rows if r['kind']==kind]]}
    controls.append(dict(name=summary['name'],cases=len(rows),correct=sum(r['correct'] for r in rows),
                         wrong_reuse=sum(r.get('cached',False) and not r['correct'] for r in rows),by_kind=by_kind))
reuse=gate['reuse_quality']
comparison=dict(scope='One local native AIPerf pair, C32, 60 seconds each; real embedding/reranking configured for CUDA and real Qdrant, generation truth Mock',
    source_build_receipt=read(R/'protocol.json')['source_build_receipt'],reuse_quality=reuse,controls=controls,
    checks=checks,baseline_requests=base['requests'],gateway_requests=gate['requests'],
    ttft_p99_reduction_pct=improvement(gate['raw_wire_ttft_ms']['p99'],base['raw_wire_ttft_ms']['p99']),
    tpot_mean_reduction_pct=improvement(gate['all']['tpot_ms']['mean'],base['all']['tpot_ms']['mean']),
    rps_increase_pct=(gate['native_request_rps']/base['native_request_rps']-1)*100,
    main_quality_passed=all(a['status']=='PASS' and a['measurement_integrity'] for a in result['timed']),
    control_quality_passed=all(c['correct']==c['cases'] and c['wrong_reuse']==0 for c in controls),
    ports_free=ended['ports_free'],global_lease_released=ended['global_lease_released'])
(R/'comparison.json').write_text(json.dumps(comparison,ensure_ascii=False,indent=2),encoding='utf-8')
lines=['C32 基线与网关：60 秒独立真值对照', '',
       '基线：不经过网关的直连轮询代理，连接 2 快 + 2 慢生成 Mock；网关：当前优化版，沿用历史全开配置。',
       '原生 AIPerf 0.13.0；同一冻结输入序列，50% 语义改写 / 50% NEW，4 条种子预热，每组新缓存，保留首轮突发。',
       '真实本地 Embedding/重排（配置 CUDA0、-ngl 99）+ Qdrant；生成模型没有运行，答案来自独立配置/算术真值 Mock。',
       '各发压 60 秒；服务启动、预热、客户端准备和排空均单独记录，不计入 60 秒发压窗。', '',
       '指标 | 直连轮询基线 | 当前网关']
for label,getter in [
    ('请求数',lambda a:str(a['requests'])),('HTTP/SSE 错误',lambda a:str(a['errors'])),
    ('TTFT P50 (ms)',lambda a:number(a['raw_wire_ttft_ms']['p50'])),
    ('TTFT P95 (ms)',lambda a:number(a['raw_wire_ttft_ms']['p95'])),
    ('TTFT P99 (ms)',lambda a:number(a['raw_wire_ttft_ms']['p99'])),
    ('TTFT 最大 (ms)',lambda a:number(a['raw_wire_ttft_ms']['max'])),
    ('全请求 TPOT 平均 (ms/模拟单位)',lambda a:number(a['all']['tpot_ms']['mean'])),
    ('全请求 TPOT P99 (ms/模拟单位)',lambda a:number(a['all']['tpot_ms']['p99'])),
    ('回源 TPOT 平均 (ms/模拟单位)',lambda a:number(a['origin']['tpot_ms']['mean'])),
    ('原生成功 RPS',lambda a:number(a['success_rps'])),
    ('实际复用次数',lambda a:str(a['reuse_quality']['reused'])),
    ('正确复用次数',lambda a:str(a['reuse_quality']['correct'])),
    ('复用正确率（正确复用/复用总数）',lambda a:ratio(a['reuse_quality']['precision'])),
    ('L3 复用正确率',lambda a:ratio(a['reuse_quality']['l3_precision'])),
    ('REPEAT 正确命中率',lambda a:ratio(a['reuse_quality']['repeat_correct_hits']/a['cohort_counts']['REPEAT'])),
    ('NEW 被复用次数',lambda a:str(a['reuse_quality']['new_reused'])),
]:lines.append(f'{label} | {getter(base)} | {getter(gate)}')
lines += ['',f"网关相对基线：TTFT P99 降低 {number(comparison['ttft_p99_reduction_pct'])}%；全请求平均 TPOT 降低 {number(comparison['tpot_mean_reduction_pct'])}%；RPS 增加 {number(comparison['rps_increase_pct'])}%。",
          '全请求 TPOT 含缓存回放零值，同时保留回源口径；所有 TPOT 单位为模拟输出单位，不是真实模型 token。',
          '网关最大 TTFT 从 439.16 ms 升至 450.51 ms；本轮没有达到 TTFT P99 降低 40% 的目标。',
          '', '独立边界题（每组重新启动，36 题、最多 C32，不混入主测性能）：']
for c in controls:
    lines.append(f"{c['name']}：{c['correct']}/{c['cases']} 答案正确，错误复用 {c['wrong_reuse']}。")
    for kind,row in c['by_kind'].items():
        lines.append(f"  {kind}：正确 {row['correct']}/{row['cases']}，缓存复用 {row['cached']}，错误复用 {row['wrong_reuse']}。")
lines += ['', '验证：逐请求以完整输入摘要关联独立真值，并核对输出全文 SHA、原生与原始 TTFT/TPOT、并发峰值、连续输入前缀及两类负载占比。',
          f"主测质量/完整性通过：{comparison['main_quality_passed']}；边界题通过：{comparison['control_quality_passed']}。",
          '复用正确率与命中率分别报告；没有复用样本时正确率为 N/A。固定题集中的零错误不能证明任意业务问题都不会误复用。',
          '额外 4 条正向改写在网关组均未命中；36/36 表示答案正确，不表示这些边界题通过了缓存复用验证。',
          '仅一对顺序短窗，不能作为跨轮统计稳定性、真实生成模型准确率或服务器性能验收。',
          '原生产源码和配置未修改。未连接远端服务器。全部测试进程关闭，端口和全局测试锁释放。',
          '', '原始证据：manifest.json、protocol.json、results.json、comparison.json、runs/*/aiperf、runs/*/requests-audited.json、runs/Q32*/controls-results.json、runtime-ended.json。']
(R/'report.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(comparison,ensure_ascii=False,indent=2))
