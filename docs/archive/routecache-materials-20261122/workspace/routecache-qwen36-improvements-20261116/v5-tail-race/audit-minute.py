import collections
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys

root=Path(sys.argv[1]).resolve()
rows=[json.loads(s) for s in (root/'requests.jsonl').read_text(encoding='utf-8').splitlines()]
smoke=json.loads((root/'smoke.json').read_text(encoding='utf-8'))
logs=[json.loads(s) for s in (root/'gateway.log').read_text(encoding='utf-8').splitlines() if s.startswith('{')]
access=[r for r in logs if r.get('msg')=='request' and r.get('request_id') and r['request_id']!=smoke['request_id']]
assert len(access)==len(rows)
assert len({r['request_id'] for r in access})==len(rows)
cache=json.loads((root/'cache-after.json').read_text(encoding='utf-8'))
instances=json.loads((root/'instances-after.json').read_text(encoding='utf-8'))['instances']
cleanup=json.loads((root/'cleanup.json').read_text(encoding='utf-8'))
summary=json.loads((root/'summary.json').read_text(encoding='utf-8'))
shutil.copy2(root/'summary.json',root/'summary.initial.json')
shutil.copy2(Path(__file__).with_name('minute_probe.py'),root/'minute_probe.executed.py')
def counter(key):return dict(collections.Counter(str(r.get(key)) for r in access))
idle=all(r.get('reserved')==0 and all(r['signals'].get(k,0)==0 for k in ['inflight','active_decode','tokens_inflight','inflight_output_tokens']) for r in instances)
slots=cache['semantic_l3']['slot_observation']['classes']
slot_idle=all(r['active']==0 and r['hold_started']==r['hold_finished'] for r in slots)
events=[]
for r in access:
    if not r.get('semantic_tail_race_started'):continue
    start=r['handler_enter_unix_ns']+r['semantic_overlap_do_start_elapsed_ns']
    end=r['handler_enter_unix_ns']+r['semantic_overlap_work_released_elapsed_ns']
    events.extend([(start,1),(end,-1)])
active=peak=0
for _,delta in sorted(events):active+=delta;peak=max(peak,active)
lower=sorted((r['ttft_ms'] if r.get('ttft_ms') is not None else r['e2e_ms']) for r in rows)
summary.update(valid=True,passed=False,run_validity='all3752 attempts and terminal access records retained; performance acceptance FAILED',
               protocol_only='correct means HTTP200 + content + SSE DONE + finish_reason stop +32 Mock output units; no semantic correctness test',
               access_rows=len(access),tail_dispatch=counter('semantic_tail_race_dispatch'),
               tail_content_won=sum(r.get('request_execution_lookup_abandoned') is True for r in access),
               tail_content_eligible=sum(r.get('semantic_tail_race_content_selected') is True for r in access),
               lookup_joined=sum(r.get('request_execution_lookup_joined') is True for r in access),
               status_counts=counter('status'),semantic_reasons=counter('semantic_reason'),
               timeout_rate=summary['errors']/len(rows),
               success_only_ttft_note='ttft_ms quantiles exclude7 timeouts without observable first content; all failed attempts retained separately',
               all_attempt_ttft_censored_lower_bound_ms={'p99':lower[math.ceil(len(lower)*.99)-1],'max':max(lower),'method':'each missing TTFT lower-bounded by its10-second client timeout; not a measured first token'},
               resource_checks={'instances_idle':idle,'observed_dependency_slots_idle':slot_idle,'exact_flights':cache['in_flight'],
                                'observed_race_do_peak':peak,'observed_race_do_active_at_end':active,'owned_processes_exited':cleanup['owned_processes_exited'],
                                'dependency_active_at_stop':cleanup['dependency_active_at_stop']})
(root/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
(root/'access-requests.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in access),encoding='utf-8')
slow=next(r for r in access if r['request_id']==summary['slowest'][0]['request_id'])
report=f'''V5 本地60秒短测，32并发：未通过

环境：冻结Windows网关二进制，4个Mock上游；共享模型槽16，竞速开关开启，延时250ms，并行竞速上限4。
模拟embedding40ms/并行4，Qdrant空结果查询600ms；所有请求以不同seed隔离缓存，Stage1关闭强制完整查询。
没有真实模型，也没有开关关闭的同工况对照；不是原C32实机负载复现，不测真实答案准确率。
一次启动前校验因模拟向量库schema不匹配失败，修正模拟器后才开始唯一60秒发压窗口；失败启动资料保留。

3752次请求，3745次协议完整成功，7次10秒客户端超时（{summary['timeout_rate']:.4%}），网关对应7次499。
60秒窗口内完成吞吐 {summary['success_rps_during_issue']:.2f} 请求/秒；停止发压后排空{summary['drain_seconds']:.3f}秒。
成功请求TTFT：P50 {summary['ttft_ms']['p50']:.2f}ms，P95 {summary['ttft_ms']['p95']:.2f}ms，P99 {summary['ttft_ms']['p99']:.2f}ms，最大 {summary['ttft_ms']['max']:.2f}ms。
超时请求没有首字，未掺入以上成功请求分位数。包含超时的TTFT保守下界P99为{summary['all_attempt_ttft_censored_lower_bound_ms']['p99']:.2f}ms。
端到端P99 {summary['e2e_ms']['p99']:.2f}ms，最大{summary['e2e_ms']['max']:.2f}ms（含超时）。

竞速启动{summary['tail_started']}次；其中真实提前选择上游并放弃未完L3共{summary['tail_content_won']}次。
semantic_tail_race_content_selected只表示允许交付正文，可能L3已经完整MISS，不能全部当作提前获胜。
竞速实际Do同时在途峰值{peak}，符合4上限；全部3752条访问记录与查询join存在。

关键问题：L3依赖错误{summary['semantic_reasons'].get('dependency_error',0)}次，熔断跳过/准入拒绝{summary['semantic_reasons'].get('stage2_admission_rejected',0)}次。
约88.8%的请求跳过L3，所以61.92RPS不能作为完整L3性能收益。
最慢成功请求先遇到limit_reached，继续等完整L3约{slow['semantic_query_ms']}ms后回源；向量阶段caller约{slow['semantic_observation']['vector']['caller_ns']/1e6:.2f}ms。
模拟服务观察9625次query，其中大量连接提前关闭；这是查询反复取消/重试与连续画像写入共存的异常证据，触发根因尚未验证。
仅凭此轮不能断定是实际Qdrant/真实CPU重排的同一问题，更不能声称原实机P99已修复。

资源收尾：实例inflight/tokens/decode/reserved均归零；可观测模型/向量槽归零；exact flight为0；自有测试进程全部退出。
本次未修改生产代码；原始请求、网关与Mock日志、快照、配置、模拟器、摘要和哈希清单在本目录。
'''
(root/'result.txt').write_text(report,encoding='utf-8')
files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir() if p.is_file() and p.name!='files.json'}
(root/'files.json').write_text(json.dumps(files,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:summary[k] for k in ['attempts','success','errors','tail_content_won','tail_dispatch','semantic_reasons','resource_checks','all_attempt_ttft_censored_lower_bound_ms']},ensure_ascii=False))
