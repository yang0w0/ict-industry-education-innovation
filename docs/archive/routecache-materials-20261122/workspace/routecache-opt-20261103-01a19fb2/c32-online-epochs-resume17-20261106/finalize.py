"""Offline closeout: preserve evidence, reconcile billing, report frozen v2 verdict."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib, json, os, sys
import psutil

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
FROZEN = BASE / 'c32-online-epochs-shortpath-20261106'
CAMPAIGN = BASE / 'ep32'
OUT = HERE / 'postrun'
LABELS = ('A1', 'B1', 'B2', 'A2')
SCOPE = 'native_C32_DG22P_frozen_vs_online_epochs_ABBA_600s_v2_shortpath'
INITIAL = 63112


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def save(name, value):
    path = Path(name) if Path(name).is_absolute() else OUT / name
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())


def verify_records(rows):
    failures = []
    for row in rows:
        try:
            actual = identity(row['path'])
            if any(actual[key] != row[key] for key in ('path', 'bytes', 'sha256')):
                failures.append(dict(expected=row, actual=actual))
        except Exception as error:
            failures.append(dict(path=row['path'], error=repr(error)))
    return dict(passed=not failures, count=len(rows), failures=failures)


def evidence_audit():
    prepared = read(FROZEN / 'preparation-readiness.json')
    source = read(BASE / 'c32-online-epochs-candidate-20261106/source-identity.json')
    old = read(BASE / 'c32-online-epochs-execution-20261106/evidence-index.json')
    before = read(HERE / 'archive17/preserved-before.json')
    after = read(HERE / 'archive17/preserved-after.json')
    completion = read(HERE / 'archive17/completion.json')
    result = dict(frozen_682=verify_records(prepared['frozen_artifacts']),
                  source_453_and_binary=verify_records(source['source_inputs'] + [source['binary']]),
                  old_217=verify_records(old['artifacts'] + old['references']),
                  protected_archive_records=verify_records(before),
                  archive17=verify_records([completion['archive']]),
                  preserved_before_equals_after=before == after,
                  archive_original_absent=not Path(completion['source']).exists())
    result['passed'] = (all(v['passed'] for v in result.values() if isinstance(v, dict))
                        and result['preserved_before_equals_after'] and result['archive_original_absent'])
    return result


def budget_audit():
    binding = read(HERE / 'execution-binding.json')
    initial = binding['initial_ledger']
    content = (BASE / 'load-ledger.jsonl').read_bytes()
    prefix = content[:initial['bytes']]
    old = [json.loads(line) for line in prefix.decode('utf-8-sig').splitlines() if line.strip()]
    rows = [json.loads(line) for line in content.decode('utf-8-sig').splitlines() if line.strip()]
    changes = [json.loads(line) for line in content[initial['bytes']:].decode('utf-8').splitlines() if line.strip()]
    charges = [row for row in changes if row.get('event') == 'LOAD_CHARGED_BEFORE_ACTIVATION']
    problems = []
    if len(prefix) != initial['bytes'] or hashlib.sha256(prefix).hexdigest() != initial['sha256']:
        problems.append('historical_ledger_prefix_changed')
    old_total = [r['charged_total_seconds'] for r in old if 'charged_total_seconds' in r][-1]
    total = [r['charged_total_seconds'] for r in rows if 'charged_total_seconds' in r][-1]
    inherited = sum(r.get('inherited_charged_seconds', 0) for r in rows if r.get('event') == 'inheritance_seed')
    subsequent = sum(r.get('charged_seconds', 0) for r in rows)
    if inherited + subsequent != total:
        problems.append('inherited_seed_plus_subsequent_charges_mismatch')
    if old_total != INITIAL:
        problems.append('initial_total_differs_from_63112')
    indices = []
    for row in charges:
        path = Path(row.get('path', ''))
        try: index = int(path.name[1:])
        except ValueError: index = None
        if (index not in range(1, 5) or path != CAMPAIGN / f'a{index:02d}'
                or row.get('phase') != SCOPE or row.get('charged_seconds') != 1300):
            problems.append('unexpected_charge')
        indices.append(index)
    if indices != list(range(1, len(indices) + 1)):
        problems.append('charge_order_or_duplicate')
    if total != INITIAL + len(charges) * 1300:
        problems.append('charged_total_mismatch')
    if any('refund' in str(r.get('event', '')).lower() or r.get('charged_seconds', 0) < 0 for r in changes):
        problems.append('refund_or_negative_charge')
    path = HERE / 'group-reservation.json'
    reservation = read(path) if path.exists() else None
    if reservation:
        if reservation.get('scope') != SCOPE or reservation.get('remaining_reserved_seconds') != 0:
            problems.append('reservation_not_closed')
        if reservation.get('charged_seconds_from_this_group') != len(charges) * 1300:
            problems.append('reservation_charge_mismatch')
    elif charges:
        problems.append('charged_without_group_reservation')
    return dict(passed=not problems, failures=problems, historical_prefix=initial,
                historical_prefix_verified=hashlib.sha256(prefix).hexdigest() == initial['sha256'],
                ledger_now=identity(BASE / 'load-ledger.jsonl'), appended_rows=changes,
                charged_before=INITIAL, charged_now=total, new_charge_seconds=len(charges) * 1300,
                inherited_charged_seconds=inherited, subsequent_charged_seconds=subsequent,
                charged_arm_indices=indices, group_reservation=reservation,
                actual_group_reserved_seconds=5200 if reservation else 0,
                protected_seconds=14640, C64_reserved_seconds=1000,
                unreserved_seconds=86400-total-14640-1000, failed_costs_retained=True)


def process_audit():
    records = {}; parse_errors = []
    def collect(value, source):
        if isinstance(value, list):
            for item in value: collect(item, source)
        elif isinstance(value, dict):
            for key, pid in value.items():
                if key == 'pid' or key.endswith('_pid'):
                    created = value.get('create_time' if key == 'pid' else key[:-3] + 'create_time')
                    if isinstance(pid, int) and isinstance(created, (int, float)):
                        records.setdefault((pid, created), set()).add(str(source))
            for item in value.values():
                if isinstance(item, (dict, list)): collect(item, source)
    files = sorted((HERE / 'controller-processes').glob('*.json'))
    for pattern in ('dispatch.json', 'effective-supervisor.json', 'lifecycle-receipt.json',
                    'observer-layout-verification.json', 'observer-sidecar-verification.json',
                    'launch.json', 'window.json', 'service-*.json', '*process*.json'):
        files += sorted(CAMPAIGN.rglob(pattern))
    for path in sorted(set(files)):
        try: collect(read(path), path)
        except Exception as error: parse_errors.append(dict(path=str(path), error=repr(error)))
    for path in sorted(CAMPAIGN.rglob('resources.jsonl')):
        try:
            with path.open(encoding='utf-8') as stream:
                for line in stream:
                    if line.strip(): collect(json.loads(line).get('processes', []), path)
        except Exception as error: parse_errors.append(dict(path=str(path), error=repr(error)))
    states = []
    for (pid, created), sources in sorted(records.items()):
        try:
            process = psutil.Process(pid)
            state = 'ORIGINAL_ALIVE' if process.is_running() and abs(process.create_time()-created)<.001 else 'PID_REUSED_ORIGINAL_EXITED'
        except psutil.NoSuchProcess: state = 'ORIGINAL_EXITED_NO_SUCH_PID'
        except psutil.Error as error: state = 'UNKNOWN:' + repr(error)
        states.append(dict(pid=pid, create_time=created, state=state, sources=sorted(sources)))
    return dict(passed=not parse_errors and all(r['state'].startswith(('ORIGINAL_EXITED', 'PID_REUSED')) for r in states),
                read_only=True, processes=states, parse_errors=parse_errors,
                scope='Only exact PID/create_time identities from owned ep32 and resume17 controller receipts; no process is signalled.')


def arm_metrics(summary=None):
    arms = {}
    for index, label in enumerate(LABELS, 1):
        root = CAMPAIGN / f'a{index:02d}'
        activated = (root / 'dispatch.json').exists()
        state = read(root / 'result.json') if (root / 'result.json').exists() else {}
        data = (summary or {}).get('arms', {}).get(label)
        metrics = {f'{m}_{q}_ms':None for m in ('ttft', 'tpot') for q in ('mean','p50','p95','p99')}
        metrics.update(success_rps=None, fast_miss_ttft_p50_ms=None, fast_miss_tpot_p50_ms=None)
        if data:
            for m in ('ttft', 'tpot'):
                for q in ('mean','p50','p95','p99'):
                    metrics[f'{m}_{q}_ms'] = data['groups']['ALL'][m].get(q)
            for key in ('success_rps','fast_miss_ttft_p50_ms','fast_miss_tpot_p50_ms'):
                metrics[key] = data['metrics'].get(key)
        diagnostics = [r for r in (data or {}).get('guard_20s_diagnostics', []) if r['epoch']>=3]
        versions = sorted({v for r in diagnostics for v in r.get('observed_versions', [])})
        arms[label] = dict(state=state.get('state','ACTIVATED_UNRESOLVED' if activated else 'NOT_RUN'),
                           physical_root=str(root), activated=activated, actual_result=state or None,
                           metric_status='MEASURED' if data else 'UNKNOWN' if activated else 'NOT_RUN',
                           metrics=metrics, integrity_passed=(data or {}).get('integrity_passed'),
                           request_count=(data or {}).get('requests'),
                           native_issued_source_inferred=0 if not activated else None,
                           guard_after_60_seconds=dict(status='OBSERVED_QUERY_PROJECTION' if diagnostics else 'UNKNOWN',
                               visible_versions=versions, diagnostics=diagnostics,
                               complete_resident_state='UNKNOWN', publication_and_expiry_totals='UNKNOWN'),
                           unknowns=(data or {}).get('unknowns', ['No completed reporter summary; performance and model updates remain UNKNOWN.']))
    return arms


def resource_audit(admission):
    stock=read(HERE/'post-archive17-stock.json')
    gate=max(stock['logical_bytes'],stock['allocated_bytes'])
    total=gate+admission['full_group_forecast_bytes']
    samples=admission.get('stable_memory_samples',[])
    return dict(passed=gate==admission['gate_bytes'] and total+admission['projected_margin_bytes']==25769803776 and not stock['errors'],
                stock=identity(HERE/'post-archive17-stock.json'),root_rows=len(stock['roots']),
                unique_roots=len({str(Path(r['root']).resolve()).lower() for r in stock['roots']}),
                hardlink_alias_count=stock['hardlink_alias_count'],errors=stock['errors'],
                logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],gate_bytes=gate,
                full_group_forecast_bytes=admission['full_group_forecast_bytes'],forecast_total_bytes=total,
                original_24GiB_gate_bytes=25769803776,storage_margin_bytes=admission['projected_margin_bytes'],
                memory_required_bytes=admission['stable_required_bytes'],stable_sample_count=len(samples),
                first_available_bytes=samples[0]['available_bytes'] if samples else None,
                first_sample_deficit_bytes=max(0,admission['stable_required_bytes']-samples[0]['available_bytes']) if samples else None,
                stable_elapsed_seconds=admission.get('stable_seconds'),
                original_admission_note_is_generic=True,
                stable_status='FAIL_FAST_FIRST_SAMPLE' if samples and samples[0]['available_bytes']<admission['stable_required_bytes'] else 'SEE_ORIGINAL_RECEIPT',
                admission_failed=admission['verdict']['failures'])


def markdown(result):
    out = ['# 第17份归档与冻结ABBA收尾', '',
           f"状态：**{result['state']}**；裁决：**{result['adjudication']['decision']}**。B24继续保留。", '',
           '仅授权第17份原件无损归档；旧16份映射/归档/历史SHA不变。原路径读取前须恢复，恢复禁止覆盖已有文件。', '',
           f"第17份归档{result['archive17']['archive']['bytes']} B，SHA256 `{result['archive17']['archive']['sha256']}`；解压回核原文{result['archive17']['roundtrip_bytes']} B及SHA `{result['archive17']['roundtrip_sha256']}`通过，恢复映射/原mtime/删除前回执已持久保存后移除原件。", '',
           '| 臂 | 状态 | TTFT 均/P50/P95/P99 ms | TPOT 均/P50/P95/P99 ms/Mock单位 | 成功RPS | 快MISS TTFT/TPOT P50 ms |',
           '| --- | --- | --- | --- | --- | --- |']
    def show(v):return 'NOT_RUN' if v is None else str(v)
    for label, arm in result['arms'].items():
        m=arm['metrics'];tt='/'.join(show(m[f'ttft_{q}_ms']) for q in ('mean','p50','p95','p99'));tp='/'.join(show(m[f'tpot_{q}_ms']) for q in ('mean','p50','p95','p99'))
        out.append(f"| {label} | {arm['state']} | {tt} | {tp} | {show(m['success_rps'])} | {show(m['fast_miss_ttft_p50_ms'])}/{show(m['fast_miss_tpot_p50_ms'])} |")
    if result['adjudication'].get('pairs'):
        out += ['', '| 配对 | 七项指标 | 改善%（正值为改善） | 2%保护 |', '| --- | --- | ---: | --- |']
        for pair in result['adjudication']['pairs']:
            for name, metric in pair['metrics'].items():
                out.append(f"| {pair['control']}/{pair['candidate']} | {name} | {metric['improvement_pct']} | {metric['protection_pass']} |")
    else:out += ['', '两配对改善、七项保护、共同3%收益均NOT_EVALUATED/UNKNOWN；候选未获性能裁决，不能判为性能REJECT。缺失值保持null，未用0ms/0RPS填充。']
    out += ['', 'P50与快节点MISS见上表及两对七保护。60秒后模型更新仅报告SUMMARY中epoch≥3实际读取的可见版本/反馈；完整驻留、发布/过期总数仍UNKNOWN。', '']
    for label, arm in result['arms'].items():
        g=arm['guard_after_60_seconds']
        out.append(f"- {label}：{g['status']}；可见版本 {g['visible_versions']}；完整观测见result.json。")
    b=result['budget']
    admission=result.get('admission',{});samples=admission.get('stable_memory_samples',[])
    out += ['', f"重新准入实际库存gate {admission.get('gate_bytes')} B，加完整四臂{admission.get('full_group_forecast_bytes')} B，24GiB门内余量{admission.get('projected_margin_bytes')} B。", '']
    if samples:
        out += [f"30秒稳定内存准入首样本{samples[0]['available_bytes']} B，要求{admission.get('stable_required_bytes')} B；实际采样时长{admission.get('stable_seconds')}秒。首样本低于门槛即停止，未完成30秒稳定检查，不能记为通过。", '']
    out += [f"累计{b['charged_now']}/86400秒（历史继承{b['inherited_charged_seconds']}＋后续{b['subsequent_charged_seconds']}）；本组实际计费{b['new_charge_seconds']}秒，纸面预留{b['actual_group_reserved_seconds']}秒，当前活动预留0秒；保护14640秒、C64预留1000秒；未预留{b['unreserved_seconds']}秒。失败费用保留，不退款。", '',
            f"证据身份复核：{result['evidence']['passed']}；账本复核：{b['passed']}；自有精确进程退出复核：{result['cleanup']['passed']}。", '',
            f"最终准入失败项：{result.get('admission',{}).get('verdict',{}).get('failures',[])}。", '',
            '原FAILED_STARTUP组和eq32诊断数据保留。本次不追加实验、不改门槛，不推送/部署/操作MC或其他任务。Mock工作单位不代表真实模型token；单组ABBA不认证真实模型、跨轮稳定性或C64。', '']
    return '\n'.join(out)


def main():
    if OUT.exists() or any((HERE/name).exists() for name in ('RESULT.md','result.json','evidence-index.json')):
        raise FileExistsError('Never overwrite finalized outputs')
    independent=HERE/'audit-final-admission.json'
    if not independent.exists() or read(independent).get('passed') is not True:
        raise RuntimeError('Independent final admission audit must exist and pass before sealing')
    evidence=evidence_audit();budget=budget_audit();cleanup=process_audit()
    summary_path=HERE/'report/SUMMARY.json';verdict_path=HERE/'report/verdict-v2.json'
    summary=read(summary_path) if summary_path.exists() else None
    arms=arm_metrics(summary)
    verdict=read(verdict_path) if verdict_path.exists() else dict(decision='NOT_EVALUATED' if not any(a['activated'] for a in arms.values()) else 'INCONCLUSIVE',pairs=[],b24_retained=True,reason='Complete four-arm bounded reporter is unavailable')
    admission=read(HERE/'resource-admission.json') if (HERE/'resource-admission.json').exists() else {}
    result=dict(schema='resume17_final_result_v1',at_beijing=datetime.now(timezone(timedelta(hours=8))).isoformat(),
                state='COMPLETE' if summary else 'STOPPED_ACTIVATED_GROUP' if any(a['activated'] for a in arms.values()) else 'STOPPED_BEFORE_ACTIVATION',
                evidence=evidence,budget=budget,cleanup=cleanup,arms=arms,adjudication=verdict,
                admission=admission,resources=resource_audit(admission),archive17=read(HERE/'archive17/completion.json'),
                independent_admission_audit=identity(independent),b24_retained=True,candidate_conditionally_kept=verdict['decision']=='CONDITIONAL_KEEP',
                candidate_retention_scope='Only this frozen C32 Mock group; no baseline replacement',
                no_additional_experiments=True)
    result['closeout_verified']=evidence['passed'] and budget['passed'] and cleanup['passed'] and result['resources']['passed']
    OUT.mkdir()
    save('evidence-verification.json',evidence);save('budget-receipt.json',budget);save('process-cleanup.json',cleanup)
    save('resource-verification.json',result['resources'])
    save('final-metrics.json',dict(arms=arms,adjudication=verdict,b24_retained=True))
    save(HERE/'result.json',result)
    with (HERE/'RESULT.md').open('x',encoding='utf-8') as stream:
        stream.write(markdown(result));stream.flush();os.fsync(stream.fileno())
    records=[identity(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.lock']
    save(HERE/'evidence-index.json',dict(at_beijing=result['at_beijing'],artifacts=records,
         references=[identity(FROZEN/'preparation-readiness.json'),identity(FROZEN/'runner/plan.json'),identity(BASE/'load-ledger.jsonl')],
         note='Self-excluded index; no historical manifest is overwritten.'))
    print(json.dumps(dict(closeout_verified=result['closeout_verified'],decision=verdict['decision'],
                         state=result['state'],charged_now=budget['charged_now'],output=str(OUT))))
    if not result['closeout_verified']:raise SystemExit(2)


if __name__=='__main__':main()
