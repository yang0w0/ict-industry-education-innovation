"""Audit the C256 pair without changing the tested configuration or workload."""
import json
import math
from pathlib import Path
import runpy
import socket
import statistics

R=Path(__file__).resolve().parent
OUT=R.parents[1]/'routecache-capacity-20261117'
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def stats(values):
    values=sorted(values)
    if not values:return dict(n=0,mean=None,p50=None,p95=None,p99=None,max=None)
    n=len(values)
    return dict(n=n,mean=statistics.mean(values),p50=values[math.ceil(.5*n)-1],
        p95=values[math.ceil(.95*n)-1],p99=values[math.ceil(.99*n)-1],max=values[-1])

result=read(R/'results.json');ended=read(R/'runtime-ended.json');manifest=read(R/'manifest.json')
assert result['complete'] and ended['complete'] and ended['global_lease_released']
runpy.run_path(str(R/'campaign.py'))['verify'](manifest)
assert not (R.parents[1]/'routecache-performance-runtime.lock.json').exists()
for port in ended['ports_free']:
    with socket.socket() as sock:sock.bind(('127.0.0.1',port))
cfg=read(R/'configs/C256B.json')
assert cfg==read(OUT/'validation-config-c256.json')
assert cfg['routing']['max_concurrency_per_instance']==16 and cfg['rate_limit']['global_burst']==256
details=[]
for arm in result['timed']:
    p=R/'runs'/arm['name'];receipt=read(p/'receipt.json')
    assert arm['concurrency']==256 and arm['audit']['peak_client_inflight']==256 and arm['measurement_integrity']
    assert receipt['state']=='complete' and receipt['export_complete']
    assert receipt['post_client_origin_inflight']==[0,0,0,0]
    assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
    rows=read(p/'requests-audited.json')
    hits=[r for r in rows if r['cached'] and r['cache_layer']=='L3']
    item={k:arm[k] for k in ['name','concurrency','requests','successes','errors','status','native_request_rps',
        'success_rps_native_benchmark','raw_wire_ttft_ms','all','origin','stage_times','reuse_quality',
        'gateway_observed_fields','cache_paths','resources','sampled_system_cpu_percent','audit','timings']}
    item['l3_ttft_ms']=stats([r['raw_ttft_ms'] for r in hits if r['success']])
    item['all_answers_correct']=sum(r['success'] and r['truth_correct'] for r in rows)
    item['repeat_correct_hit_rate']=arm['reuse_quality']['repeat_correct_hits']/arm['cohort_counts']['REPEAT']
    samples=[json.loads(line) for line in (p/'telemetry.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    item['sampled_backend_peak_inflight']=[max(s['nodes'][i]['inflight'] for s in samples) for i in range(4)]
    if arm['mode']=='dynamic':
        assert max(item['sampled_backend_peak_inflight'])<=16
        warm=read(p/'reranker-startup-warmup.json')
        assert warm['ready'] and warm['requests']==85 and warm['cache_writes']==0
        item['semantic']=read(p/'cache-after.json')['body']['semantic_l3']
        item['ratelimit_after']=arm['ratelimit_after']
    details.append(item)
controls=[]
for arm in manifest['quality_arms']:
    p=R/'runs'/arm['name'];rows=read(p/'controls-results.json')
    assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
    controls.append(dict(name=arm['name'],cases=len(rows),correct=sum(r['correct'] for r in rows),
        wrong_reuse=sum(r.get('cached',False) and not r['correct'] for r in rows),errors=sum('error' in r for r in rows)))
base,gate=result['timed']
comparison=dict(scope='Fresh sequential C256 direct-RR/gateway pair; 60s each; real local CUDA L3 and unchanged truth Mock generation',
    selected_configuration=dict(per_instance_execution_cap=16,instances=4,aggregate_execution_cap=64,
        ingress_budget=256,short_waiting=256,long_waiting=64,max_wait_ms=60000),details=details,controls=controls,
    success_rps_change_pct=(gate['success_rps_native_benchmark']/base['success_rps_native_benchmark']-1)*100,
    ttft_p99_change_pct=(gate['raw_wire_ttft_ms']['p99']/base['raw_wire_ttft_ms']['p99']-1)*100,
    mean_tpot_change_pct=(gate['all']['tpot_ms']['mean']/base['all']['tpot_ms']['mean']-1)*100,
    main_quality_passed=all(a['errors']==0 and a['all_answers_correct']==a['requests'] and a['reuse_quality']['wrong']==0 and a['reuse_quality']['new_reused']==0 for a in details),
    control_quality_passed=all(c['correct']==c['cases'] and c['errors']==0 and c['wrong_reuse']==0 for c in controls),
    validation=dict(source_files_verified=len(manifest['source_files']),frozen_artifacts_verified=len(manifest['artifacts']),
        runtime_closed=True,global_lease_released=True,ports_free=ended['ports_free']),
    limits='One sequential short-test pair; not real-generation-model capacity or statistical acceptance. Successful latency percentiles must be read with error counts. No test above256.')
save(R/'comparison.json',comparison)
lines=['RouteCache C256 / 每实例16槽 对照短测','',
    '基线、网关分别派发60秒并完整排空。实际峰值并发均为256，起始突发未删除。',
    '生成仍使用独立真值Mock；L3使用真实本地CUDA BGE与Qdrant。没有连接或部署真实模型服务器。',
    '网关配置保持选用版本：每实例16槽，4实例合计64；入口预算256；短/长等待256/64；最长等待60秒。','',
    '| 指标 | 直连基线 | 网关 |','| --- | ---: | ---: |',
    f"| 请求数 | {base['requests']} | {gate['requests']} |",
    f"| HTTP/SSE错误 | {base['errors']} | {gate['errors']} |",
    f"| 成功请求/秒 | {base['success_rps_native_benchmark']:.2f} | {gate['success_rps_native_benchmark']:.2f} |",
    f"| 首字平均(ms) | {base['raw_wire_ttft_ms']['mean']:.2f} | {gate['raw_wire_ttft_ms']['mean']:.2f} |",
    f"| 首字P99(ms) | {base['raw_wire_ttft_ms']['p99']:.2f} | {gate['raw_wire_ttft_ms']['p99']:.2f} |",
    f"| 全量平均TPOT(ms) | {base['all']['tpot_ms']['mean']:.2f} | {gate['all']['tpot_ms']['mean']:.2f} |",
    f"| 回源平均TPOT(ms) | {base['origin']['tpot_ms']['mean']:.2f} | {gate['origin']['tpot_ms']['mean']:.2f} |",'',
    f"相对基线：成功吞吐{comparison['success_rps_change_pct']:+.2f}%；首字P99{comparison['ttft_p99_change_pct']:+.2f}%；全量平均TPOT{comparison['mean_tpot_change_pct']:+.2f}%。",
    f"L3复用正确：{gate['reuse_quality']['l3_correct']}/{gate['reuse_quality']['l3_reused']}；错误复用{gate['reuse_quality']['wrong']}；NEW复用{gate['reuse_quality']['new_reused']}。",
    'L3命中首字耗时(ms)：'+json.dumps(details[1]['l3_ttft_ms'],ensure_ascii=False),
    f"回源前耗时P99：{gate['gateway_observed_fields']['upstream_attempt_dispatch_elapsed_ns']['p99']/1e9:.3f}秒（包含语义查询、选点与网关排队）；网关观测的上游首字P99：{gate['gateway_observed_fields']['upstream_first_visible_ttft_ms']['p99']:.2f}ms。",
    '首字尾延迟主要发生在回源前。每实例16槽、合计64个执行槽使256并发中的请求在网关等待；不能把零错误或吞吐增加当作首字性能达标。各阶段分位数未相加。',
    '边界控制：'+json.dumps(controls,ensure_ascii=False),
    '网关侧后端采样峰值：'+json.dumps(details[1]['sampled_backend_peak_inflight']),
    '全量TPOT含缓存回放零值；回源TPOT另列，单位仍是Mock输出工作单位。',
    '当前配置下的排队与阶段耗时、复用/NEW核验、资源采样、原始审计均保留在comparison.json与runs中。',
    '仅一次本地短测，未证明真实大模型表现；本轮没有扩展并发、执行槽或修改代码。',
    '自有进程、端口和全局压测租约均已释放。','']
(R/'report.txt').write_text('\n'.join(lines),encoding='utf-8')
(OUT/'report.txt').write_text('\n'.join(lines),encoding='utf-8')
delivery=read(OUT/'delivery.json')
delivery.update(campaign=str(R),comparison=str(R/'comparison.json'),performance_validation=str(R/'comparison.json'),
    status='c256_short_test_complete',profile_scope='Selected per-instance16 profile, maximum test concurrency256; local Mock only; see current report for measured results')
save(OUT/'delivery.json',delivery)
print(json.dumps({k:v for k,v in comparison.items() if k!='details'},ensure_ascii=False),flush=True)
