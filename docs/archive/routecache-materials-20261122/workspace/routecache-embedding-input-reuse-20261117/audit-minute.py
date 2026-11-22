"""Audit one completed local probe, without starting services or traffic."""
import collections
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys

root=Path(sys.argv[1]).resolve()
def read(name):return json.loads((root/name).read_text(encoding='utf-8'))
def save(name,value):(root/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def lines(name):return [json.loads(s) for s in (root/name).read_text(encoding='utf-8').splitlines() if s.startswith('{')]
def percentile(values,p):return sorted(values)[math.ceil(len(values)*p)-1] if values else None

rows=lines('requests.jsonl');smoke=read('smoke.json');plan=read('plan.json')
access=[r for r in lines('gateway.log') if r.get('msg')=='request' and r.get('request_id') and r['request_id']!=smoke.get('request_id')]
cache=read('cache-after.json');before=read('cache-before.json')
semantic=cache['semantic_l3'];semantic_before=before['semantic_l3']
instances=read('instances-after.json')['instances'];cleanup=read('cleanup.json');drain=read('drain.json')
summary=read('summary.json')
if not (root/'summary.initial.json').exists():shutil.copy2(root/'summary.json',root/'summary.initial.json')
shutil.copy2(Path(__file__),root/'audit_minute.executed.py')

def counter(key):return dict(collections.Counter(str(r.get(key)) for r in access))
by_id={r['request_id']:r for r in access}
known_ids=[r['request_id'] for r in rows if r.get('request_id')]
known_unique=len(set(known_ids))==len(known_ids)
logs_unique=len(by_id)==len(access)
known_found=all(i in by_id for i in known_ids)
unknown=[r for r in rows if not r.get('request_id')]
unmatched=[r for r in access if r['request_id'] not in set(known_ids)]
count_match=len(access)==len(rows)
accounting={'attempts':len(rows),'terminal_access_records':len(access),'count_match':count_match,
            'known_response_ids_unique':known_unique,'terminal_ids_unique':logs_unique,'all_known_response_ids_found':known_found,
            'attempts_without_response_id':len(unknown),'unmatched_terminal_records':len(unmatched),
            'all_attempts_individually_linked':not unknown and count_match and known_unique and logs_unique and known_found,
            'note':'Missing response IDs are only count-reconciled; no guessed per-request identity.'}
save('request-accounting.json',accounting)
(root/'access-requests.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in access),encoding='utf-8')
(root/'request-access-links.jsonl').write_text(''.join(json.dumps({'index':r['index'],'request_id':r.get('request_id'),
    'terminal_record_found':r.get('request_id') in by_id},ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')

idle=all(r.get('reserved')==0 and all(r['signals'].get(k,0)==0 for k in ['inflight','active_decode','tokens_inflight','inflight_output_tokens']) for r in instances)
slots=semantic['slot_observation']['classes']
slot_idle=all(r['active']==0 and r['hold_started']==r['hold_finished'] for r in slots)
memo_idle=all(r.get('flights',0)==0 and r.get('waiters',0)==0 for r in semantic.get('computation_memo',{}).values())
events=[];missing_intervals=0
for r in access:
    if not r.get('semantic_tail_race_started'):continue
    keys=['handler_enter_unix_ns','semantic_overlap_do_start_elapsed_ns','semantic_overlap_work_released_elapsed_ns']
    if not all(isinstance(r.get(k),(int,float)) for k in keys):missing_intervals+=1;continue
    start=r[keys[0]]+r[keys[1]];end=r[keys[0]]+r[keys[2]]
    if end<start:missing_intervals+=1;continue
    events.extend([(start,1),(end,-1)])
active=peak=0
for _,delta in sorted(events):active+=delta;peak=max(peak,active)
resources={'instances_idle':idle,'observed_dependency_slots_idle':slot_idle,'computation_flights_waiters_idle':memo_idle,
           'exact_flights':cache['in_flight'],'observed_race_do_peak':peak,'observed_race_do_active_at_end':active,
           'race_intervals_missing':missing_intervals,'owned_processes_exited':cleanup['owned_processes_exited'],
           'dependency_active_at_stop':cleanup['dependency_active_at_stop'],'post_window_stable_idle':drain['observed_stable_idle'],
           'gateway_hash_unchanged':cleanup['gateway_hash_unchanged'],
           'race_note':'Do intervals are observable upstream work, not a direct internal global-permit gauge.'}
resources_ok=idle and slot_idle and memo_idle and cache['in_flight']==0 and active==0 and missing_intervals==0 and cleanup['owned_processes_exited'] and cleanup['dependency_active_at_stop']==0 and cleanup['gateway_hash_unchanged'] and drain['observed_stable_idle']
limit=plan['tail_race']['max_concurrent'] if plan['tail_race']['enabled'] else 0
resources_ok=resources_ok and peak<=limit

def delta(section,key):return semantic.get(section,{}).get(key,0)-semantic_before.get(section,{}).get(key,0)
reasons=counter('semantic_reason')
waited=[r for r in access if r.get('semantic_tail_race_waited') is True]
wait_ms=[r['semantic_tail_race_wait_ns']/1e6 for r in waited if isinstance(r.get('semantic_tail_race_wait_ns'),(int,float))]
wait_stats={'count':len(waited),'observed_duration_count':len(wait_ms),'p50_ms':percentile(wait_ms,.50),
            'p95_ms':percentile(wait_ms,.95),'p99_ms':percentile(wait_ms,.99),'max_ms':max(wait_ms) if wait_ms else None,
            'note':'Counts the waited flag, including requests whose final dispatch is lookup_complete.'}
query_rpc=semantic['rpc']['lookup']['vector_search']-semantic_before['rpc']['lookup']['vector_search']
stage2=delta('stage','stage2_runs')
dependency_before=read('dependency-before.json')
dependency_total=summary['dependency_counts']
dependency_delta={k:v-dependency_before.get(k,0) for k,v in dependency_total.items() if k!='active'}
l3_counts={'scope':'cache counter deltas after smoke through post-window drain; access reasons exclude smoke',
           'lookups':semantic['lookups']-semantic_before['lookups'],'stage2_runs':stage2,
           'vector_rpc_attempts':query_rpc,'query_rpc_per_stage2_run':query_rpc/stage2 if stage2 else None,
           'dependency_http_query_received':dependency_delta.get('/collections/l3/points/query',0),
           'profile_stores':semantic['stores']-semantic_before['stores'],
           'profile_dropped':semantic['dropped_profiles']-semantic_before['dropped_profiles'],
           'breaker_skips':delta('skips','breaker_open'),'dependency_errors':reasons.get('dependency_error',0),
           'timeouts':reasons.get('timeout',0),'admission_rejected':reasons.get('stage2_admission_rejected',0),
           'peer_closed':dependency_delta.get('peer_closed',0),
           'lookup_rerank_rpc':semantic['rpc']['lookup']['rerank']-semantic_before['rpc']['lookup']['rerank']}
lower=[r['ttft_ms'] if r.get('ttft_ms') is not None else r['e2e_ms'] for r in rows]
censored=sum(r.get('ttft_ms') is None for r in rows)
errors=sum(not r['correct'] for r in rows)
client_timeouts=sum(str(r.get('error','')).startswith(('TimeoutError:','timeout:')) for r in rows)
valid=count_match and logs_unique and known_unique and known_found and len(unmatched)==len(unknown) and bool(rows)
protocol_passed=errors==0
l3_health_passed=not any(l3_counts[k] for k in ['breaker_skips','dependency_errors','timeouts','admission_rejected'])
summary.update(valid=valid,audit_pending=False,passed=valid and protocol_passed and l3_health_passed and resources_ok,
    acceptance_scope='local simulated protocol, L3 dependency health and resource cleanup only; no real-model or latency-target acceptance',
    protocol_passed=protocol_passed,l3_health_passed=l3_health_passed,resources_passed=resources_ok,
    protocol_only='correct means HTTP200 + visible content + SSE DONE + stop +32 Mock units; no semantic correctness test',
    attempts=len(rows),success=len(rows)-errors,errors=errors,client_timeouts=client_timeouts,
    timeout_rate=client_timeouts/len(rows) if rows else None,failure_rate=errors/len(rows) if rows else None,
    request_accounting=accounting,access_rows=len(access),tail_dispatch=counter('semantic_tail_race_dispatch'),
    tail_started=sum(r.get('semantic_tail_race_started') is True for r in access),
    tail_content_won=sum(r.get('request_execution_lookup_abandoned') is True for r in access),
    tail_content_eligible=sum(r.get('semantic_tail_race_content_selected') is True for r in access),
    lookup_joined=sum(r.get('request_execution_lookup_joined') is True for r in access),
    status_counts=counter('status'),semantic_reasons=reasons,tail_wait=wait_stats,l3_counts=l3_counts,resource_checks=resources,
    success_only_ttft_note=f'TTFT quantiles include successful protocol requests only; {errors} failures retained separately; {censored} attempts had no observed first content.',
    all_attempt_ttft_censored_lower_bound_ms={'p99':percentile(lower,.99),'max':max(lower) if lower else None,'censored_attempts':censored,
        'method':'Missing first-content times are lower-bounded by elapsed time at failure; these are censored observations, not measured first tokens.'})
save('summary.json',summary)
slow=by_id.get(summary['slowest'][0].get('request_id')) if summary.get('slowest') else None
save('slowest-access.json',slow)
def number(value):return f'{value:.2f}' if isinstance(value,(int,float)) else '未观测'
ttft=summary.get('ttft_ms') or {};e2e=summary.get('e2e_ms') or {}
check='通过' if summary['passed'] else '未通过'
connection_note=('可能包含正常竞速取消，不能单独当作失败。' if plan['tail_race']['enabled'] else '本轮未启用竞速；需结合刷新/父取消分析，不能把全部关闭都当作依赖失败。')
report=f'''本地 {plan['duration_seconds']:g} 秒、C{plan['concurrency']} 模拟短测：协议/依赖/收尾检查{check}

本报告不是实机性能验收，Mock 协议完整性不代表模型答案准确率。
竞速：{plan['comparison_arm']}；共享模型槽 {plan['model_slots']}，向量槽 {plan['vector_slots']}，完整查询票据 {plan['complete_workflows']}。
依赖负载：embedding {plan['embedding_ms']:g}ms/并行{plan['embedding_service_parallelism']}，向量空结果查询{plan['vector_query_ms']:g}ms；Stage1关闭，每请求不同seed，后台画像写回保持开启。
相同配置的 on/off 若分别执行，属于顺序运行观察，不能当作同时配对样本。

请求 {len(rows)}，协议成功 {len(rows)-errors}，失败 {errors}；请求记录与终态日志计数一致：{count_match}。
可逐条关联：{accounting['all_attempts_individually_linked']}；未取得响应ID {len(unknown)}，未关联终态日志 {len(unmatched)}。
窗口内完成吞吐 {number(summary['success_rps_during_issue'])} 请求/秒；停止发压后请求排空 {number(summary['drain_seconds'])} 秒。
成功请求 TTFT：P50 {number(ttft.get('p50'))}ms，P95 {number(ttft.get('p95'))}ms，P99 {number(ttft.get('p99'))}ms，最大 {number(ttft.get('max'))}ms。
全尝试 TTFT（含 {censored} 条删失观测）P99保守下界 {number(percentile(lower,.99))}ms；端到端P99 {number(e2e.get('p99'))}ms。

竞速启动 {summary['tail_started']}，实际提前选择上游并放弃L3 {summary['tail_content_won']}；Do同时在途峰值 {peak}。
分发原因：{json.dumps(summary['tail_dispatch'],ensure_ascii=False)}。
等待竞速名额 {len(waited)} 次；有耗时记录 {len(wait_ms)} 次，等待P99 {number(wait_stats['p99_ms'])}ms，最大 {number(wait_stats['max_ms'])}ms。
L3原因：{json.dumps(reasons,ensure_ascii=False)}。
Stage2 {stage2}，向量RPC尝试 {query_rpc}，模拟服务收到query {l3_counts['dependency_http_query_received']}；每Stage2查询RPC {number(l3_counts['query_rpc_per_stage2_run'])}。
后台画像实际写入 {l3_counts['profile_stores']}，队列丢弃 {l3_counts['profile_dropped']}；熔断跳过 {l3_counts['breaker_skips']}，依赖错误 {l3_counts['dependency_errors']}。
连接提前关闭 {l3_counts['peer_closed']}；{connection_note}
最慢成功请求L3耗时 {number(slow.get('semantic_query_ms') if slow else None)}ms；详细分段见 slowest-access.json。

协议检查：{protocol_passed}；L3依赖检查：{l3_health_passed}；资源检查：{resources_ok}。
资源详情：{json.dumps(resources,ensure_ascii=False)}。
记录包含实际网关/Mock二进制SHA、完整配置、执行脚本、原始逐请求、日志与源码哈希清单。
工作区源码清单本身不证明二进制构建来源；如提供构建清单，原文另行保存在 build-manifest.supplied.json。
'''
(root/'result.txt').write_text(report,encoding='utf-8')
save('files.json',{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir() if p.is_file() and p.name!='files.json'})
print(json.dumps({k:summary[k] for k in ['valid','passed','attempts','success','errors','ttft_ms','tail_content_won','tail_wait','l3_counts','resource_checks']},ensure_ascii=False))
sys.exit(0 if valid else 1)
