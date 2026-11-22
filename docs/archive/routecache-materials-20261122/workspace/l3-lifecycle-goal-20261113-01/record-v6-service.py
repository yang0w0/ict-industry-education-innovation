"""Keep complete failed baselines and successful diagnostics separate."""
from collections import Counter
import json
from pathlib import Path

root=Path(__file__).resolve().parent
read=lambda path:json.loads(path.read_text(encoding='utf-8'))
locations=[('G0','guard-publication-wait-01','01-G0'),('guard','guard-publication-wait-02','01-guard'),
    ('old_eviction_guard','guard-publication-wait-02','02-retention-guard'),
    ('wait_eviction_guard','guard-publication-wait-03','01-retention-wait-guard')]
arms={}
requests={}
reasons={}
for label,batch,name in locations:
    folder=root/'service'/batch/name
    measured=read(folder/'measurement-summary.json')
    health=read(folder/'runtime-health.json')
    analysis=read(folder/'gateway/analysis.json')
    shutdown=[]
    by_request={}
    for line in (folder/'gateway/instance/gateway.log').read_text(encoding='utf-8').splitlines():
        try:row=json.loads(line)
        except ValueError:continue
        if row.get('msg')=='semantic_shutdown_drained':shutdown.append(row)
        if row.get('msg')=='request':by_request[row['request_id']]=row.get('semantic_reason','unknown')
    arms[label]=dict(path=f'service/{batch}/{name}',measurement=measured,health=health,
        frontend_correctness_pass=analysis['all_checks_pass'],shutdown=shutdown)
    requests[label]={row['session_id']:row for row in read(folder/'gateway/requests-audited.json')}
    reasons[label]=by_request
common=set.intersection(*(set(rs) for rs in requests.values()))
repeat=[sid for sid in sorted(common) if requests['guard'][sid]['cohort']=='REPEAT']
matched={}
for label in arms:
    lost=[requests[label][sid] for sid in repeat if requests['guard'][sid]['correct_l3_hit'] and not requests[label][sid]['correct_l3_hit']]
    matched[label]=dict(repeat_requests=len(repeat),correct_l3=sum(requests[label][sid]['correct_l3_hit'] for sid in repeat),
        guard_hit_candidate_miss=len(lost),loss_reasons=dict(Counter(reasons[label].get(r['gateway_request_id'],'unknown') for r in lost)))
out=root/'v6-service-stage'
out.mkdir(exist_ok=False)
report=dict(binary_sha256=read(root/'qualified/v6-publication-wait/QUALIFIED.json')['binary_sha256'],
    design='Four complete configuration arms in three batches; strict health failures stopped first two batches. NOT a complete randomized/ABBA paired acceptance.',
    original_tuning_partition_exposed=True,arms=arms,matched_common_prefix=matched,
    baseline_failures_preserved=['G0 queue109 at shutdown','old eviction guard queue341 at shutdown'],
    window_exit_audit=dict(closed_receipts=40,forced=0,recorded_pids_alive=0,test_ports_listening=0,
        evidence='Read after all three batches stopped, before explicit window return; each individual closure receipt retained.'),
    adoption=False,goal_status='active',limits=[
        'Only one diagnostic per configuration; CPU sampling intervals are not confidence intervals.',
        'Answer guard schema_only does not prove arbitrary factual correctness.',
        'The wait candidate has observed additional CPU cost and has not reached low watermark.',
        'Canonical audit found 377 cross-partition groups/762 records; no original partition is a fresh final holdout.',
        'Before choosing L, verify hysteresis across work quanta: current planner rechecks H every cycle, potentially stopping above L.',
        'Formal direct D/G P99-40% and mean TPOT-30% has not been measured here.'])
(out/'RECEIPT.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
lines=['# v6 服务诊断阶段回执','',report['design'],'',
    '|配置|请求|REPEAT正确L3|原生P99 ms|原生ITL均值 ms|服务CPU ms/成功请求|后台排空|',
    '|---|---:|---:|---:|---:|---:|---|']
for label,item in arms.items():
    m=item['measurement'];cpu=m['CPU'];queue=item['shutdown'][-1]['pending_semantic_tasks']
    lines.append(f"|{label}|{m['requests']}|{m['correct_repeat_l3_rate']:.4%}|{m['native_ttft_ms']['p99']:.3f}|{m['native_itl_ms']['mean']:.5f}|{cpu['service_ms_per_success_lower']:.2f}–{cpu['service_ms_per_success_upper']:.2f}|queue={queue}|")
lines+=['','全部HTTP/GT/NEW/accounting检查通过；G0、旧淘汰严格运行健康失败，原件保留。等待版本实际删除1696组、维护错误0、queue0、active0、正常join，无强制取消。等待565次、槽满拒绝1次，退出等待槽0。',
    '',f'共同前缀 {len(repeat)} 个 REPEAT 的匹配结果见 RECEIPT.json；不得以不同完成样本分母假装同请求比较。',
    '', '未采用任何实验参数。CPU为进程累计值的采样边界区间，非统计置信区间；各臂均一次诊断，不能推断可重复改善。',
    '', '尚未验证完整低水位、物理回收、被删项再访问、长稳态/故障恢复、独立重复或新留出。原split存在377组跨分区问题，重新按规范问题分组也不能把已暴露数据变成新终测集。','']
(out/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
handoff=root/'handoff-cache.md'
text=handoff.read_text(encoding='utf-8')
text=text.replace('## ⑤ 淘汰失效：实际清理已触发，健康仍失败','## ⑤ 淘汰失效：实际清理已触发，长稳态待验')
text=text.replace('真实 C32 尚未执行；不宣称消除全部模型幻觉、性能改善或最优比例。',
    'v6 真实 C32 诊断已执行，见 `v6-service-stage/REPORT.md`/`RECEIPT.json`。四种配置分别完整运行，但健康门导致分三批保留：G0 queue109失败、旧淘汰 queue341失败；guard-only 和 guard+等待淘汰健康通过。后者删除1696组、REPEAT正确L3=68.1983%、P99=411.499037ms，服务CPU215.99–219.33ms/成功请求；guard-only 为68.2367%、410.819324ms、177.05–180.11ms。等待恢复命中，但额外CPU代价尚未解决；单轮诊断不能证明可重复幅度，仍不采用。')
text=text.replace('现有 split 以 intent_id 哈希，尚未证明重复事实/原题的全部改写处于同一侧。',
    '`canonical-split-audit-01.json` 已确认现有 intent_id 哈希划分有泄漏：996个规范问题组中377组/762条记录跨两侧，期望答案文本无冲突；规范身份保留完整规则输入/作用域，并规范矩形维度互换和集合次序。该审计不声称输出合同、角色或模板独立，原文件保留。')
handoff.write_text(text,encoding='utf-8')
state=read(root/'search-state.json')
state.update(phase='V6_DIAGNOSTICS_RECORDED_L_WATERLINE_REPAIR_NEXT',source_state='Active source still v6 sealed; four configurations measured in three batches; no experimental default adopted',
    next_action='Verify/fix H-to-L hysteresis across bounded maintenance quanta, strengthen independently stated output constraints; run required repository e2e in next explicit window. Re-screen any policy semantics change; do not overwrite previous searches.')
for item in ['v6 guard-only and guard+publication-wait passed real C32 correctness/health; wait arm actually deleted1696 groups and restored matched reuse; observed CPU cost not accepted',
             'v6 G0 and old-eviction diagnostic health failures queue109/341 preserved; no complete four-arm acceptance claimed',
             'Canonical split audit confirmed377 same-problem groups/762records cross original partitions; exposed data is development-only']:
    if item not in state['completed']:state['completed'].append(item)
(root/'search-state.json').write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(dict(matched=matched,adopted=False),ensure_ascii=False))
