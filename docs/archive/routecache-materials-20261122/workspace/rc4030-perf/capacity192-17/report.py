import copy
import json
from pathlib import Path
import runpy
import shutil
import socket

R=Path(__file__).resolve().parent
OUT=R.parents[1]/'routecache-capacity-20261117'
PREVIOUS=R.parent/'capacity17'
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
save=lambda p,v:p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
result=read(R/'results.json');ended=read(R/'runtime-ended.json');manifest=read(R/'manifest.json')
assert result['complete'] and ended['complete'] and ended['global_lease_released']
runpy.run_path(str(R/'campaign.py'))['verify'](manifest)
assert not (R.parents[1]/'routecache-performance-runtime.lock.json').exists()
for port in ended['ports_free']:
    with socket.socket() as sock:sock.bind(('127.0.0.1',port))
prior=read(PREVIOUS/'runs/C1024B/analysis.json')
original_cfg=read(PREVIOUS/'configs/C1024B.json')
expected=copy.deepcopy(original_cfg)
expected['routing']['max_concurrency_per_instance']=192
assert read(R/'configs/C1024B.json')==expected
assert read(R/'configs/C4096B.json')==expected
assert manifest['source_files']==read(PREVIOUS/'manifest.json')['source_files']
details=[]
for arm in result['timed']:
    p=R/'runs'/arm['name'];receipt=read(p/'receipt.json')
    assert arm['measurement_integrity'] and arm['audit']['peak_client_inflight']==arm['concurrency']
    assert arm['errors']==0 and arm['successes']==arm['requests']
    assert arm['reuse_quality']['wrong']==0 and arm['reuse_quality']['new_reused']==0
    assert receipt['state']=='complete' and receipt['export_complete']
    assert receipt['post_client_origin_inflight']==[0,0,0,0]
    assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
    warm=read(p/'reranker-startup-warmup.json')
    assert warm['ready'] and warm['requests']==85 and warm['cache_writes']==0
    samples=[json.loads(line) for line in (p/'telemetry.jsonl').read_text().splitlines() if line.strip()]
    peaks=[max(s['nodes'][i]['inflight'] for s in samples) for i in range(4)]
    assert all(v<=192 for v in peaks)
    item={k:arm[k] for k in ['name','concurrency','requests','successes','errors','status','native_request_rps',
        'success_rps_native_benchmark','raw_wire_ttft_ms','all','origin','stage_times','reuse_quality',
        'cache_paths','resources','sampled_system_cpu_percent','audit','timings']}
    item['sampled_backend_peak_inflight']=peaks
    item['semantic']=read(p/'cache-after.json')['body']['semantic_l3']
    details.append(item)
controls=[]
for arm in manifest['quality_arms']:
    p=R/'runs'/arm['name'];rows=read(p/'controls-results.json')
    assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
    item=dict(name=arm['name'],cases=len(rows),correct=sum(r['correct'] for r in rows),
        wrong_reuse=sum(r.get('cached',False) and not r['correct'] for r in rows),errors=sum('error' in r for r in rows))
    assert item['correct']==item['cases'] and item['errors']==0 and item['wrong_reuse']==0
    controls.append(item)
small,large=result['timed']
comparison=dict(scope='Sequential same-code/same-workload configuration exploration: per-node64 to192 at C1024, then C4096 standalone; not a direct baseline or real-model test',
    configuration_only_difference='routing.max_concurrency_per_instance:64->192',details=details,controls=controls,
    c1024_success_rps_before=prior['success_rps_native_benchmark'],c1024_success_rps_after=small['success_rps_native_benchmark'],
    c1024_success_rps_increase_pct=(small['success_rps_native_benchmark']/prior['success_rps_native_benchmark']-1)*100,
    c1024_ttft_p99_before_ms=prior['raw_wire_ttft_ms']['p99'],c1024_ttft_p99_after_ms=small['raw_wire_ttft_ms']['p99'],
    c1024_ttft_p99_reduction_pct=(1-small['raw_wire_ttft_ms']['p99']/prior['raw_wire_ttft_ms']['p99'])*100,
    validation=dict(source_files=len(manifest['source_files']),frozen_artifacts=len(manifest['artifacts']),
        standard_regression=read(OUT/'standard-regression/status.json'),runtime_closed=True,ports_free=ended['ports_free'],
        lease_released=True,race='Unavailable in current compiler environment; standard suite used normal tests'),
    deployment=dict(server_deployed=False,profile_scope='192 is tested only against the unchanged local truth Mock with max_inflight200 per node; validate actual model capacity before applying',
        backend_independent_changes='Queue refill, retry pacing, cancellation and reservation correctness',
        waiting_capacity=5120,entry_budget=8192,observed_http_concurrency=large['audit']['peak_client_inflight']))
save(R/'comparison.json',comparison)
lines=['RouteCache 高并发改进交付','',
    '代码修复不绑定后端模型：合并释放后连续原子补槽，首次失败即停；新入队不消耗旧请求复检次数；修复取消时死锁、失败后回队与取消引用保留。',
    '选用本地大并发配置：每后端192条执行槽（4节点共768），短/长等待4096/1024，最多等待60秒，入口预算8192。',
    '192仅针对本轮原有max_inflight=200的Mock验证；实际模型必须按真实可执行容量设置，不能把此数字直接当作任意模型的安全容量。',
    '生成后端参数、独立真值数据、L3真实CUDA模型、门槛、16个共享模型槽、4个缓存种子、85次服务预热均未变。','',
    '| 组别 | 实测峰值并发 | 成功/总数 | 成功RPS | TTFT P99 | 错误率 | L3正确复用 |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
for a in [prior,*result['timed']]:
    cap=64 if a is prior else 192
    reuse=a['reuse_quality']
    lines.append(f"| C{a['concurrency']} / 每节点{cap} | {a['audit']['peak_client_inflight']} | {a['successes']}/{a['requests']} | {a['success_rps_native_benchmark']:.2f} | {a['raw_wire_ttft_ms']['p99']/1000:.2f}秒 | {100*a['errors']/a['requests']:.2f}% | {reuse['l3_correct']}/{reuse['l3_reused']} |")
lines += ['',f"C1024配置探索：吞吐提升{comparison['c1024_success_rps_increase_pct']:.2f}%，TTFT P99降低{comparison['c1024_ttft_p99_reduction_pct']:.2f}%。",
    '各组派发60秒并完整排空；保留起始突发。两次C1024只有每节点执行上限不同，属于连续短测探索，未做重复轮次置信区间。C4096没有同轮直连基线。',
    'C4096已经通过完整HTTP链路测试；5120等待位和8192入口预算仍是配置上限，未声称这两个数已通过同规模端到端测试。',
    '大量请求仍需排队，真实生成吞吐受后端算力/KV容量/副本数约束；不能承诺任何模型在4096并发下都有相同速度。',
    '复用正确率仅指本次独立真值样本，错误复用与NEW复用均为0；另有36项边界控制全部通过。',
    '验证：全量Go构建/单测、结构检查、go vet、标准run-all全部通过。4096并发原子预留测试无超卖与泄漏。环境不支持-race，已明确降级为普通测试。',
    '所有自有进程已退出，相关端口与全局测试租约均已释放。服务器未部署。','',
    '保留：旧二进制、64槽配置与第一轮C256直连对照在原目录中；没有重写历史原始数据。','']
(R/'report.txt').write_text('\n'.join(lines),encoding='utf-8')
(OUT/'report.txt').write_text('\n'.join(lines),encoding='utf-8')
shutil.copyfile(OUT/'capacity192-overlay.json',OUT/'selected-capacity-overlay.json')
save(OUT/'delivery.json',dict(build_receipt=str(OUT/'build-receipt.json'),selected_overlay=str(OUT/'selected-capacity-overlay.json'),
    campaign=str(R),report=str(OUT/'report.txt'),comparison=str(R/'comparison.json'),server_deployed=False,
    previous_profile=str(OUT/'capacity-overlay.json'),previous_binary=str(R.parents[1]/'routecache-upstream-first-token-20261117/gateway.exe'),
    profile_scope=comparison['deployment']['profile_scope']))
print(json.dumps({k:v for k,v in comparison.items() if k!='details'},ensure_ascii=False),flush=True)
