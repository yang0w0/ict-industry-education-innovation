"""Seal the two real-L3 windows, retaining all timed and correctness samples."""
import hashlib
import json
import math
from pathlib import Path
import runpy
import statistics

R=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
result=read(R/'results.json');ended=read(R/'runtime-ended.json')
assert result['complete'] and ended['complete'] and ended['global_lease_released']
runpy.run_path(str(R/'campaign.py'))['verify'](read(R/'manifest.json'))
assert read(R/'configs/C32A.json')==read(R/'configs/C32B.json')

def stats(values):
    values=sorted(values);n=len(values)
    return dict(n=n,mean=statistics.mean(values),p50=values[math.ceil(.5*n)-1],
        p95=values[math.ceil(.95*n)-1],p99=values[math.ceil(.99*n)-1],max=values[-1])

arms=[]
for a in result['timed']:
    p=R/'runs'/a['name'];rows=read(p/'requests-audited.json')
    assert a['measurement_integrity'] and a['status']=='PASS'
    assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
    runtime=read(p/'reranker-runtime-observed.json')
    args=runtime['args'];threads=int(args[args.index('-t')+1])
    assert int(args[args.index('-tb')+1])==threads and int(args[args.index('-np')+1])==16
    cache=read(p/'cache-after.json')['body']['semantic_l3']
    hits=[r for r in rows if r['cached']]
    arms.append(dict(name=a['name'],reranker_threads=threads,requests=a['requests'],errors=a['errors'],
        hit_ttft_ms=stats([r['raw_ttft_ms'] for r in hits]),all_ttft_ms=a['raw_wire_ttft_ms'],
        all_tpot_ms=a['all']['tpot_ms'],rps=a['native_request_rps'],reuse=a['reuse_quality'],
        repeat_hit_rate=a['reuse_quality']['repeat_correct_hits']/a['cohort_counts']['REPEAT'],
        semantic_failures=cache['failures'],semantic_timeouts=cache['timeouts'],semantic_skips=cache['skips'],
        semantic_stage=cache['stage'],semantic_rpc=cache['rpc']))
assert [a['reranker_threads'] for a in arms]==[16,4]
controls=[]
for a in result['controls']:
    p=R/'runs'/a['name'];rows=read(p/'controls-results.json')
    assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
    controls.append(dict(name=a['name'],cases=len(rows),correct=sum(r['correct'] for r in rows),
        wrong_reuse=sum(r.get('cached',False) and not r['correct'] for r in rows),
        positive_hits=sum(r.get('cached',False) for r in rows if r['kind']=='positive')))
b,c=arms
improve=lambda new,old:(1-new/old)*100
report=dict(arms=arms,controls=controls,source_binary_and_gateway_config_unchanged=True,
    hit_p99_reduction_pct=improve(c['hit_ttft_ms']['p99'],b['hit_ttft_ms']['p99']),
    all_ttft_p99_reduction_pct=improve(c['all_ttft_ms']['p99'],b['all_ttft_ms']['p99']),
    all_tpot_mean_reduction_pct=improve(c['all_tpot_ms']['mean'],b['all_tpot_ms']['mean']),
    rps_change_pct=(c['rps']/b['rps']-1)*100,
    scope='C32, 60 seconds per arm, real L3, truth Mock generation, one sequential pair; no server deployment')
(R/'comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
lines=['L3 尾延迟优化：重排 16 线程与 4 线程对照','',
    '各 C32、发压 60 秒。使用同一网关二进制、完全相同网关配置、冻结输入和独立真值；每组新缓存、原有 4 条种子预热，保留首轮突发。',
    '唯一服务参数变化：重排 -t 16 -tb 16 改为 -t 4 -tb 4；-np 16、上下文 4096、CUDA0、模型文件、Embedding 与 Qdrant 均保持。',
    '正式对照关闭阶段诊断，与原受测配置一致。阶段定位来自独立诊断窗 l3-tail-observe17；不混入本轮性能。','',
    '指标 | 16 线程 | 4 线程']
for name,get in [('请求数',lambda a:a['requests']),('HTTP/SSE 错误',lambda a:a['errors']),
    ('L3 命中数',lambda a:a['hit_ttft_ms']['n']),('命中平均 TTFT ms',lambda a:a['hit_ttft_ms']['mean']),
    ('命中 TTFT P50 ms',lambda a:a['hit_ttft_ms']['p50']),('命中 TTFT P95 ms',lambda a:a['hit_ttft_ms']['p95']),
    ('命中 TTFT P99 ms',lambda a:a['hit_ttft_ms']['p99']),('命中最大 TTFT ms',lambda a:a['hit_ttft_ms']['max']),
    ('全请求 TTFT P99 ms',lambda a:a['all_ttft_ms']['p99']),('全请求最大 TTFT ms',lambda a:a['all_ttft_ms']['max']),
    ('全请求 TPOT 平均 ms/模拟单位',lambda a:a['all_tpot_ms']['mean']),('成功 RPS',lambda a:a['rps']),
    ('REPEAT 正确命中率 %',lambda a:a['repeat_hit_rate']*100)]:
    lines.append(f'{name} | {get(b):.2f} | {get(c):.2f}')
lines+=['',f"L3 命中 P99 降低 {report['hit_p99_reduction_pct']:.2f}%；全请求 TTFT P99 降低 {report['all_ttft_p99_reduction_pct']:.2f}%；吞吐变化 {report['rps_change_pct']:+.2f}%。"]
for a in arms:lines.append(f"{a['name']} 复用正确 {a['reuse']['correct']}/{a['reuse']['reused']}；错误复用 {a['reuse']['wrong']}，NEW 被复用 {a['reuse']['new_reused']}；依赖失败 {a['semantic_failures']}，超时 {a['semantic_timeouts']}。")
for a in controls:lines.append(f"{a['name']} 独立边界题正确 {a['correct']}/{a['cases']}，错误复用 {a['wrong_reuse']}，4 条额外正向改写命中 {a['positive_hits']}/4。")
lines+=['','诊断：首轮数条慢命中的重排服务调用约 173–178 ms、等槽 0；Embedding 约 17–22 ms、向量查询约 1–4 ms。部分中途慢请求主要等待投机重排结果，其底层服务/等槽细分未观测，保持未知。',
    '服务探针依次测试 16/4/8/16 线程，每种 3 轮 C32 突发，仅用于选型；384 条均成功，Top-1 次序未变，但并发批次间原始 logit 存在差异（最大 0.4473），不声称分数逐位相同。正确性以完整网关独立真值及边界题为准。',
    '没有改变缓存阈值、完整验证流程、模拟上游预填充、SSE 分块方式或输入题集。未删除首轮慢样本。',
    '这是本地真实 L3 服务优化；生成端仍为真值 Mock，TPOT 使用模拟输出单位且含缓存回放零值。单对短窗不代表跨轮稳定性或服务器验收。',
    '网关生产源码及二进制未修改；本轮仅调整重排服务启动参数。所有自有进程已关闭，测试端口与全局锁释放。']
(R/'report.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in ['arms','controls']},ensure_ascii=False))
