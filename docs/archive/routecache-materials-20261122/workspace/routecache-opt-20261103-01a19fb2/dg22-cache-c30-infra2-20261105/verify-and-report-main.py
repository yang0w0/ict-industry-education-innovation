"""Independent raw/native/CSV verification and Chinese eight-arm result."""
import csv
import gzip
import json
import math
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent
OUT = HERE/'results-recovery-01'


def read(path):
    path = Path(path)
    if not path.exists():
        path = Path(str(path)+'.gz')
    with (gzip.open(path, 'rt', encoding='utf-8') if path.suffix == '.gz' else path.open(encoding='utf-8')) as stream:
        return json.load(stream)


def csv_out(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    summary, verdict = read(OUT/'SUMMARY.json'), read(OUT/'verdict.json')
    assert len(summary['arms']) == 8
    rows, checked, comparison_rows = [], [], []
    for arm in summary['arms']:
        with Path(arm['request_csv']).open(encoding='utf-8-sig', newline='') as stream:
            detail = list(csv.DictReader(stream))
        native = read(arm['source_native_json'])
        assert len(detail) == arm['issued'] == native['time_to_first_token']['count']
        for metric in ('avg', 'p50', 'p95', 'p99'):
            assert native['time_to_first_token'][metric] == arm['native_TTFT_ms'][metric]
        mean = statistics.fmean(float(r['tpot_ms_per_Mock_unit']) for r in detail)
        assert math.isclose(mean, arm['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'], abs_tol=1e-11)
        assert arm['TPOT_partition_check']['passed']
        assert all(value is True for value in arm['acceptance_checks'].values())
        hits = [r for r in detail if r['cache_status'] == 'HIT']
        with gzip.open(OUT/f"arm-{arm['index']:02d}/HIT-provenance.jsonl.gz", 'rt', encoding='utf-8') as stream:
            proofs = [json.loads(line) for line in stream if line.strip()]
        assert len(proofs) == len(hits)
        assert {p['request_id'] for p in proofs} == {r['response_request_id'] for r in hits}
        assert all(p['verdict'] == 'SAFE_REPLAY' and p['Do_calls'] == 0 for p in proofs)
        cost = read(Path(arm['batch'])/'backend-cost-verification.json')
        calls = sum(r['Do_calls'] for r in cost['requests'] if not r.get('is_prime'))
        assert calls == len(detail)-len(hits) == arm['real_backend_calls']
        native_duration = native['benchmark_duration']['avg']
        assert math.isclose(sum(int(r['output_Mock_units']) for r in detail)/native_duration, arm['work_units_throughput'], rel_tol=1e-12)
        groups = arm['groups']
        rows.append({'arm': arm['index'], 'configuration': arm['configuration'], 'successful': arm['issued'],
            **{f'TTFT_{k}_ms': arm['native_TTFT_ms'][k] for k in ('avg', 'p50', 'p95', 'p99')},
            'TPOT_all_mean_ms_per_Mock_unit': mean, 'HIT_N': len(hits), 'HIT_TPOT': groups['HIT']['delivery_TPOT_ms_per_Mock_unit']['avg'],
            'MISS_N': groups['MISS']['requests'], 'MISS_TPOT': groups['MISS']['delivery_TPOT_ms_per_Mock_unit']['avg'],
            'DISABLED_N': groups['DISABLED']['requests'], 'NEW_N': groups['NEW']['requests'], 'REPEAT_N': groups['REPEAT']['requests'],
            'NEW_window_P99': groups['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99'],
            'native_success_RPS': native['request_throughput']['avg'], 'delivered_units_per_second': arm['work_units_throughput'],
            'backend_executed_units_per_second': arm['backend_executed_work_units_throughput'], 'native_Do_calls': calls,
            'gateway_CPU_seconds_per_success': arm['gateway_cpu_seconds_per_success'], 'gateway_peak_RSS_bytes': arm['gateway_peak_rss_bytes'],
            'runtime_min_available_bytes': arm['memory_phases']['native_running_drain_and_export']['available_memory_min_bytes']})
        checked.append({'arm': arm['index'], 'requests': len(detail), 'HIT_safe_proofs': len(proofs), 'Do_calls': calls, 'passed': True})
    arms = {a['index']: a for a in summary['arms']}
    for contrast in verdict['comparisons']:
        control_ids = [p['control_arm'] for p in contrast['pairs']]
        p99 = [arms[i]['native_TTFT_ms']['p99'] for i in control_ids]
        noise = abs(p99[0]-p99[1])/statistics.fmean(p99)
        assert math.isclose(noise, contrast['baseline_P99_noise_fraction'], rel_tol=1e-12)
        for pair in contrast['pairs']:
            for metric in ('TTFT_P99', 'TPOT'):
                gain = (pair['control'][metric]-pair['treatment'][metric])/pair['control'][metric]
                assert math.isclose(gain, pair['reduction_fraction'][metric], rel_tol=1e-12)
            comparison_rows.append({'comparison': contrast['comparison'], 'pair': pair['pair'],
                'control_arm': pair['control_arm'], 'treatment_arm': pair['treatment_arm'],
                'TTFT_P99_reduction': pair['reduction_fraction']['TTFT_P99'], 'TPOT_mean_reduction': pair['reduction_fraction']['TPOT'],
                'control_P99_noise': noise, 'valid_for_decision': pair['valid_for_decision'], 'overall_passed': pair['overall_passed'],
                'failed_primary_gates': ','.join(k for k,v in pair['primary_gates'].items() if not v),
                'failed_protection_gates': ','.join(k for k,v in pair['protection_gates'].items() if not v)})
    assert sum(r['successful'] for r in rows) == 13449
    assert sum(r['HIT_N'] for r in rows) == 1775
    csv_out(OUT/'key-metrics.csv', rows)
    csv_out(OUT/'comparisons.csv', comparison_rows)
    proof = {'passed': True, 'arms': checked, 'requests': 13449, 'all_actual_HIT_safe_replays': 1775,
        'native_origin_Do_calls': sum(r['native_Do_calls'] for r in rows), 'raw_native_TTFT_preserved': True,
        'request_arithmetic_TPOT_and_partitions_verified': True, 'native_delivery_and_backend_work_separate': True,
        'pair_gains_and_own_control_noise_independently_recomputed': True,
        'factual_model_accuracy': 'UNKNOWN synthetic Mock only', 'new_business_requests': 0}
    (OUT/'independent-verification.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    text = ['# 原解析器 C30 八臂结果', '',
        'A=B24关cache/L3，B=B24完整缓存，C=DG22关cache/L3，D=DG22完整缓存。原生AIPerf C30/w4/RP2，各60秒，A/B/C/D/D/C/B/A，原二进制、原解析、固定有限输入与种子。保留全部13449请求；Mock单位不是真实模型token。', '',
        '**D/A两对达到30%/20%的数值目标，但本轮不能判胜；D/B没有达到20% TPOT目标；D/C没有守住两条P99约束。**', '',
        '|比较|正序P99降低|反序P99降低|正序均值TPOT降低|反序均值TPOT降低|该对照P99波动|裁决|',
        '|---|---:|---:|---:|---:|---:|---|']
    reasons = {'D/A':'A波动>5%，且两对gateway CPU/RSS相对门失败；数值达标但不判通过',
        'D/B':'P99两对≥30%；TPOT两对均<20%，未达到双目标',
        'D/C':'第一对D=487.578>479；第二对D=474.240>C=455.779；C波动>5%，未守住',
        'B/A':'缓存单因素诊断；A波动>5%，CPU/RSS相对门失败',
        'C/A':'调度单因素诊断；A波动>5%，不判胜'}
    for contrast in verdict['comparisons']:
        x,y = contrast['pairs']
        text.append(f"|{contrast['comparison']}|{x['reduction_fraction']['TTFT_P99']:.4%}|{y['reduction_fraction']['TTFT_P99']:.4%}|{x['reduction_fraction']['TPOT']:.4%}|{y['reduction_fraction']['TPOT']:.4%}|{contrast['baseline_P99_noise_fraction']:.4%}|{reasons[contrast['comparison']]}|")
    text += ['', 'A的P99为857.569494/786.139628ms，噪声8.6913025%；B为757.192486/786.949179ms，噪声3.8541403%；C为500.659303/455.778531ms，噪声9.3849847%。不取两对平均掩盖失败。A/B都是网关基线，不是比赛直连。旧9.0187001%噪声裁决保留。', '',
        '|臂/配置|成功|TTFT均值/P50/P95/P99 ms|全请求TPOT|HIT N/TPOT|MISS N/TPOT|RPS|NEW窗口P99|实际Do|',
        '|---|---:|---|---:|---|---|---:|---:|---:|']
    fmt = lambda v: f'{v:.5f}' if type(v) in (int,float) else '—'
    for r in rows:
        text.append(f"|{r['arm']}/{r['configuration']}|{r['successful']}|"+'/'.join(fmt(r[f'TTFT_{k}_ms']) for k in ('avg','p50','p95','p99'))+
            f"|{fmt(r['TPOT_all_mean_ms_per_Mock_unit'])}|{r['HIT_N']}/{fmt(r['HIT_TPOT'])}|{r['MISS_N']}/{fmt(r['MISS_TPOT'])}|{fmt(r['native_success_RPS'])}|{fmt(r['NEW_window_P99'])}|{r['native_Do_calls']}|")
    text += ['', '关缓存请求标记DISABLED，不能把上表MISS=0误读为没有回源；A/C全请求均真实回源。TPOT单位为ms/Mock单位。', '',
        'D的HIT为451/2007、560/2159，HIT TPOT均为0（单次完整回放）；MISS TPOT为15.317900/15.344899。同轮C的DISABLED TPOT为15.479056/15.488992，MISS仅改善约1.04%/0.93%。全请求23.28%/26.63%的TPOT改善主要来自正确HIT的快速交付，不能称真实模型生成加速。每臂所有状态分区的请求等权重构均与全请求平均值一致。', '',
        '1775个实际HIT均独立核对到同问题、同参数/七围栏、有效TTL及真实来源SSE；实际Do全部0。selected point ID未暴露时仍为null，来源画像提交精确时刻缺测不伪造。实际HIT按被使用时的来源证据判定；544条历史MISS机会仍严格要求到达前可用。合成回放正确不等于模型事实答案正确。', '',
        '每臂4次初始化真实回源、8臂共32次另列；所有原生请求成功，错误/超时/取消/漏记录为0，实际峰并发30、worker4、RP2、双节点成本与排空通过。全局硬资源门通过；比较中CPU/RSS的相对增长门另列在comparisons.csv，不混同。完整缓存的embedding/reranker/Qdrant资源包含在owned资源记录中。', '',
        'DG22排除HIT/MERGED训练；学习锚及每cell可见FitSamples/CalibrationSamples和覆盖已记录。冻结网关未公开global accepted快照，精确全局有效训练总数为UNKNOWN，不能用submitted代替。精确全远端生命周期齐全性不作通过声明。', '',
        '本阶段2000秒，前次无AIPerf样本的启动失败250秒保留，累计53012/86400秒。保护14640、C64待用1000不动，功能阶段计费前未预留17748秒。主目标并未全部通过，不触发独立新顺序复验；保持B24，不做参数扫选。未测C64、直连或真实模型。', '',
        '[全部指标/分组/阶段/资源](results-recovery-01/complete-metrics.html) · [原生JSON/CSV/实际CLI及逐请求索引](results-recovery-01/evidence-index.json) · [逐对裁决](results-recovery-01/verdict.json) · [关键指标CSV](results-recovery-01/key-metrics.csv) · [全部比较及失败门CSV](results-recovery-01/comparisons.csv) · [独立复核](results-recovery-01/independent-verification.json) · [零命中索引恢复证明](results-recovery-01/report-recovery-receipt.json)', '']
    (HERE/'MAIN-RESULT.md').write_text('\n'.join(text), 'utf-8')
    print(json.dumps({'passed': True, 'requests': 13449, 'correct_HIT': 1775, 'main_report': str(HERE/'MAIN-RESULT.md')}))


if __name__ == '__main__':
    main()
