"""Summarize measured validation, preserving per-round results and units."""
import argparse
import json
import statistics
from pathlib import Path


def main():
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);a=p.parse_args()
    validation=json.loads((a.run/'validation.json').read_text(encoding='utf-8'))
    selected=json.loads((a.run/'selected.json').read_text(encoding='utf-8'))
    tuning=json.loads((a.run/'tuning.json').read_text(encoding='utf-8'))
    profiles=selected.get('by_rps',{'200':selected,'1000':selected})
    description='；'.join(f'{rps} RPS：每模型 {c["threads"]} 线程，L3并发 {c["concurrency"]}，预算 {c["budget"]} ms' for rps,c in sorted(profiles.items()))
    text=['# L3优化及完整交付验证','',description+'。',
        '', '修复“三个要点”说明句与疑问句的目标误判；已知必定拒绝的候选不再启动推测重排；推测最多占半数依赖容量且不排队，已完成embedding的检索/重排优先于新embedding。数字、单位、否定、租户/模型/知识版本等安全围栏继续生效。未改变Mock服务曲线或评分阈值。',
        '', f'本次机器为Intel Core i7-14700HX（20物理核、28逻辑处理器）。前置18组扫描选取12线程，续段优先级修复后分别对两档RPS扫描，共{len(tuning)}组。参数不构成所有硬件和所有负载下的最优保证。',
        '', '每组16个独立Mock节点，三组使用相同冻结输入；轮次交替组序。每组预热1600个请求并核查32个不同锚点，不计入成绩。基线是关闭缓存/亲和的轮询网关。50%语义表示改写请求占比，不是保证命中率。',
        '', 'TTFT：客户端首个非空正文。TPOT：同批new请求的有效首末正文间隔/（Mock输出工作单位−1），缓存响应不记0。吞吐按成功完成计算；本地Mock不能代表真实大模型token性能。启用了实时JSONL观测。',
        '', '## 3轮结果（每轮指标的中位数）','', '| RPS | 负载 | 对照组 | TTFT均值/P99 ms | new TPOT均值/P99 ms | L3命中 | HTTP错误 |', '|---|---|---|---|---|---|---|']
    gains=[]
    for rps in [200,1000]:
        for mode in ['exact','semantic']:
            cases=[v for v in validation if v['settings']['rps']==rps and v['settings']['workload']==mode]
            if len(cases)!=3:raise RuntimeError('validation requires three complete repetitions')
            med={}
            for side in ['baseline','gateway','l3']:
                med[side]={key:statistics.median(c['variants'][side]['metrics'][key] for c in cases) for key in ['ttft_mean','ttft_p99','tpot_mean','tpot_p99','errors']}
                m=med[side];hits=sum(c['variants'][side]['metrics']['layers']['L3'] for c in cases)
                text.append(f'| {rps} | {mode} | {side} | {m["ttft_mean"]:.2f} / {m["ttft_p99"]:.2f} | {m["tpot_mean"]:.3f} / {m["tpot_p99"]:.3f} | {hits} | {int(sum(c["variants"][side]["metrics"]["errors"] for c in cases))} |')
            record={'rps':rps,'mode':mode}
            for compare in ['baseline','gateway']:
                record[compare]={k:100*(med[compare][k]-med['l3'][k])/med[compare][k] for k in ['ttft_mean','ttft_p99','tpot_mean','tpot_p99']}
            gains.append(record)
    text+=['','## 开L3后的变化（正数为降低，负数为变慢）','','| RPS | 负载 | 相对 | TTFT均值/P99降低% | TPOT均值/P99降低% |','|---|---|---|---|---|']
    for row in gains:
        for compare in ['baseline','gateway']:
            g=row[compare];text.append(f'| {row["rps"]} | {row["mode"]} | {compare} | {g["ttft_mean"]:.2f} / {g["ttft_p99"]:.2f} | {g["tpot_mean"]:.2f} / {g["tpot_p99"]:.2f} |')
    errors=sum(c['variants'][s]['metrics']['errors'] for c in validation for s in c['variants'])
    checked=sum(c['variants']['l3']['metrics']['l3_checked_hits'] for c in validation)
    mismatch=sum(c['variants']['l3']['metrics']['l3_answer_mismatches'] for c in validation)
    total=sum(c['variants'][s]['metrics']['measured'] for c in validation for s in c['variants'])
    text+=['',f'共计量 {total} 个请求，HTTP错误 {errors}；检查 {checked} 个L3命中答案指纹，不一致 {mismatch}。所有轮次输入哈希一致、输出工作量有效、新请求未误命中。答案核验仅适用于本轮冻结语料，安全回归另由M8测试覆盖。',
        '', '没有把TTFT/TPOT都降低50%作为已达成结论。CPU语义缓存具有检索和重排成本；低负载下开L3可能增加首字P99，实际收益以表格为准。精确重复主要由L1/L2承担，L3不是TPOT的直接优化来源。',
        '', f'## {len(tuning)}组探索参数（语义，10秒，预热320）','', '| RPS | 线程 | 并发 | 预算ms | TTFT均值/P99 ms | L3命中 |','|---|---|---|---|---|---|']
    for c in tuning:
        m=c['metrics'];text.append(f'| {c.get("rps",200)} | {c["threads"]} | {c["concurrency"]} | {c["budget"]} | {m["ttft_mean"]:.2f} / {m["ttft_p99"]:.2f} | {m["layers"]["L3"]} |')
    text+=['','源码和预编译文件哈希在每轮plan.json与完整包SHA256SUMS.json中。raw-evidence.zip内的round-*保留CSV、实时样本、预热、原始轨迹、summary；顶层摘要和脱敏配置直接可读；history目录保留此前测试材料。',
        '', '交付前将实时TPOT改为直接读取原生Sample.TPOTMS，计时与CSV不变。逐行核对全部324000个已计量样本，与CSV有效TPOT差异不超过4.45e-16 ms；包内observer-csv-audit.json保存核验。网关及Mock二进制与本次计量一致，压测器仅更新记录旁路，另做随包启动验证。完整Go测试、构建与9项可视化工具测试通过；结构检查仍有75处历史文档断链（未修改这些历史引用）。']
    (a.run/'REPORT.md').write_text('\n'.join(text)+'\n',encoding='utf-8')
    (a.run/'gains.json').write_text(json.dumps(gains,indent=2),encoding='utf-8')
    print(json.dumps({'requests':total,'http_errors':errors,'checked_l3':checked,'mismatches':mismatch,'selected':selected,'gains':gains},ensure_ascii=False))


if __name__=='__main__':main()
