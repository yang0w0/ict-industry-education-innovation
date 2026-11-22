import collections
import hashlib
import json
import math
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
def read(path):
    return json.loads(path.read_text(encoding='utf-8'))
def rows(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines()]
def stats(values):
    values = sorted(values)
    if not values:
        return None
    return dict(count=len(values), p50=values[math.ceil(len(values)*.5)-1],
                p99=values[math.ceil(len(values)*.99)-1], max=values[-1])
def inspect(path):
    summary = read(path/'summary.json')
    plan = read(path/'plan.json')
    access = {r['request_id']:r for r in rows(path/'access-requests.jsonl')}
    clients = rows(path/'requests.jsonl')
    before = read(path/'cache-before.json')['semantic_l3']
    after = read(path/'cache-after.json')['semantic_l3']
    groups = {}
    for name, group in [('all', clients), ('initial_32', [r for r in clients if r['index']<32]),
                        ('after_initial_32', [r for r in clients if r['index']>=32])]:
        observed = [access[r['request_id']] for r in group]
        embed = [r.get('semantic_observation',{}).get('embedding',{}) for r in observed]
        phases = {}
        for phase in ['caller_ns','gate_wait_ns','work_ns']:
            phases[phase.removesuffix('_ns')+'_ms'] = stats(
                [e[phase]/1e6 for e in embed if isinstance(e.get(phase),(int,float))])
        groups[name] = dict(ttft_ms=stats([r['ttft_ms'] for r in group if r.get('ttft_ms') is not None]),
                            embedding=phases, embedding_modes=dict(collections.Counter(e.get('mode') for e in embed)))
    return dict(directory=str(path), plan=plan, attempts=summary['attempts'], errors=summary['errors'],
                passed=summary['passed'], rps=summary['success_rps_during_issue'], groups=groups,
                e2e_ms=summary['e2e_ms'], tpot_mock_unit_ms=summary['tpot_mock_unit_ms'],
                lookup_embedding_rpc=after['rpc']['lookup']['embedding']-before['rpc']['lookup']['embedding'],
                profile_embedding_rpc=after['rpc']['background']['embedding']-before['rpc']['background']['embedding'],
                l3=summary['l3_counts'], resource_checks=summary['resource_checks'])

baseline = inspect(Path(sys.argv[1]))
candidate = inspect(Path(sys.argv[2]))
fields = ['duration_seconds','concurrency','mock_sha256','embedding_ms','embedding_service_parallelism',
          'vector_query_ms','model_slots','vector_slots','complete_workflows','mock_replicas',
          'mock_base_latency_ms','mock_tpot_ms','mock_output_work_units','mock_prefix_cache_capacity',
          'unique_seed_per_request','prompt','gomaxprocs','initial_burst_retained','embedding_cold_at_window_start','smoke_prompt','dependency_tcp_backlog']
assert all(baseline['plan'][k]==candidate['plan'][k] for k in fields)
assert all(item['passed'] and item['errors']==0 for item in [baseline,candidate])
result = dict(scope='Sequential local C32 60-second simulations; fixed dependency capacity, cold initial embedding, all MISS; not real-model acceptance',
              matched_fields=fields, baseline=baseline, candidate=candidate)
(root/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
lines=['Embedding 实际输入复用：本地前后对照', '',
       '仅 M8 Embedding 计算身份排除未发送给模型的生成参数；答案、检索过滤、画像身份保留全部七围栏。',
       '画像写入仅刷新同七围栏的向量查询；其他围栏的在途查询继续执行，同围栏保持旧结果失效与重查。',
       '两臂各 60 秒、C32、冷启动首批 32 个请求，同一问题、每请求不同 seed、全部 MISS。',
       '依赖固定为 Embedding 4 路并发/40 ms、向量空结果查询 20 ms、共享模型槽 16、向量槽 32；无竞速。',
       '模拟 HTTP 服务的 TCP listen backlog 在两臂统一设为 64，服务处理并发与延迟保持不变。',
       '以下是顺序执行的本地模拟结果，不是真机性能或任意新问题的提速保证。', '',
       '指标 | 基线 | 优化后']
for label,path in [('Embedding 全部请求 P99 (ms)',('groups','all','embedding','caller_ms','p99')),
                   ('Embedding 初始 32 请求最大 (ms)',('groups','initial_32','embedding','caller_ms','max')),
                   ('Embedding 首批后 P99 (ms)',('groups','after_initial_32','embedding','caller_ms','p99')),
                   ('TTFT P99 (ms)',('groups','all','ttft_ms','p99')),
                   ('TTFT 最大 (ms)',('groups','all','ttft_ms','max')),
                   ('窗口内完成 RPS',('rps',)), ('前台 Embedding RPC',('lookup_embedding_rpc',)),
                   ('后台 Embedding RPC',('profile_embedding_rpc',)),
                   ('请求数',('attempts',)), ('客户端错误',('errors',)),
                   ('L3 依赖错误',('l3','dependency_errors')), ('L3 熔断跳过',('l3','breaker_skips')),
                   ('每次 Stage2 的向量查询 RPC',('l3','query_rpc_per_stage2_run')),
                   ('Mock TPOT P99 (ms/unit)',('tpot_mock_unit_ms','p99'))]:
    def value(arm):
        for key in path:
            arm=arm[key]
        return f'{arm:.4f}' if isinstance(arm,float) else str(arm)
    lines.append(f'{label} | {value(baseline)} | {value(candidate)}')
lines += ['', '向量复用命中时依然查询当前向量库，并保留完整候选和答案校验。',
          '收益适用于计算输入相同、仅生成参数不同的请求；首次出现的不同文本仍需真实 Embedding 推理。',
          '服务器未开机，本轮未部署或进行真机测试。', '',
          '第一次候选短测保留在 20261117-131600-off-40292：11 次依赖错误、192 次熔断跳过，判定未通过。',
          '该轮模拟 HTTP 服务使用默认 backlog=5；修正测试夹具后重新测试两臂，最终结论只引用本次匹配配置。',
          '仅合并 Embedding 的后续候选 20261117-132232-off-51484 无依赖错误，但最大 TTFT 为 991.10 ms；无关画像写入触发 1.72 倍查询重试。该版本未作为最终结果，源码与二进制另存 embedding-only。',
          '原始逐请求、配置、二进制 SHA、构建源码及资源收尾见对应 minute-tests 子目录与 build-receipt.json。',
          '标准功能回归结果见 functional/status.json 和 functional/run-all.log。']
(root/'result.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
for arm in [baseline,candidate]:
    print(json.dumps({k:arm[k] for k in ['directory','attempts','errors','rps','groups','lookup_embedding_rpc','profile_embedding_rpc','l3']},ensure_ascii=False))
