"""Verify closed real runs and write the consolidated delivery without traffic."""
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
LIVE = BASE/'pf30v2'
MAIN = BASE/'dg22-cache-c30-infra2-20261105'


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def records(path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        return [json.loads(s) for s in stream if s.strip()]


def main():
    paired = read(LIVE/'analysis/paired-recovery/functional-recovery.json')
    run = read(LIVE/'result.json')
    closure = read(LIVE/'owned-closure.json')
    assert run['state'] == 'complete_functional_pending_independent_request_analysis'
    assert closure['all_stopped'] is True and closure['live_pids'] == []
    assert paired['independent_provenance_verification']['original'] is True
    assert paired['independent_provenance_verification']['patched'] is True
    with (LIVE/'analysis/paired-recovery/paired-recovery.csv').open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == paired['occurrences'] == 544
    assert len({r['input_id'] for r in rows}) == paired['fixed_input_IDs'] == 297
    assert Counter(r['classification'] for r in rows) == {'RECOVERED_CORRECT_HIT': 318, 'BOTH_ORIGIN': 226}
    recovered = [r for r in rows if r['classification'] == 'RECOVERED_CORRECT_HIT']
    assert len({r['input_id'] for r in recovered}) == 169
    assert Counter(r['arm'] for r in recovered) == {'2': 164, '3': 154}
    assert all(r['original_HIT'] == 'False' and r['patched_HIT'] == 'True' and r['original_Do'] == '1' and r['patched_Do'] == '0' and r['patched_selected_point_id'] for r in recovered)
    reason = Counter()
    raw_counts = {}
    for variant, expected_calls in (('original', 569), ('patched', 251)):
        raw = records(LIVE/variant/'go/requests.jsonl.gz')
        assert len(raw) == 565
        opportunity = [r for r in raw if r['phase'] == 'opportunity']
        negative = [r for r in raw if r['phase'] == 'hard_negative']
        assert len(opportunity) == 544 and len(negative) == 21
        assert all(not r['semantic_hit'] and not r['exact_hit'] and r['actual_Mock_Do_calls'] == 1 for r in negative)
        assert all(r['query_answer_stored'] is False for r in raw)
        summary = read(LIVE/variant/'go/summary.json')
        assert summary['complete'] and summary['actual_Mock_Do_calls'] == expected_calls
        before, after = read(LIVE/variant/'mock-before.json'), read(LIVE/variant/'mock-after.json')
        assert after['completed']-before['completed'] == expected_calls
        if variant == 'patched':
            for r in opportunity:
                if not r['semantic_hit'] and not r['exact_hit']:
                    reason[r['semantic_reason']] += 1
        encoded = sum(p.stat().st_size for p in (LIVE/variant/'go').rglob('*') if p.is_file())
        assert encoded <= 24*1024**2
        raw_counts[variant] = {'records': len(raw), 'opportunities': 544, 'hard_negatives': 21,
            'actual_Mock_Do': expected_calls, 'encoded_Go_bytes': encoded}
    assert reason == {'target_mismatch': 147, 'slot_conflict': 75, 'low_score': 4}
    non_db = sum(p.stat().st_size for p in LIVE.rglob('*') if p.is_file() and 'qdrant-storage' not in p.parts)
    assert non_db <= 64*1024**2
    ledger = [json.loads(s) for s in (BASE/'load-ledger.jsonl').read_text('utf-8').splitlines()]
    charged = [v['charged_total_seconds'] for v in ledger if 'charged_total_seconds' in v][-1]
    assert charged == 56012
    assert 86400-charged-14640-1000 == 14748
    main_proof = read(MAIN/'results-recovery-01/independent-verification.json')
    assert main_proof['passed'] and main_proof['requests'] == 13449
    links = read(HERE/'storage/hardlink-proposal.json')
    assert all(sha(row['target']['path']) == links['canonical']['sha256'] for row in links['replacements'])
    final = {'passed': True, 'native_requests': 13449, 'native_correct_HITs': 1775,
        'function': raw_counts, 'recovered_occurrences': 318, 'opportunity_denominator': 544,
        'recovered_fixed_input_IDs': 169, 'fixed_input_ID_denominator': 297,
        'remaining_reasons': dict(reason), 'hard_negative_wrong_HITs': 0,
        'functional_non_DB_output_bytes': non_db, 'all_function_owned_processes_stopped': True,
        'all_21_historical_paths_current_SHA_preserved': True,
        'charged_total_seconds': charged, 'task_charge_seconds': 5250,
        'protected_seconds': 14640, 'C64_pending_seconds': 1000, 'unreserved_seconds': 14748,
        'new_business_requests_from_analysis': 0, 'performance_scope': 'original parser C30 only',
        'parser_recovery_scope': 'controlled C1 four-source normal lookup, not historical closed-loop or performance',
        'C64_direct_real_model': 'NOT_MEASURED'}
    (HERE/'final-verification.json').write_text(json.dumps(final, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    text = '''# C30联合验证与解析修复：最终交付

原解析器八臂原生AIPerf对照已完成，13449条请求全部保留。最小解析补丁另用真实embedding/reranker/Qdrant/Mock的正常Lookup→LookupSemantic验证，实际恢复318/544次历史机会；没有把补丁混进主八臂，没有把历史机会或功能结果当性能成绩。

## 三个基线的答案

|比较|正序TTFT P99降低|反序TTFT P99降低|正序平均TPOT降低|反序平均TPOT降低|裁决|
|---|---:|---:|---:|---:|---|
|D/A：DG22完整缓存 / B24关缓存|43.14%|39.67%|31.96%|33.82%|两对数值均达30%/20%；A波动8.69%>5%，且CPU/RSS相对门失败，不能判通过|
|D/B：两边均完整缓存|35.61%|39.74%|9.24%|14.85%|P99达30%，TPOT未达20%；B波动3.85%合格，仍未达到双目标|
|D/C：同轮DG22开/关缓存|2.61%|-4.05%|23.28%|26.63%|未守住：首对D=487.578ms>479；反序D=474.240ms>C=455.779ms。C波动9.38%亦超门|

A/B都是B24网关，不是比赛直连。逐对判断，不以两对平均掩盖失败；原B24基线保留，旧9.0187001%噪声裁决保持。没有触发独立新输入顺序的正式复验。

|DG22完整缓存臂|全请求|HIT数/TPOT|MISS数/TPOT|全请求平均TPOT|同轮关缓存TPOT|
|---|---:|---|---|---:|---:|
|D正序|2007|451 / 0|1556 / 15.317900|11.875761|15.479056|
|D反序|2159|560 / 0|1599 / 15.344899|11.364749|15.488992|

TPOT单位ms/Mock工作单位。MISS仅快约1.04%/0.93%，全请求改善主要来自正确HIT的单次完整回放；不是后端模型生成加速。各臂请求等权HIT/MISS/其它状态分区重构均与全请求平均值相符。1775个主实验实际HIT均完成来源适用性与Do=0验真。

[主实验完整结果](../dg22-cache-c30-infra2-20261105/MAIN-RESULT.md) · [原生JSON/CSV/实际CLI/逐请求索引](../dg22-cache-c30-infra2-20261105/results-recovery-01/evidence-index.json) · [逐对裁决](../dg22-cache-c30-infra2-20261105/results-recovery-01/verdict.json) · [全部门与比较CSV](../dg22-cache-c30-infra2-20261105/results-recovery-01/comparisons.csv)

## 544次历史机会实际恢复了多少

|旧臂分母|原解析正确HIT|补丁正确HIT|仍回源|
|---|---:|---:|---:|
|② 282|0|164|118|
|③ 262|0|154|108|
|合计544|0|318（58.46%）|226|

固定输入ID去重为169/297（56.90%），any/every occurrence两种定义均169；没有把去重分母与出现次数分母混用。两组各21个实体、数值、范围及隔离硬负例全部MISS，错误HIT和UNKNOWN均0。

原/补实际Mock调用分别569/251：各包含4次初始化、21次硬负例；机会查询回源544→226，准确少318次。所有实际HIT为Do=0，每次MISS为一次真实完成的Mock调用，计数与Mock原始状态及SSE逐条对账。

仅两处M8解析/规范化overlay：补足明确配置事实的关系/词法识别，以及默认状态和完整词汇覆盖，使原有尾句规则能够生效。阈值0.55、margin0.05及七维隔离未改；在线匹配没有使用固定输入ID/标签/标准答案。372次query的embedding模型输入改变，reranker原文不变，不声称dense分数数学不变。四个来源的原始问题、正文、slots、实际模型输入和真实512维向量相同；完整缓存值SHA因响应id/created元数据不同而不同。

代表性正常lookup结果：

- 000016“跨实例共享缓存…有效多长时间？我只需要了解这一配置”：missing_slot→accepted，score/margin=0.967459533，真实point ID已记录，Do 1→0。
- 000071“L1缓存最大条目容量”：missing_slot→accepted，score/margin=0.914210965，Do 1→0。
- 000038“单批重排候选条目上限…我只需要了解这一配置”：仍target_mismatch，Do 1→1；没有把事实槽修正等同于最终HIT。

剩余226次明确保留：target_mismatch147、slot_conflict75、low_score4。纯解析兼容322不是实际恢复数；真实分数门额外拒绝4次，因此最终为318。

此处只有四条正式查询前已可见的真实初始化来源，查询MISS的答案均未写入缓存。没有复制历史后续竞争候选或复刻旧闭环时序。因此318是受控正常lookup中的实测恢复次数，不代表历史C30会多318个HIT，也不是补丁TTFT/TPOT成绩。Mock合成回放正确不代表真实模型事实答案正确。

[逐条原/补配对及真实候选ID、分数、判门、Do](../pf30v2/analysis/paired-recovery/paired-recovery.csv) · [机器可读恢复结果](../pf30v2/analysis/paired-recovery/functional-recovery.json) · [独立原始证据验真：原解析](../pf30v2/analysis/independent-original) · [补丁](../pf30v2/analysis/independent-patched) · [最小补丁](parser/parser-overlay.patch) · [功能冻结计划](functional-infra2/plan.json)

## 资源、费用与保留的失败

先只读复核，八臂原预测634MiB不变，缺口约106.68MiB。经用户批准，21份相同dataset.dat原路径改为硬链接，全部原路径/字节/SHA保留；实际净释放303419392字节（含审计增长，约289.36MiB），恢复映射及物理ID不可恢复边界均保留。各次启动仍重新过内存、库存、磁盘、归属门，没有移出库存范围或清理共享服务，没有操作MC等其它应用。

- 首次八臂准备漏运行配置哈希，AIPerf启动前失败，250秒保留；独立infra2修运行契约和完整缓存参数复制后，原解析器8臂成功计2000秒。
- 首次功能阶段长路径布局建Qdrant集合失败，未启动Go/lookup，1500秒保留，所有自有进程已退出。长路径为高置信推断，具体失败syscall未获日志证明。
- 短目录pf30v2新命名空间功能阶段成功，独立1500秒计费；514MiB预测、64MiB编码输出硬界与全部资源门通过。旧失败文件、计划、日志不改不删。
- 本次续接共计5250秒，累计56012/86400秒。保护14640秒、C64独立待用1000秒保持，真正未预留14748秒。

所有功能自有进程已退出。主实验已核对峰并发30/worker4/RP2；功能C1无网关/AIPerf，不混同。DG22全局精确accepted训练计数因冻结网关没有公开快照而UNKNOWN，记录的是实际学习锚、逐cell可见fit/cal与覆盖/下界，submitted不冒充accepted。

[空间方案及恢复映射](storage/PROPOSAL.md) · [实际空间回执](storage/application-receipt.json) · [首次功能失败](functional/failure-receipt.json) · [短路径见证](functional-infra2/path-witness.json) · [成功功能关闭证明](../pf30v2/owned-closure.json) · [最终复核](final-verification.json)

未测C64、比赛直连、真实PPU/Qwen模型；本轮没有正式保留DG22或发布补丁。[后续执行提示词](next-execution-prompt.txt)属于交接草案，不是本轮已执行内容。
'''
    (HERE/'FINAL-RESULT.md').write_text(text, 'utf-8')
    entries = []
    paths = [HERE/n for n in ('FINAL-RESULT.md','final-verification.json','next-execution-prompt.txt',
        'review/final-real-function-review.json','storage/hardlink-proposal.json',
        'storage/recovery-map.csv','storage/user-authorization.json','storage/application-receipt.json',
        'functional/failure-receipt.json','functional-infra2/plan.json','functional-infra2/path-witness.json',
        'parser/parser-overlay.patch','functional/builds/build-receipt.json')]
    paths += [MAIN/n for n in ('MAIN-RESULT.md','runner/plan.json','results-recovery-01/evidence-index.json',
        'results-recovery-01/verdict.json','results-recovery-01/independent-verification.json')]
    paths += [LIVE/n for n in ('result.json','owned-closure.json','output-budget.json',
        'analysis/paired-recovery/functional-recovery.json','analysis/paired-recovery/paired-recovery.csv')]
    for p in paths:
        entries.append({'path':str(p), 'bytes':p.stat().st_size, 'sha256':sha(p)})
    (HERE/'final-evidence-index.json').write_text(json.dumps({'files':entries,
        'native_raw_index':str(MAIN/'results-recovery-01/evidence-index.json'),
        'functional_raw_roots':[str(LIVE/v/'go') for v in ('original','patched')],
        'ledger_sha256':sha(BASE/'load-ledger.jsonl')},ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'passed':True,'recovered':318,'denominator':544,'unique':169,'charged_total':charged}))


if __name__ == '__main__':
    main()
