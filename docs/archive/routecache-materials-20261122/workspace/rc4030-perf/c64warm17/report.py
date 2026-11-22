"""Audit and summarize the frozen C64 direct-RR/current-gateway comparison."""
import hashlib
import json
import math
from pathlib import Path
import runpy
import socket
import statistics

R=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
result=read(R/'results.json');ended=read(R/'runtime-ended.json');manifest=read(R/'manifest.json')
assert result['complete'] and ended['complete'] and ended['global_lease_released']
runpy.run_path(str(R/'campaign.py'))['verify'](manifest)
assert not (R.parents[1]/'routecache-performance-runtime.lock.json').exists()
for port in ended['ports_free']:
    with socket.socket() as s:s.bind(('127.0.0.1',port))
base,gate=result['timed']
assert base['mode']=='direct' and gate['mode']=='dynamic'
assert [a['name'] for a in result['timed']]==['C64A','C64B']

def stats(values):
    values=sorted(values);n=len(values)
    if not n:return dict(n=0,mean=None,p50=None,p95=None,p99=None,max=None)
    return dict(n=n,mean=statistics.mean(values),p50=values[math.ceil(.5*n)-1],
                p95=values[math.ceil(.95*n)-1],p99=values[math.ceil(.99*n)-1],max=values[-1])

checks=[];details=[]
for a in result['timed']:
    p=R/'runs'/a['name'];receipt=read(p/'receipt.json');closed=read(p/'closures.json')
    assert a['concurrency']==64 and a['measurement_integrity'] and a['audit']['peak_client_inflight']==64
    assert receipt['state']=='complete' and receipt['export_complete']
    assert receipt['post_client_origin_inflight']==[0,0,0,0] and receipt['ports_free']==ended['ports_free']
    assert all('exit_code' in c and not c.get('cleanup_error') for c in closed)
    rows=read(p/'requests-audited.json');hits=[r for r in rows if r['cached']]
    l3=[r for r in hits if r['cache_layer']=='L3']
    start=min(r['start_ns'] for r in rows)
    details.append(dict(name=a['name'],requests=a['requests'],errors=a['errors'],
        all_ttft_ms=a['raw_wire_ttft_ms'],all_tpot_ms=a['all']['tpot_ms'],origin_tpot_ms=a['origin']['tpot_ms'],
        rps=a['native_request_rps'],reuse=a['reuse_quality'],l3_ttft_ms=stats([r['raw_ttft_ms'] for r in l3]),
        repeat_correct_hit_rate=a['reuse_quality']['repeat_correct_hits']/a['cohort_counts']['REPEAT'],
        all_answers_correct=sum(r['success'] and r['truth_correct'] for r in rows),
        slowest_l3_hits=[dict(sequence=r['sequence'],start_seconds=(r['start_ns']-start)/1e9,ttft_ms=r['raw_ttft_ms'])
                         for r in sorted(l3,key=lambda r:r['raw_ttft_ms'],reverse=True)[:10]]))
    checks.append(dict(name=a['name'],status=a['status'],measurement_integrity=a['measurement_integrity'],
                       peak_client_inflight=a['audit']['peak_client_inflight'],closed_processes=len(closed),audit=a['audit']))
controls=[]
for a in result['controls']:
    p=R/'runs'/a['name'];rows=read(p/'controls-results.json')
    assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
    controls.append(dict(name=a['name'],cases=len(rows),correct=sum(r['correct'] for r in rows),
        wrong_reuse=sum(r.get('cached',False) and not r['correct'] for r in rows),errors=sum('error' in r for r in rows),
        positive_cases=sum(r['kind']=='positive' for r in rows),
        positive_hits=sum(r.get('cached',False) for r in rows if r['kind']=='positive')))
warm=read(R/'runs/C64B/reranker-startup-warmup.json')
assert warm['ready'] and warm['requests']==85 and warm['cache_writes']==0
observed=read(R/'runs/C64B/reranker-runtime-observed.json')['args']
assert [int(observed[observed.index(f)+1]) for f in ['-t','-tb','-np']]==[16,16,16]
cache=read(R/'runs/C64B/cache-after.json')['body']['semantic_l3']
improve=lambda new,old:(1-new/old)*100
comparison=dict(scope='Fresh sequential direct-RR versus current gateway pair; C64, 60 seconds per arm; real local L3 and truth Mock generation',
    arms=details,controls=controls,checks=checks,
    ttft_p99_reduction_pct=improve(gate['raw_wire_ttft_ms']['p99'],base['raw_wire_ttft_ms']['p99']),
    tpot_mean_reduction_pct=improve(gate['all']['tpot_ms']['mean'],base['all']['tpot_ms']['mean']),
    rps_increase_pct=(gate['native_request_rps']/base['native_request_rps']-1)*100,
    reuse_quality=gate['reuse_quality'],main_quality_passed=all(a['status']=='PASS' and a['measurement_integrity'] for a in result['timed']),
    control_quality_passed=all(c['correct']==c['cases'] and c['wrong_reuse']==0 and c['errors']==0 for c in controls),
    semantic_failures=cache['failures'],semantic_timeouts=cache['timeouts'],semantic_skips=cache['skips'],
    warmup_seconds=warm['elapsed_seconds'],ports_free=ended['ports_free'],global_lease_released=True,
    source_files_verified=len(manifest['source_files']),frozen_artifacts_verified=len(manifest['artifacts']))
(R/'comparison.json').write_text(json.dumps(comparison,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
fmt=lambda x:'N/A' if x is None else f'{x:.2f}'
lines=['C64 基线与当前预热网关：各 60 秒实测','',
    '这是本轮新跑的直连轮询基线与网关对照，顺序 A→B；没有拼接历史基线。',
    '原生 AIPerf，C64、各发压 60 秒，逐条独立答案 SHA 校验，保留首轮突发；每组新缓存与原有四条种子。',
    '同一冻结的 50% REPEAT / 50% NEW 题集；真实本地 BGE Embedding、重排与 Qdrant；生成端为 2 快 + 2 慢的真值 Mock。',
    '网关沿用 first_token、每实例 16 并发槽、重排 -t16 -tb16 -np16，以及 85 次独立启动校准。仅将发压并发从 C32 改为 C64。','',
    '指标 | 直连基线 | 当前网关']
for title,get in [('请求数',lambda a:a['requests']),('HTTP/SSE 错误',lambda a:a['errors']),
    ('全请求 TTFT P50 ms',lambda a:a['raw_wire_ttft_ms']['p50']),('全请求 TTFT P95 ms',lambda a:a['raw_wire_ttft_ms']['p95']),
    ('全请求 TTFT P99 ms',lambda a:a['raw_wire_ttft_ms']['p99']),('全请求最大 TTFT ms',lambda a:a['raw_wire_ttft_ms']['max']),
    ('全请求平均 TPOT ms/模拟单位',lambda a:a['all']['tpot_ms']['mean']),('回源平均 TPOT ms/模拟单位',lambda a:a['origin']['tpot_ms']['mean']),
    ('成功 RPS',lambda a:a['native_request_rps'])]:
    lines.append(f'{title} | {fmt(get(base))} | {fmt(get(gate))}')
lines += ['',f"TTFT P99 降低 {comparison['ttft_p99_reduction_pct']:.2f}%；全请求平均 TPOT 降低 {comparison['tpot_mean_reduction_pct']:.2f}%；RPS 增加 {comparison['rps_increase_pct']:.2f}%。",'']
l3=details[1]['l3_ttft_ms'];reuse=gate['reuse_quality']
lines += [f"L3 命中 {l3['n']} 次：平均 {fmt(l3['mean'])} ms，P50 {fmt(l3['p50'])} ms，P95 {fmt(l3['p95'])} ms，P99 {fmt(l3['p99'])} ms，最大 {fmt(l3['max'])} ms。",
    f"实际复用正确 {reuse['correct']}/{reuse['reused']}，错误复用 {reuse['wrong']}，NEW 被复用 {reuse['new_reused']}；REPEAT 正确命中率 {details[1]['repeat_correct_hit_rate']*100:.2f}%。",
    f"L3 依赖失败 {cache['failures']}、超时 {cache['timeouts']}、跳过 {cache['skips']}；启动校准耗时 {warm['elapsed_seconds']:.3f} 秒。",'独立边界检查（36 个现有用例，工作线程上限 64，实际并发不超过用例数；不计入性能窗）：']
for c in controls:lines.append(f"{c['name']}：正确 {c['correct']}/{c['cases']}，错误复用 {c['wrong_reuse']}，错误 {c['errors']}；额外正向改写命中 {c['positive_hits']}/{c['positive_cases']}。")
lines += ['',
    '主测均达到 64 个实际并发；校验完整输入、连续前缀、负载比例、输出正文 SHA、原生与原始 TTFT/TPOT。所有请求和首轮慢样本均保留。',
    f"主测质量/完整性通过：{comparison['main_quality_passed']}；边界检查通过：{comparison['control_quality_passed']}。",
    'TPOT 使用模拟输出单位；全请求平均值包含缓存回放零值，回源口径单独报告。真实生成模型未运行，未连接远端服务器。',
    '单对顺序短窗只代表本次结果，不代表长时间稳定性或服务器验收。复用正确率与命中率分别统计，固定题集零错误不保证所有业务场景正确。',
    f"源码 {len(manifest['source_files'])} 个文件及冻结产物 {len(manifest['artifacts'])} 个哈希核验通过；全部自有进程关闭，测试端口与全局锁释放。",'',
    '边界组沿用 Q32A/Q32B 目录标签；本次工作线程上限为 64，现有 36 个用例均发出。',
    '证据：manifest.json、protocol.json、results.json、comparison.json、runtime-ended.json、runs/*/requests-audited.json、runs/*/aiperf、runs/Q*/controls-results.json。']
(R/'report.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in comparison.items() if k not in ['checks','arms']},ensure_ascii=True))
