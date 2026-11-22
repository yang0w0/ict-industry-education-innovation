"""Add complete native statistics and candid coverage limits; frozen inputs stay intact."""
import csv
import datetime as dt
import json
from pathlib import Path
import harness as h

epoch=h.OUT/'epoch-v7';arm=h.OUT/'aiperf-final-v7-01'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,value):
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)

result=read(epoch/'RESULT.json');base=read(arm/'baseline/analysis.json');gateway=read(arm/'gateway/analysis.json')
assert result['source_unchanged'] and result['native_bank_unchanged'] and result['owned_cleanup_complete']
rows=[]
for metric in ('request_throughput','time_to_first_token','request_latency','output_token_throughput','inter_token_latency'):
    b,g=base['native'][metric],gateway['native'][metric]
    for stat,value in b.items():
        other=g.get(stat)
        if type(value) not in (int,float) or type(other) not in (int,float):continue
        rows.append(dict(metric=metric,stat=stat,unit=b['unit'],baseline=value,gateway=other,change_percent=(other/value-1)*100 if value else None))
with (epoch/'ALL-NATIVE-METRICS.csv').open('x',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
native=read(h.OUT/'fresh-v7-audit/native-lineage-receipt.json');assert native['all_checks_pass']
coverage=native['extension_task_counts']
write(epoch/'COVERAGE-AND-REGRESSIONS.json',dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
    mathematical_task_coverage=coverage,all_native_metric_rows=rows,
    note='All native percentile statistics are kept, including regressions; comparison.json rounded/nearest-rank values may differ slightly from the native exporter.',
    measured_independent_target_reached=result['target_reached'],source_unchanged=True,native_bank_unchanged=True))
lines=[
    '本轮结论：扩库和索引比较已完成；独立新问法命中率目标未达到，不能宣称检索整体最优或保证高命中。',
    '',
    '向量库：30000 → 33000 条真实512维FP32向量，逐FP32位值33000条均不同；原库保留。',
    '事实记录10000 → 11000；数学任务规范化后9398 → 10382，实际新增984类任务。',
    '已测索引中选m=32、ef_construct=256、运行EF=256；64条暴露校准query的Recall@20=99.84375%，gold60/64与exact一致。该校准不能证明任意语料的最优。',
    '',
    '公开回归：28400请求、9600正例，8859正确HIT（92.28125%），正确HIT的L3 P95/P99=50/57ms。',
    '该公开数据已用于开发，不是独立泛化验收。',
]
for mode in ('c1','c64'):
    value=result['independent'][mode]
    lines += [f"独立{mode}：{value['correct_l3_hits']}/{value['positive_requests']}正确L3 HIT，命中率{value['positive_correct_hit_rate']:.4%}；正确命中的延时样本数={value['successful_hit_l3_ms']['n']}。"]
lines += [
    '成功HIT数为0，成功检索/复用延时未知；早期MISS的低延时不能作为低延时检索成果。',
    '独立NEW1000、同数反例1000、隔离150：缓存错复用/HTTP错误为0；C1依赖failure/timeout/shedding为0。',
    '',
    'AIPerf：64应用并发，4Mock（2快2慢），基线/网关各60秒发压并排空；两轮实际REPEAT/NEW均精确50/50。',
    f"基线REPEAT/NEW={base['cohorts']['REPEAT']}/{base['cohorts']['NEW']}；网关={gateway['cohorts']['REPEAT']}/{gateway['cohorts']['NEW']}。2000个正例全部有资格进入池，未按HIT筛选。",
    '指标取AIPerf原生导出，吞吐按原生完整测量区间；不以请求数直接除60秒替代。',
    '',
    '指标 | 基线 | 网关 | 变化（延时负值为改善）'
]
labels={'request_throughput':'吞吐','time_to_first_token':'TTFT','request_latency':'E2E','output_token_throughput':'输出token吞吐','inter_token_latency':'ITL'}
for row in rows:
    if row['stat'] not in ('avg','p50','p95','p99'):continue
    change='UNKNOWN' if row['change_percent'] is None else f"{row['change_percent']:+.4f}%"
    lines.append(f"{labels[row['metric']]}/{row['stat']} ({row['unit']}) | {row['baseline']:.6f} | {row['gateway']:.6f} | {change}")
lines += [
    '',
    '注意回退：TTFT P50变慢17.54%，E2E P50变慢2.63%；不能声称各项指标均提升。',
    'AIPerf语义重复L3命中率仍为0；没有观测到L3复用收益。基线/网关同时改变缓存与路由，不能把组合收益归为L3或索引的独立因果收益。',
    '',
    '全部源文件/二进制及冻结输入在压测前后校验，原生ID/完整payload/FP32指纹前后不变。',
    '临时唤醒标志已释放；所有自建模型/网关/Mock/Qdrant已优雅停止，端口释放。',
    '审计manifest字段不兼容曾在离线封存阶段失败，0HTTP；原manifest与失败收据保留，仅补兼容checks，不改题目、答案或参数。',
    '仅本机CPU BGE检索模型+Mock原站；短缓存fixture与128 Mock工作单位不是实际GPU token解码。真实A100/Qwen3.8-27B与正式B24验收NOT_RUN。',
    '',
    '完整原始结果：REPORT.txt、RESULT.json、ALL-NATIVE-METRICS.csv；前置校验归因：post-measurement-diagnosis。',
]
with (epoch/'REPORT-CN.txt').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
print(json.dumps(dict(report=str(epoch/'REPORT-CN.txt'),native_metric_rows=len(rows),target_reached=result['target_reached'])))
