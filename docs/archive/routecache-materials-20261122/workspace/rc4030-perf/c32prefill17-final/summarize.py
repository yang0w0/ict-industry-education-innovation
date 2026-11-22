"""Summarize the routing comparison without changing the frozen workload."""
import collections
import json
import runpy
from pathlib import Path

R = Path(__file__).resolve().parent
read = lambda p: json.loads(p.read_text(encoding='utf-8'))
result = read(R/'results.json')
ended = read(R/'runtime-ended.json')
assert result['complete'] and ended['complete'] and ended['global_lease_released']
campaign = runpy.run_path(str(R/'campaign.py'))
campaign['verify'](read(R/'manifest.json'))
old, new = result['timed']
assert all(a['measurement_integrity'] and a['status'] == 'PASS' for a in (old, new))
old_config = read(R/'configs/C32A.json')
new_config = read(R/'configs/C32B.json')
assert old_config['routing']['strategy'] == 'weighted_cost'
assert new_config['routing']['strategy'] == 'first_token'
new_config['routing']['strategy'] = 'weighted_cost'
assert new_config['routing']['max_concurrency_per_instance'] == 16
new_config['routing']['max_concurrency_per_instance'] = old_config['routing']['max_concurrency_per_instance']
assert old_config == new_config

checks = []
for arm in result['timed'] + result['controls']:
    rows = read(R/'runs'/arm['name']/'closures.json')
    assert all('exit_code' in r and not r.get('cleanup_error') for r in rows)
    checks.append(dict(arm=arm['name'],closed_processes=len(rows)))

def inspect(a):
    folder = R/'runs'/a['name']
    counts = collections.Counter()
    for line in (folder/'gateway.log').open(encoding='utf-8'):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get('msg') == 'request' and row.get('backend_id'):
            counts[row.get('route_strategy', 'unknown')] += 1
    stages = a['stage_times']
    slow = sum(a['origin_backend_counts'].get(k, 0) for k in ['mock-3', 'mock-4'])
    origin = sum(a['origin_backend_counts'].values())
    return dict(name=a['name'],requests=a['requests'],errors=a['errors'],
        prefill=stages['prefill_wall_ms'],queue=stages['queue_wall_ms'],
        ttft=a['raw_wire_ttft_ms'],tpot=a['all']['tpot_ms'],origin_tpot=a['origin']['tpot_ms'],
        rps=a['native_request_rps'],origin_requests=origin,slow_origin_requests=slow,
        slow_origin_share=slow/origin,backend_counts=a['origin_backend_counts'],
        strategies_including_four_primes=dict(counts),reuse=a['reuse_quality'],
        repeat_hit_rate=a['reuse_quality']['repeat_correct_hits']/a['cohort_counts']['REPEAT'])

controls = []
for arm in result['controls']:
    rows = read(R/'runs'/arm['name']/'controls-results.json')
    controls.append(dict(arm=arm['name'],cases=len(rows),correct=sum(r['correct'] for r in rows),
        wrong_reuse=sum(r['cached'] and not r['correct'] for r in rows),
        positive_hits=sum(r['cached'] for r in rows if r['kind']=='positive'),
        positive_cases=sum(r['kind']=='positive' for r in rows)))

b, c = inspect(old), inspect(new)
comparison = dict(before=b,after=c,controls=controls,checks=checks,
    config_changes={'routing.strategy':['weighted_cost','first_token'],'routing.max_concurrency_per_instance':[0,16]},
    same_binary=True,source_hashes_unchanged=True,seconds_each=60,concurrency=32,
    prefill_mean_reduction_pct=(1-c['prefill']['mean']/b['prefill']['mean'])*100,
    ttft_p99_reduction_pct=(1-c['ttft']['p99']/b['ttft']['p99'])*100,
    tpot_mean_reduction_pct=(1-c['tpot']['mean']/b['tpot']['mean'])*100,
    rps_change_pct=(c['rps']/b['rps']-1)*100,
    limits='Single local sequential pair; real L3, independently specified truth Mock generation; no real-model or server acceptance')
(R/'comparison.json').write_text(json.dumps(comparison,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
lines = ['上游等待优化：旧策略与首字优先＋冷节点采样 C32 对照', '',
    '各发压 60 秒；同一二进制、同一冻结题集、50% 语义改写 / 50% NEW，4 条种子预热，独立新缓存，保留首轮突发。',
    '配置变化：routing.strategy 从 weighted_cost 改为 first_token；max_concurrency_per_instance 从 0（不限）改为 16。',
    '根据实际观测首字延迟动态选点，接近同速时优先空闲节点；单节点最多 16 个在途请求，达到上限自动选其它健康节点。',
    '本版补齐空闲未知节点的单次真实采样，首字平局带内优先有实测数据的节点；基线 weighted_cost 行为保持。',
    'Mock 两个快节点预填充 120 ms、两个慢节点 260 ms，参数保持原值。真实本地 Embedding/重排 + Qdrant；生成端为真值 Mock。',
    '', '指标 | 旧策略 | 首字优先']
for name, key in [
    ('请求数',lambda a:a['requests']),('错误数',lambda a:a['errors']),
    ('回源预填充平均 ms',lambda a:a['prefill']['mean']),
    ('回源预填充 P99 ms',lambda a:a['prefill']['p99']),
    ('TTFT P99 ms',lambda a:a['ttft']['p99']),('TTFT 最大 ms',lambda a:a['ttft']['max']),
    ('全请求 TPOT 平均 ms/模拟单位',lambda a:a['tpot']['mean']),
    ('回源 TPOT 平均 ms/模拟单位',lambda a:a['origin_tpot']['mean']),
    ('成功 RPS',lambda a:a['rps']),('慢节点占回源比例 %',lambda a:a['slow_origin_share']*100),
    ('上游排队最大 ms',lambda a:a['queue']['max']),
    ('L3 复用次数',lambda a:a['reuse']['l3_reused']),('错误复用数',lambda a:a['reuse']['wrong']),
    ('NEW 被复用数',lambda a:a['reuse']['new_reused']),
    ('REPEAT 正确命中率 %',lambda a:a['repeat_hit_rate']*100),
]:
    lines.append(f'{name} | {key(b):.2f} | {key(c):.2f}')
lines += ['', f"回源平均预填充降低 {comparison['prefill_mean_reduction_pct']:.2f}%；TTFT P99 降低 {comparison['ttft_p99_reduction_pct']:.2f}%；平均 TPOT 降低 {comparison['tpot_mean_reduction_pct']:.2f}%；吞吐变化 {comparison['rps_change_pct']:+.2f}%。"]
for a in (b,c):
    lines.append(f"{a['name']}：复用正确 {a['reuse']['correct']}/{a['reuse']['reused']}；节点分配 {a['backend_counts']}。")
for a in controls:
    lines.append(f"{a['arm']} 独立边界题：答案正确 {a['correct']}/{a['cases']}，错误复用 {a['wrong_reuse']}；额外正向改写命中 {a['positive_hits']}/{a['positive_cases']}。")
lines += ['', '这是通过选点降低实际经历的预填充等待，单台模型的预填充运算速度未被改变。服务器未连接，真实 Qwen 推理引擎尚未调优或验证。',
    '全请求 TPOT 包含缓存回放零值，所有输出单位均为模拟单位；单对顺序短窗不证明跨轮稳定性。',
    '冻结源码与输入哈希复核通过，测试进程已关闭，端口与测试锁已释放。',
    '原始证据见 manifest.json、protocol.json、results.json、runs/*/analysis.json、runs/*/requests-audited.json、runs/Q32*/controls-results.json。']
(R/'report.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(comparison,ensure_ascii=False,indent=2))
