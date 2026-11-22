"""Audit a frozen capacity campaign; distinguish measured concurrency from configured limits."""
import hashlib
import json
from pathlib import Path
import runpy
import socket

R=Path(__file__).resolve().parent
OUT=R.parents[1]/'routecache-capacity-20261117'
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
save=lambda p,v:p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
result=read(R/'results.json')
ended=read(R/'runtime-ended.json')
manifest=read(R/'manifest.json')
assert result['complete'] and ended['complete'] and ended['global_lease_released']
runpy.run_path(str(R/'campaign.py'))['verify'](manifest)
assert not (R.parents[1]/'routecache-performance-runtime.lock.json').exists()
for port in ended['ports_free']:
    with socket.socket() as sock: sock.bind(('127.0.0.1',port))

details=[]
for a in result['timed']:
    p=R/'runs'/a['name']
    receipt=read(p/'receipt.json')
    assert a['measurement_integrity'] and a['audit']['peak_client_inflight']==a['concurrency']
    assert receipt['state']=='complete' and receipt['export_complete']
    assert receipt['post_client_origin_inflight']==[0,0,0,0]
    assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
    item={key:a[key] for key in ['name','concurrency','requests','successes','errors','status','raw_wire_ttft_ms',
        'success_rps','success_rps_native_benchmark','native_request_rps','origin','reuse_quality','stage_times',
        'cache_paths','resources','sampled_system_cpu_percent','timings','audit']}
    if a['mode']=='dynamic':
        warm=read(p/'reranker-startup-warmup.json')
        assert warm['ready'] and warm['requests']==85 and warm['cache_writes']==0
        item['semantic']=read(p/'cache-after.json')['body']['semantic_l3']
        item['instances_after']=read(p/'instances-after.json')['body']
    details.append(item)
controls=[]
for a in manifest['quality_arms']:
    p=R/'runs'/a['name']
    rows=read(p/'controls-results.json')
    assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
    controls.append(dict(name=a['name'],cases=len(rows),correct=sum(r['correct'] for r in rows),
        wrong_reuse=sum(r.get('cached',False) and not r['correct'] for r in rows),errors=sum('error' in r for r in rows)))

base,gate,large=result['timed']
comparison=dict(scope='Local truth Mock generation + real CUDA L3; C256 fresh direct/gateway pair and standalone C1024 gateway; 60s each',
    details=details,controls=controls,
    c256_ttft_p99_reduction_pct=(1-gate['raw_wire_ttft_ms']['p99']/base['raw_wire_ttft_ms']['p99'])*100,
    c256_success_rps_increase_pct=(gate['success_rps_native_benchmark']/base['success_rps_native_benchmark']-1)*100,
    c256_mean_tpot_reduction_pct=(1-gate['all']['tpot_ms']['mean']/base['all']['tpot_ms']['mean'])*100,
    validation=dict(source_files=len(manifest['source_files']),frozen_artifacts=len(manifest['artifacts']),
        runtime_closed=ended['complete'],lease_released=ended['global_lease_released'],ports_free=ended['ports_free'],
        standard_regression=read(OUT/'standard-regression/status.json'),race='Unavailable in current compiler environment; run-all fell back to normal tests'),
    limits='No real-generation-model or server claim; C1024 has no same-round direct baseline; 5120 queue capacity and 8192 ingress budget are configuration limits, not tested end-to-end capacities')
save(R/'comparison.json',comparison)
lines=['RouteCache 高并发改进与短测','',
    '代码：合并容量释放后连续原子补槽，首次失败即停；新入队不烧老请求复检次数；修复取消时死锁、回队与引用保留。',
    '配置：first_token；每后端执行上限64；短/长等待队列4096/1024；最多等待60秒；入口burst/并发预算8192；自适应控制未开启。',
    '环境：生成服务仍是独立真值Mock，L3为真实本地CUDA BGE与Qdrant；没有连接或部署关机服务器。',
    '每组60秒派发，完整保留首轮突发与排空。C256有同轮直连基线；C1024仅测网关扩容。','',
    '| 组别 | 实际峰值并发 | 成功/总数 | 错误率 | 成功RPS | TTFT P99(ms) | L3正确复用 |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
for a in result['timed']:
    reuse=a['reuse_quality']
    lines.append(f"| {a['name']} | {a['audit']['peak_client_inflight']} | {a['successes']}/{a['requests']} | {100*a['errors']/a['requests']:.2f}% | {a['success_rps_native_benchmark']:.2f} | {a['raw_wire_ttft_ms']['p99']:.2f} | {reuse['l3_correct']}/{reuse['l3_reused']} |")
lines += ['',f"C256 相对基线：成功吞吐 {comparison['c256_success_rps_increase_pct']:+.2f}%；TTFT P99 降低 {comparison['c256_ttft_p99_reduction_pct']:.2f}%；全量平均TPOT降低 {comparison['c256_mean_tpot_reduction_pct']:.2f}%。",
    'TPOT含缓存回放零值；原始origin指标另存comparison.json，不将缓存收益当作后端算力提升。',
    '高并发会增加等待时间，接得住不等于能同时高速生成；模型服务的真实吞吐仍受算力、KV容量和副本数限制。',
    '4096并发只通过调度器原子容量测试；5120等待位与8192入口预算是配置上限，不能声称已通过相应规模的HTTP实测。',
    '复用正确性门槛、语义验证链、原始真值集、后端参数、L3服务槽数均未降低。',
    '验证：Go全量构建/单测、结构检查、标准run-all全部通过；当前环境不支持-race，已明确降级为普通测试。',
    '边界控制：'+json.dumps(controls,ensure_ascii=False),
    '证据已封存，进程退出、端口释放、全局测试租约释放均已核验。','']
(R/'report.txt').write_text('\n'.join(lines),encoding='utf-8')
(OUT/'report.txt').write_text('\n'.join(lines),encoding='utf-8')
save(OUT/'delivery.json',dict(build_receipt=str(OUT/'build-receipt.json'),overlay=str(OUT/'capacity-overlay.json'),
    campaign=str(R),report=str(R/'report.txt'),comparison=str(R/'comparison.json'),server_deployed=False,
    previous_binary=str(R.parents[1]/'routecache-upstream-first-token-20261117/gateway.exe'),
    configuration_note='Merge overlay into matching environment config; endpoints, keys and L3 correctness gates unchanged; per-node64 must be validated for actual model before server rollout'))
print(json.dumps({k:v for k,v in comparison.items() if k not in ['details']},ensure_ascii=False),flush=True)
