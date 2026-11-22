"""Closed-only identity, complete exports, mechanism evidence and freeze receipt."""
import csv
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import zipfile

import report

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
import bench
from helpers import save, sha, utc


def main():
    s = report.read(HERE / 'SUMMARY.json')
    assert len(s['arms']) == 6
    spec = importlib.util.spec_from_file_location('_queue_final_frozen_check', HERE / 'run-forward-admitted-v3.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.run.verify_frozen()
    queue_rows = list(csv.DictReader((HERE / 'candidate-queue-requests.csv').open(encoding='utf-8-sig', newline='')))
    queue_by_id = {(int(r['arm']), r['request_id']): r for r in queue_rows}
    evidence = []
    bindings = []
    for a in s['arms']:
        i = a['index']
        root = report.runtime_root(i)
        assert report.read(root / 'result.json')['state'] == 'complete'
        assert report.read(root / 'c064/nt/role-closed.json')['closed']
        native = report.read(a['source_native_json'])
        assert report.read(HERE / f'arm-{i:02d}/native-all-metrics.json') == native
        with (HERE / f'arm-{i:02d}/native-all-metrics.csv').open(encoding='utf-8-sig', newline='') as f:
            table = {r['metric']: r for r in csv.DictReader(f)}
        assert set(table) == set(native)
        for name, value in native.items():
            if not isinstance(value, dict):
                assert table[name]['native_value'] == ('' if value is None else str(value))
                continue
            for field, v in value.items():
                actual = table[name][field]
                assert (json.loads(actual) == v if isinstance(v, (dict, list)) else actual == ('' if v is None else str(v))), (i, name, field)
        with (HERE / f'arm-{i:02d}/requests.csv').open(encoding='utf-8-sig', newline='') as f:
            requests = {r['response_request_id']: r for r in csv.DictReader(f)}
        n = a['issued']
        counts = a['completion_counts']
        assert n == len(requests) == counts['issued'] == counts['completed_including_errors'] == counts['successful_complete']
        assert all(counts[k] == 0 for k in ('native_errors', 'cancelled', 'timeouts', 'failed', 'missing_request_records', 'missing_TPOT'))
        assert a['observed_read_marker_concurrency']['peak'] == 64
        assert a['unused_backend_calls_for_HIT'] == a['unused_backend_units_for_HIT'] == 0
        assert a['cache_status_counts']['MISS'] == a['real_backend_calls']
        assert sha(root.parent / 'data/requests.jsonl') == sha(BASE / 'q25/data/requests.jsonl')
        assert sha(root.parent / 'data/labels.jsonl') == sha(BASE / 'q25/data/labels.jsonl')
        protocol = report.read(root / 'protocol.json')
        expected = report.read(HERE / 'plan.json')[('control' if a['variant'] == 'B24' else 'candidate') + '_binary_sha256']
        assert protocol['runtime_binary_sha256'] == expected
        bindings.append({'arm': i, 'root': str(root), 'runtime_sha256': expected,
                         'native_metrics': len(native), 'native_fields_all_equal': True,
                         'issued_complete_success': n, 'observed_peak_concurrency': 64,
                         'observed_mean_concurrency': a['observed_read_marker_concurrency']['mean']})
        with gzip.open(Path(a['source_native_json']).parent.parent / 'native/gateway.stdout.log.gz', 'rt', encoding='utf-8') as f:
            for line in f:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                rid = row.get('request_id')
                observation = row.get('semantic_observation') or {}
                meta = observation.get('metadata')
                if row.get('msg') != 'request' or rid not in requests or meta is None:
                    continue
                q = queue_by_id.get((i, rid), {})
                deps = {name: (observation.get(name) or {}).get('rpc_started') is True
                        for name in ('embedding', 'vector', 'rerank')}
                evidence.append({'arm': i, 'request_id': rid, 'label_id': requests[rid]['label_id'],
                    'cohort': requests[rid]['cohort'], 'cache_status': requests[rid]['cache_status'],
                    'semantic_reason': row.get('semantic_reason'), 'metadata': meta,
                    'other_dependency_RPC_started': deps,
                    'TTFT_ms': float(requests[rid]['ttft_ms']),
                    'gateway_pre_dispatch_ms': q.get('gateway_pre_dispatch_ms'),
                    'backend_queue_wall_ms': q.get('backend_queue_wall_ms')})
    save(HERE / 'mechanism-evidence.json', {'requests': evidence,
        'operation_counts_by_arm': {str(i): sum(r['arm'] == i for r in evidence) for i in range(1, 7)},
        'no_other_RPC_started': sum(not any(r['other_dependency_RPC_started'].values()) for r in evidence),
        'scope': 'Native IDs only. Caller interval includes admission and RPC; missing metadata work/gate fields stay unknown. No proof-success flag is inferred from final reason alone.'})
    source = module.module.module.original.SOURCE
    plan = report.read(HERE / 'plan.json')
    source_paths = [Path(p) for p in plan['files'] if Path(p).is_relative_to(source)]
    snapshot = HERE / 'candidate-source.zip'
    with zipfile.ZipFile(snapshot, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in source_paths:
            z.write(path, path.relative_to(source).as_posix())
    with zipfile.ZipFile(snapshot) as z:
        for path in source_paths:
            assert hashlib.sha256(z.read(path.relative_to(source).as_posix())).hexdigest() == plan['files'][str(path)]
    primary = [r for r in s['comparisons'] if r['matching_observer_primary_pair']]
    positive = all(r['change_B25_minus_B24'] < 0 for r in primary if r['metric'].startswith('TTFT_'))
    receipt = {'schema': 'queue_B25_closed_negative_freeze_v1', 'at_utc': utc(),
        'retained_version': 'B24', 'retained_binary_sha256': plan['control_binary_sha256'],
        'candidate': 'B25 actual metadata target proof', 'candidate_retained': False,
        'reason': 'No reproducible endpoint win across all retained pairs; first pair adverse; backend queue unchanged; no original overall target claim',
        'matching_observer_primary_pairs': [[5, 6], [4, 3]], 'initial_pair_also_retained': [1, 2],
        'primary_TTFT_all_directionally_positive': positive,
        'bindings': bindings, 'source_snapshot': str(snapshot), 'source_snapshot_sha256': sha(snapshot),
        'source_files_roundtrip_verified': len(source_paths), 'source_commit': '2c4bdebb1a6efdbe46070e05ae35f86b4d6475ac',
        'all_activated_attempts': 7, 'valid_arms': 6, 'failed_charged_attempts': 1,
        'resource_denied_before_load': 1, 'charged_seconds': bench.charged(),
        'round_charge_seconds': bench.charged() - 44512, 'gross_remaining_seconds': 86400 - bench.charged(),
        'protected_seconds': 14640, 'unreserved_remaining_seconds': 86400 - bench.charged() - 14640,
        'evidence': {name: sha(HERE / name) for name in ('SUMMARY.json', 'evidence-index.json', 'comparisons.csv',
            'candidate-tail-evidence.json', 'mechanism-evidence.json', 'complete-metrics.html')},
        'limitations': ['Mock only; no real PPU/Qwen qualification', 'Backend exact per-request entry occupancy not exported',
            'Capacity queue has no phase samples; no zeros imputed', 'Lock contention and connector release remain unknown',
            'Additional metadata observation overhead included in B25; no separate observer perturbation arm',
            'Resource samples include export/drain and cannot be read as pure 60s CPU',
            'Original negative first pair retained; cannot claim success by excluding it']}
    assert receipt['charged_seconds'] == 46262 and receipt['round_charge_seconds'] == 1750
    save(HERE / 'frozen-result.json', receipt)
    save(HERE / 'CURRENT.json', {'version': 'B24', 'binary_sha256': plan['control_binary_sha256'],
         'candidate_B25_retained': False, 'freeze_receipt': str(HERE / 'frozen-result.json')})
    write_result(s, receipt)
    bench.event(event='OFFLINE_QUEUE_B25_RESULT_FROZEN', retained='B24', candidate_retained=False,
                receipt=str(HERE / 'frozen-result.json'), receipt_sha256=sha(HERE / 'frozen-result.json'))
    print(json.dumps({'valid_arms': 6, 'native_export_identity': 'all fields equal',
        'candidate_retained': False, 'charged': receipt['charged_seconds'],
        'unreserved': receipt['unreserved_remaining_seconds'], 'metadata_requests': len(evidence),
        'metadata_without_other_RPC': sum(not any(r['other_dependency_RPC_started'].values()) for r in evidence)}))


def write_result(s, receipt):
    lines = ['# 排队主线 B25：不保留，继续冻结 B24', '',
        '实际执行六个有效原生 AIPerf C64/w8/RP4/60秒臂；一个库存门中止半臂保留计费，一个发压前库存预测拒绝不计费。完整表与原始证据见 [完整指标表](complete-metrics.html)、[索引](evidence-index.json)、[原生字段CSV汇总入口](key-metrics.csv)、[冻结收据](frozen-result.json)。', '',
        '## 已定位的等待', '',
        '历史六个 B24 臂最慢1%共119条，全部 REPEAT/MISS/candidates；后端排队约800ms、prefill约120ms、prefill后到首正文约259ms。连接等待很小，网关容量队列无阶段样本；不能把缺测写0。派发前主要等待真实lookup。当前Mock在入场时一次计算延迟，后续在途下降不缩短既有Sleep。冻结Mock、输出与SSE分块均未改。', '',
        '调用关系：鉴权/解析/键 → 精确缓存/合并 → L3 Stage1 → 真实lookup（准入、embedding、vector、rerank）→ staged派发 → 连接 → Mock入场队列 → prefill → 首正文/流转发 → 写回、后台学习及释放。HIT不调用Mock；MISS需要真实lookup结束才派发；重叠/嵌套边界不能相加。完整模块表沿用 [实际架构](../overhead-c64-20261105/ARCHITECTURE.md)。', '',
        '|模块|实际开关/依赖|观测字段|结论|', '|---|---|---|---|',
        '|网关容量准入|M7 max1024，C64|queue_wait_ms；缺测|没有容量入队证据，不能归因锁/线程|',
        '|lookup与派发|staged；overlap=false；acquire_timeout=2ms|handler_to_dispatch、dispatch_wait、semantic_observation|最慢1%额外等待可见；本轮只改必拒候选路径|',
        '|连接|原连接池/协议|conn_wait_ms|尾部一般很小，未证实连接瓶颈|',
        '|后端入场|冻结Mock一次计算|queue_rule_ms、queue_wall_ms|饱和规则约800ms，实测未下降|',
        '|prefill/首正文|冻结Mock曲线/分块|prefill_wall、first_content_elapsed|约120ms与259ms；不是实际模型token计算|',
        '|占用/取消|原Do到released；无预测释放|本地Do区间代理、remote gauge与sample_age|入场I未知；远端样本可陈旧数秒，不当作实时容量|', '',
        '正确性：B24未复现新的正确性缺陷。实验初版“只信本地索引即MISS”被存储更新反例测试否决，未发压；修订后使用当前真实元数据证明。性能疑点是无效lookup阻塞派发；锁竞争、重复容量排队、取消后持续工作均没有足够证据。', '',
        '## 唯一网关变量与可证伪条件', '',
        'B25只在本地完整候选集合提示全部目标必拒时，复用原准入、围栏、TTL及总期限做实际元数据批读；真实完整候选全部通过既有拒绝谓词，才省去embedding/向量相似度/rerank，提前结束MISS。其他情况回原链。不能产生HIT、移除竞争者或提前释放真实后端工作。新增metadata标量观测仅记录新实际RPC，其扰动计入B25。', '',
        '不是旧cap扫描、25ms预测等待或SingleFlight重试；改变的前提是“实际存储可证明当前候选必拒”，不是预测未来空位。保留门事先规定两种顺序TTFT均值/P95/P99同向、P99超13.04ms历史波动、完成数/RPS不下降，无错误和额外HIT回源。', '',
        '## 全部有效臂', '',
        '臂1/2是最初正序；臂3/4反序与臂5/6正序使用同一修订库存观测器。因确定的库存失败原因补正序，未按性能选择轮次；最初负向配对继续保留。所有原始字段、统计量、单位、逐请求与全部交叉分组在完整表中；原生缺失字段标N/A。', '',
        '|臂/角色|N成功|TTFT均值|P50|P90|P95|P99|全请求TPOT均值|NEW窗口P99|RPS|',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for a in s['arms']:
        t = a['native_TTFT_ms']
        lines.append('|'+ '|'.join(map(str, [f'{a["index"]}/{a["variant"]}', a['issued'], *[f'{t[k]:.4f}' for k in ('avg','p50','p90','p95','p99')],
            f'{a["groups"]["ALL"]["delivery_TPOT_ms_per_Mock_unit"]["avg"]:.5f}',
            f'{a["groups"]["NEW"]["delivery_TPOT_ms_per_Mock_unit"]["p99"]:.5f}', f'{a["native_request_throughput"]["avg"]:.5f}']))+'|')
    lines += ['', 'TTFT单位ms；TPOT/NEW窗口单位ms/Mock工作单位。全请求TPOT是逐请求算术均值；原计时定义保持。', '',
        '|臂|真实回源|Mock工作量|HIT/L3|MISS|实际并发峰值/均值|', '|---|---:|---:|---:|---:|---:|']
    for a in s['arms']:
        lines.append(f'|{a["index"]}|{a["real_backend_calls"]}|{a["backend_work_Mock_units"]}|{a["cache_status_counts"]["HIT"]}|{a["cache_status_counts"]["MISS"]}|64/{a["observed_read_marker_concurrency"]["mean"]:.3f}|')
    lines += ['', '六臂发出=完成=成功；错误、超时、取消、缺记录、缺TPOT均为0；L1/L2/MERGED均为0，HIT上的Mock调用及工作均为0。并发是请求起点到原生reader-loop后标记的区间，不代表连接释放。NEW/REPEAT原有限输入3000/3000、不循环；闭环补发不同，完成数/缓存层分布不能截齐。NEW均为MISS。', '',
        '## 直接阶段（全部MISS，各臂完整分布见stages.csv）', '',
        '|臂|阶段(ms)|n|均值|P50|P90|P95|P99|最大|', '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    wanted = ('gateway_scalar/attempt/handler_to_dispatch_ns','gateway_field/conn_wait_ms','backend/queue_wall_ms','backend/prefill_wall_ms','semantic/metadata/caller_ns')
    for a in s['arms']:
        for r in a['stage_distributions']:
            if r['stage'] in wanted:
                lines.append('|'+ '|'.join(map(str, [a['index'],r['stage'],r['count'],*[f'{r[k]:.5f}' for k in ('avg','p50','p90','p95','p99','max')]]))+'|')
    lines += ['', '直接阶段来自同请求同单调钟边界；caller含准入/等待，不是CPU工作。metadata缺少work/gate边界时保持未知。组件开关造成的总体P99差值不等于组件P99；以上阶段及upstream headers等嵌套量不相加。', '',
        '后端排队仍约800.9ms P99，未出现把后端等待转移到网关后获得真正端到端收益的证据。后端工作量与调用近似稳定；RPS和命中数的变化包含闭环补发、不同完成前缀与缓存演化，不能称为NEW生成加速。', '',
        '最慢1%明细与分布见 [归因JSON](candidate-tail-evidence.json) / [逐请求关联CSV](candidate-queue-requests.csv)；实际批读及后续依赖见 [机制证据](mechanism-evidence.json)。输入/输出长度、总量、吞吐、所有原生分位数和CPU/RSS全部保留在完整指标表；连接实时数量、精确后端入场I、完整HTTP释放等未测值均为未知。', '',
        '## 验证、判决与冻结', '',
        '定向目标证明/存储更新/真实HTTP批读测试通过；go test ./internal/cache ./internal/api -count=1通过；structurecheck通过；两精确二进制check-config通过；库存实际消失/默认拒绝/三次上限测试通过。六有效臂全部原生字段逐值核对、整个人群正确性/预算/资源/所有权与闭合门通过。初版失败测试、库存中止臂和发压前拒绝均保留。', '',
        'B25不保留。最初配对均值/尾延迟和吞吐不利；顺序变化明显，不能据某个有利轮次冻结为优化成功。B24仍为唯一后续基线，累计效果不得用本轮NEW窗口或RPS冒充整体50%/20%/30%目标达标。没有获保留组合，因此不启动针对获胜组合的独立复验。', '',
        '沿用此前已完成D/F整体对照：TTFT P99正/反序恶化2.851%/3.498%，全请求TPOT均值改善23.314%/14.577%，NEW窗口P99改善0.160%/0.178%；目标仍为降低50%/20%/30%，整体未证明达标。该D/F证据见此前overhead-c64-20261105/RESULT.md；本轮全部是B24/B25网关版本比较，没有新D/O，不能混为整体效果。', '',
        f'源码基线提交：{receipt["source_commit"]}。B24：`{receipt["retained_binary_sha256"]}`；B25：`{report.read(HERE/"plan.json")["candidate_binary_sha256"]}`。配置/CLI/起止时间/原始结果SHA见协议及evidence-index；候选源码完整快照已逐文件回解核对。候选只封存供审查，不并入当前基线。', '',
        f'本轮保守计费{receipt["round_charge_seconds"]}秒（六有效臂+一失败臂×250）；累计{receipt["charged_seconds"]}/86400，剩余{receipt["gross_remaining_seconds"]}，保护预留14640不动，可用{receipt["unreserved_remaining_seconds"]}秒。发压前拒绝0新增计费，无退款、无账本重置。MC/其他应用未干预。', '',
        '下一项继续沿“真实等待阻塞派发/实际后端占用”定位，重点是剩余low_margin MISS尾部；必须先找到可安全独立改变的实际机制，不能重新命名cap/25ms预测/SingleFlight。不能因本轮反序局部好看继续重复同一机制。', '',
        '可复制后续执行提示：', '',
        '```text',
        '继续queue-c64-20261105排队主线，以CURRENT.json冻结B24为控制。先核对frozen-result.json、全部六臂和无效尝试，保留B25负/不确定结论；不要复跑该元数据证明机制，也不要重启旧cap、25ms预测等待、SingleFlight或L3开关扫描。仅从已关联的low_margin MISS尾部、实际派发与Do释放边界中寻找一个可证伪且保持完整竞争者/正确性的机制。有依据后最小修改、定向测试，再用同一观测器执行C64/w8/RP4/60秒正反配对；所有原始指标、回源工作、实际并发和缺测保留。沿用总账46262秒、保护14640秒、可用25498秒及原资源/MC门，不通过额外无效回源或降吞吐换延迟。',
        '```', '']
    (HERE / 'RESULT.md').write_text('\n'.join(lines), encoding='utf-8')


if __name__ == '__main__':
    main()
