"""Offline closeout, executed only after the single authorized group terminates."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from collections import Counter
import argparse, gzip, hashlib, importlib.util, json, math, os, sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
PRIOR = BASE / 'c32-online-epochs-resume17-20261106'
FROZEN = BASE / 'c32-online-epochs-shortpath-20261106'
CAMPAIGN = BASE / 'ep32'
LEDGER = BASE / 'load-ledger.jsonl'
OUT = HERE / 'postrun'
LABELS = ('A1', 'B1', 'B2', 'A2')
CACHE = {}
STREAM_ERRORS = []


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def identity(path):
    path = Path(path)
    key = str(path.resolve()).lower()
    if key not in CACHE:
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        CACHE[key] = dict(bytes=path.stat().st_size, sha256=digest)
    return dict(path=str(path), **CACHE[key])


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def records_audit(rows):
    failures = []; prefix_records = []
    for row in rows:
        try:
            path = Path(row['path'])
            if path.resolve() == LEDGER.resolve():
                with path.open('rb') as stream: data = stream.read(row['bytes'])
                passed = len(data) == row['bytes'] and hashlib.sha256(data).hexdigest() == row['sha256']
                prefix_records.append(dict(expected=row, historical_prefix_verified=passed))
                if not passed: failures.append(dict(path=str(path), reason='historical_ledger_prefix_changed'))
            else:
                actual = identity(path)
                if actual['bytes'] != row['bytes'] or actual['sha256'] != row['sha256']:
                    failures.append(dict(expected=row, actual=actual))
        except Exception as error:
            failures.append(dict(path=row['path'], error=repr(error)))
    return dict(passed=not failures, count=len(rows), failures=failures,
                historical_ledger_prefix_records=prefix_records)


def immutable_evidence(binding):
    ready = read(FROZEN / 'preparation-readiness.json')
    plan = read(FROZEN / 'runner/plan.json')
    source = read(BASE / 'c32-online-epochs-candidate-20261106/source-identity.json')
    old = read(BASE / 'c32-online-epochs-execution-20261106/evidence-index.json')
    prior = read(PRIOR / 'evidence-index.json')
    supplement = read(PRIOR / 'evidence-index-supplement-01.json')
    archive = read(PRIOR / 'archive17/completion.json')
    protected_before = read(PRIOR / 'archive17/preserved-before.json')
    protected_after = read(PRIOR / 'archive17/preserved-after.json')
    checks = dict(
        execution_binding=records_audit(binding['artifacts']),
        frozen_preparation_682=records_audit(ready['frozen_artifacts']),
        frozen_runner_plan_dependencies=records_audit([
            dict(path=p, bytes=Path(p).stat().st_size, sha256=d) for p, d in plan['files'].items()]),
        candidate_453_and_normal_binary=records_audit(source['source_inputs'] + [source['binary']]),
        old_failed_group_217=records_audit(old['artifacts'] + old['references']),
        resume17_sealed_evidence=records_audit(prior['artifacts'] + prior['references']),
        resume17_supplement=records_audit([supplement['original_index']] + supplement['artifacts'] + supplement['references']),
        old16_archives_maps_original_SHA_87=records_audit(protected_before),
        archive17_and_durable_receipts=records_audit([
            row for row in archive.values() if isinstance(row, dict) and {'path','bytes','sha256'} <= row.keys()]))
    return dict(passed=all(c['passed'] for c in checks.values()) and protected_before == protected_after
                and not Path(archive['source']).exists(), checks=checks,
                original17_absent=not Path(archive['source']).exists(),
                old16_before_after_identical=protected_before == protected_after,
                archive17=archive['archive'], historical_failed_group_preserved=True)


def safety_audit():
    observation = read(HERE / 'memory-observation.json')
    samples = observation.get('samples', [])
    required = observation['required_bytes']
    recovered_at = next((i for i, row in enumerate(samples) if row['available_bytes'] >= required), None)
    observation_ok = (observation.get('passed') is True and observation.get('recovered') is True
        and observation.get('observation_attempt') == 1 and observation.get('interval_seconds') == 5
        and observation.get('maximum_seconds') == 600 and observation.get('limit_seconds') == 600
        and 0 <= observation['elapsed_seconds'] <= 600 and recovered_at == len(samples)-1
        and recovered_at is not None and len(samples) <= 121)
    admitted_path = HERE / 'resource-admission.json'
    admission = read(admitted_path) if admitted_path.exists() else None
    attempt_path = HERE / 'admission-attempt.json'
    marker = read(attempt_path) if attempt_path.exists() else None
    result = dict(observation_passed=observation_ok, observation=observation,
                  first_recovery_sample_index=recovered_at, one_admission_marker=marker,
                  admission=admission, no_observation_retry=observation.get('observation_attempt') == 1)
    if admission:
        stock = read(HERE / 'post-observation-stock.json')
        gate = max(stock['logical_bytes'], stock['allocated_bytes'])
        stable = admission.get('stable_memory_samples', [])
        result.update(stock=identity(HERE / 'post-observation-stock.json'),
            stock_root_rows=len(stock['roots']),
            stock_unique_roots=len({str(Path(r['root']).resolve()).lower() for r in stock['roots']}),
            stock_errors=stock['errors'], logical_bytes=stock['logical_bytes'],
            allocated_bytes=stock['allocated_bytes'], gate_bytes=gate,
            full_group_forecast_bytes=admission['full_group_forecast_bytes'],
            forecast_total_bytes=gate+admission['full_group_forecast_bytes'],
            storage_margin_bytes=admission['projected_margin_bytes'],
            stable_elapsed_seconds=admission.get('stable_seconds'),
            stable_sample_count=len(stable),
            stable_minimum_available_bytes=min((r['available_bytes'] for r in stable),default=None))
        stable_ok = (len(stable) == 7 and admission.get('stable_seconds',0) >= 30
                     and all(r['available_bytes'] >= admission['stable_required_bytes'] for r in stable))
        result['stable_memory_completed_pass'] = stable_ok
        result['passed'] = (observation_ok and marker is not None and marker.get('attempt') == 1
            and gate == admission['gate_bytes'] and not stock['errors']
            and gate+admission['full_group_forecast_bytes']+admission['projected_margin_bytes'] == 25769803776
            and (not admission['root_admitted'] or stable_ok))
    else:
        result['passed'] = observation_ok and marker is None
    return result


def assert_terminal():
    activated = []
    for index, label in enumerate(LABELS, 1):
        root = CAMPAIGN / f'a{index:02d}'
        if (root / 'dispatch.json').exists():
            activated.append(label)
            if not (root / 'result.json').exists() or read(root / 'result.json').get('state') not in ('complete','failed'):
                raise RuntimeError('Performance window has not terminated: '+label)
    reservation = HERE / 'group-reservation.json'
    if reservation.exists():
        row = read(reservation)
        if row.get('status') in ('reserved','running') or row.get('remaining_reserved_seconds') != 0:
            raise RuntimeError('Group reservation is not terminal')
    for path in (HERE / 'controller-processes').glob('*.json'):
        if read(path).get('state') != 'exited':
            raise RuntimeError('Controller wrapper has not terminated: '+str(path))
    return activated


def json_lines(path):
    with Path(path).open('rb') as stream: compressed=stream.read(2)==b'\x1f\x8b'
    opener=gzip.open if compressed else open
    with opener(path,'rt',encoding='utf-8') as stream:
        line_number=0
        while True:
            try:
                line=next(stream);line_number+=1
            except StopIteration:break
            except (EOFError,OSError,UnicodeError) as error:
                STREAM_ERRORS.append(dict(path=str(path),after_line=line_number,error=repr(error)));break
            if line.strip():
                try:yield json.loads(line)
                except json.JSONDecodeError as error:
                    STREAM_ERRORS.append(dict(path=str(path),line=line_number,error=repr(error)));break


def partial_analysis():
    """Describe only durable completed-record intersections; never repair aggregates."""
    destination=HERE/'partial-A1-analysis.json'
    if destination.exists():raise FileExistsError(destination)
    STREAM_ERRORS.clear()
    batch=CAMPAIGN/'a01/batches/c032-gateway';art=batch/'artifacts'
    window=read(batch/'window.json')
    if window.get('state')!='failed':raise RuntimeError('Partial analysis requires failed terminal A1')
    helpers=load('_memory_partial_frozen_stats',BASE/'c32-toolchain-fixed-20261106/reporting/report.py')
    raw={};raw_duplicates=0;raw_files=[]
    for path in sorted((art/'raw_records').glob('*.jsonl')):
        count=0
        for row in json_lines(path):
            count+=1;meta=row.get('metadata',{});uid=meta.get('x_request_id')
            done=any(packet.get('value')=='[DONE]' for response in row.get('responses',[]) for packet in response.get('packets',[]))
            if uid in raw:raw_duplicates+=1
            raw[uid]=dict(http=row.get('status'),done_marker=done,
                native_end_ns=meta.get('request_end_ns'),cancelled=meta.get('was_cancelled'),
                error_field_present=bool(row.get('error') or row.get('errors')))
        raw_files.append(dict(**identity(path),records=count,encoding='gzip_magic_not_extension'))
    ends={};end_duplicates=0;end_files=[];statuses=[]
    for path in sorted((art/'native-record-end-v1').glob('native-end-*.jsonl')):
        count=0
        for row in json_lines(path):
            count+=1;uid=row.get('client_uuid')
            if uid in ends:end_duplicates+=1
            ends[uid]=row
        end_files.append(dict(**identity(path),records=count))
    for path in sorted((art/'native-record-end-v1').glob('*.status.json')):statuses.append(dict(path=str(path),status=read(path)))
    values={key:[] for key in ('ttft','tpot','request_latency')};export_ids=set();http=Counter();cache=Counter();processed_count=0;duplicates=0;completed=0
    exported=art/'profile_export.jsonl'
    if exported.exists():
        for row in json_lines(exported):
            processed_count+=1;meta=row.get('metadata',{});uid=meta.get('x_request_id');trace=row.get('trace_data',{});metrics=row.get('metrics',{})
            if uid in export_ids:duplicates+=1
            export_ids.add(uid);http[str(trace.get('response_status_code','UNKNOWN'))]+=1
            cache[str((trace.get('response_headers') or {}).get('X-Cache-Status','UNKNOWN'))]+=1
            rr=raw.get(uid,{});end=ends.get(uid,{})
            closed=(rr.get('http')==200 and rr.get('done_marker') is True and not rr.get('error_field_present')
                and isinstance(rr.get('native_end_ns'),int) and rr['native_end_ns']>0 and rr.get('cancelled') is False
                and trace.get('response_status_code')==200 and end.get('complete_native_SSE_marker') is True
                and end.get('error_present') is False and end.get('cancelled') is False)
            if not closed:continue
            completed+=1
            for name,key in (('ttft','time_to_first_token'),('tpot','inter_token_latency'),('request_latency','request_latency')):
                value=metrics.get(key,{}).get('value')
                if isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value):values[name].append(value)
    failure=read(batch/'live-inventory-failure.json');snapshot=failure['last_snapshot']
    start=datetime.fromisoformat(window['benchmark_started_at_utc']);finish=datetime.fromisoformat(window['finished_at_utc'])
    result=dict(schema='failed_A1_partial_completed_records_v1',state='PARTIAL_UNACCEPTED',
        official_native_metrics_available=False,integrity_passed=False,
        missing_standard_aggregates=[name for name in ('profile_export_aiperf.json','profile_export_raw.jsonl') if not (art/name).exists()],
        arm='A1',configuration='A_original_DG22P_frozen',window=window,
        wall_seconds_benchmark_start_to_terminal=(finish-start).total_seconds(),planned_issue_seconds=600,
        wall_interval_is_not_exact_issuance_duration=True,
        total_native_issued_requests=None,total_native_completed_requests=None,total_native_errors=None,
        distinct_durable_request_ID_lower_bound=len(export_ids|set(raw)|set(ends)),
        native_export_processed_records=processed_count,native_export_unique_IDs=len(export_ids),native_export_duplicates=duplicates,
        raw_record_files=raw_files,raw_unique_IDs=len(raw),raw_duplicates=raw_duplicates,
        end_record_files=end_files,end_unique_IDs=len(ends),end_duplicates=end_duplicates,
        completed_subset_intersection_records=completed,
        completed_subset_rule='processed export + raw HTTP200 positive native end and DONE + complete nonerror noncancelled SSE observer marker',
        partial_completed_subset_latency_ms={k:helpers.stats(v) for k,v in values.items()},
        subset_population_excludes='All unfinished, absent, unjoined, cancelled or missing durable records; not an accepted all-request population.',
        native_export_HTTP_status_counts=dict(http),native_export_cache_status_counts=dict(cache),
        official_success_RPS=None,descriptive_RPS_not_calculated_without_accepted_native_denominator=True,
        observer_sidecar_statuses=statuses,observer_closed_and_accepted=all(r['status'].get('closed') is True and r['status'].get('accepted') is True for r in statuses) if statuses else False,
        inventory_failure=dict(reason=failure['reason'],attempts=failure['attempts'],scan_seconds=snapshot['scan_seconds'],
            complete_logical_bytes=snapshot['logical_bytes'],complete_allocated_bytes=snapshot['allocated_bytes'],complete_gate_bytes=snapshot['gate_bytes'],
            partial_logical_bytes=snapshot.get('partial_logical_bytes'),partial_allocated_bytes=snapshot.get('partial_allocated_bytes'),
            error_count=len(snapshot['errors']),errors=snapshot['errors'],
            interpretation='Dynamic Qdrant SST/log paths disappeared before stat. Compaction is consistent with the observation but is not a confirmed root cause. Partial bytes are not a complete inventory.'),
        source_identities=dict(processed_export=identity(exported) if exported.exists() else None,
            window=identity(batch/'window.json'),inventory_failure=identity(batch/'live-inventory-failure.json'),stats_helper=identity(BASE/'c32-toolchain-fixed-20261106/reporting/report.py')),
        stream_decode_errors=list(STREAM_ERRORS),record_counts_are_complete_decodable_line_lower_bounds=True,
        guard_after_60_seconds=dict(A1='Frozen A only; partial group has no accepted model-state summary.',B1='NOT_RUN',B2='NOT_RUN',candidate_model_updates='UNKNOWN_NOT_RUN'))
    save(destination,result)
    print(json.dumps(dict(partial_analysis=str(destination),processed_records=processed_count,completed_subset=completed,
        raw_records=sum(r['records'] for r in raw_files),native_end_records=sum(r['records'] for r in end_files),inventory_errors=len(snapshot['errors']))))
    return result


def actual_metrics(summary, legacy):
    arms = legacy.arm_metrics(summary)
    for index, label in enumerate(LABELS, 1):
        arm = arms[label]
        data = (summary or {}).get('arms', {}).get(label)
        if not data and arm['activated']:
            native = CAMPAIGN / f'a{index:02d}/batches/c032-gateway/artifacts/profile_export_aiperf.json'
            if native.exists():
                raw = read(native)
                for m, key in (('ttft','time_to_first_token'),('tpot','inter_token_latency')):
                    for q in ('mean','p50','p95','p99'):
                        arm['metrics'][f'{m}_{q}_ms'] = raw.get(key,{}).get('avg' if q=='mean' else q)
                arm['metrics']['success_rps'] = raw.get('request_throughput',{}).get('avg')
                arm['partial_native_metric_source'] = identity(native)
                arm['metric_status'] = 'PARTIAL_NATIVE_UNVALIDATED'
        diagnostics = (data or {}).get('guard_20s_diagnostics', [])
        before = {v for r in diagnostics if r['epoch'] < 3 for v in r.get('observed_versions', [])}
        after = {v for r in diagnostics if r['epoch'] >= 3 for v in r.get('observed_versions', [])}
        arm['guard_after_60_seconds'].update(
            newly_seen_query_versions_after_60s=sorted(after-before),
            accepted_feedback_after_60s='UNKNOWN' if not diagnostics else {
                str(r['epoch']): r.get('observation_reasons',{}) for r in diagnostics if r['epoch']>=3},
            newly_seen_is_not_proof_of_publication_time=True)
        if data:
            arm['reporter_issues']=data.get('issues')
            arm['groups']=data.get('groups')
            arm['HIT_verdicts']=data.get('HIT_verdicts')
            arm['guard_denominators']=data.get('guard_denominators')
    return arms


def percent_change(a, b):
    try:
        with localcontext() as context:
            context.prec=40
            left,right=Decimal(str(a)),Decimal(str(b))
            if not left.is_finite() or not right.is_finite() or left<=0:return None
            return str((right/left-1)*100)
    except (InvalidOperation,TypeError,ValueError):return None


def adjudication(summary, arms):
    directory=BASE/'c32-online-epochs-abba-20261106/adjudication'
    frozen=read(directory/'freeze-v2.json')
    for row in frozen['artifacts']:
        if identity(directory/row['name'])['sha256']!=row['sha256']:
            raise RuntimeError('Frozen v2 adjudicator identity changed')
    evaluator=load('_memory_resume_exact_verdict',directory/'adjudicate.py')
    values=summary['arms'] if summary else arms
    actual=evaluator.evaluate({'arms':{k:dict(integrity_passed=v.get('integrity_passed') is True,metrics=v['metrics']) for k,v in values.items()}})
    if summary:
        reported=read(HERE/'report/verdict-v2.json')
        if actual!=reported:raise RuntimeError('Frozen v2 recomputation differs from reporter verdict')
    return actual


def cleanup_audit(legacy):
    result=legacy.process_audit();known={(r['pid'],r['create_time']) for r in result['processes']};extra={}
    def collect(value,path):
        if isinstance(value,list):
            for item in value:collect(item,path)
        elif isinstance(value,dict):
            if isinstance(value.get('pid'),int) and isinstance(value.get('create_time'),(int,float)):
                extra.setdefault((value['pid'],value['create_time']),set()).add(str(path))
            for item in value.values():
                if isinstance(item,(dict,list)):collect(item,path)
    for name in ('closed.json','role-closed.json','*.status.json'):
        for path in CAMPAIGN.rglob(name):collect(read(path),path)
    for path in CAMPAIGN.rglob('lifecycle.jsonl'):
        for row in json_lines(path):collect(row,path)
    for (pid,created),sources in sorted(extra.items()):
        if (pid,created) in known:continue
        try:
            process=legacy.psutil.Process(pid)
            state='ORIGINAL_ALIVE' if process.is_running() and abs(process.create_time()-created)<.001 else 'PID_REUSED_ORIGINAL_EXITED'
        except legacy.psutil.NoSuchProcess:state='ORIGINAL_EXITED_NO_SUCH_PID'
        except legacy.psutil.Error as error:state='UNKNOWN:'+repr(error)
        result['processes'].append(dict(pid=pid,create_time=created,state=state,sources=sorted(sources)))
    result['passed']=result['passed'] and all(r['state'].startswith(('ORIGINAL_EXITED','PID_REUSED')) for r in result['processes'])
    return result


def markdown(result):
    budget=result['budget'];safety=result['safety'];verdict=result['adjudication'];arms=result['arms']
    out=['# 内存恢复观察与唯一冻结ABBA结果','',
        f"状态：**{result['state']}**；冻结v2裁决：**{verdict['decision']}**。B24继续保留。",'',
        f"一次只读观察共{safety['observation']['observations_count']}个样本，持续{safety['observation']['elapsed_seconds']}秒，首次恢复样本即结束观察。只有一次完整准入；30秒稳定内存通过为{safety.get('stable_memory_completed_pass','NOT_RUN')}。",'']
    if result.get('partial_A1'):
        partial=result['partial_A1'];failure=partial['inventory_failure'];stats=partial['partial_completed_subset_latency_ms']
        out += ['A1在原生benchmark启动至终态的508.681854秒wall区间失败；该区间包含失败终止清理，不是发出窗口或RPS分母。未完成600秒，B1/B2/A2均NOT_RUN，未重试。','',
            f"失败为{failure['reason']}，一次扫描{failure['scan_seconds']}秒记录{failure['error_count']}个Qdrant payload_index .sst/.log文件stat时FileNotFoundError2；完整logical/allocated/gate均null。部分字节不能证明持续容量门通过，也未证实超过容量门。动态文件消失与compaction相符仅为推断，根因未确认。",'',
            f"已持久完整解码行：processed export {partial['native_export_processed_records']}；两个raw文件合计{sum(r['records'] for r in partial['raw_record_files'])}；SSE end记录{sum(r['records'] for r in partial['end_record_files'])}。三方完成交集{partial['completed_subset_intersection_records']}条。全部已发/已完成/错误总数UNKNOWN，不能将残存记录数当完整计数。",'',
            '| PARTIAL_UNACCEPTED完成交集描述统计 | 均值 | P50 | P95 | P99 |', '| --- | ---: | ---: | ---: | ---: |']
        for metric in ('ttft','tpot','request_latency'):
            row=stats[metric];out.append('| '+metric+' ms | '+' | '.join(str(row.get(q)) for q in ('mean','p50','p95','p99'))+' |')
        out += ['', f"统计仅含{partial['completed_subset_intersection_records']}条已导出、raw有HTTP200/DONE、observer完成标记的交集；不含未完成/缺失/未匹配请求。gzip/JSON流完整性错误{len(partial['stream_decode_errors'])}项保留。以上不是可验收的全请求指标。",'',
            '正式TTFT/TPOT/RPS与快节点MISS P50不可验收；无标准profile_export_aiperf.json及合并raw聚合，RPS保持UNKNOWN。两个observer status closed/accepted未通过。', '',
            '按冻结v2因完整性/指标缺失裁决INCONCLUSIVE，两配对改善和七保护NOT_EVALUATED；候选online_epochs未运行，不能判为性能REJECT。P50只有上列失败A1完成子集描述值。60秒后仅A frozen运行，B模型更新UNKNOWN_NOT_RUN，没有完整模型query汇总。','']
    elif result['activated_arms']:
        out += ['| 臂 | 状态 | TTFT均/P50/P95/P99 ms | TPOT均/P50/P95/P99 ms/Mock单位 | 成功RPS | 快MISS TTFT/TPOT P50 ms |',
                '| --- | --- | --- | --- | --- | --- |']
        def value(v):return 'UNKNOWN' if v is None else str(v)
        for label,arm in arms.items():
            m=arm['metrics'];tt='/'.join(value(m[f'ttft_{q}_ms']) for q in ('mean','p50','p95','p99'));tp='/'.join(value(m[f'tpot_{q}_ms']) for q in ('mean','p50','p95','p99'))
            out.append(f"| {label} | {arm['state']} | {tt} | {tp} | {value(m['success_rps'])} | {value(m['fast_miss_ttft_p50_ms'])}/{value(m['fast_miss_tpot_p50_ms'])} |")
        out += ['', '| 配对 | 保护指标 | B相对A改善%（正为改善） | 2%保护 |', '| --- | --- | ---: | --- |']
        for pair in verdict.get('pairs',[]):
            for metric,row in pair['metrics'].items():
                out.append(f"| {pair['control']}/{pair['candidate']} | {metric} | {row['improvement_pct']} | {row['protection_pass']} |")
        out += ['', f"共同达到3%的主收益：{verdict.get('common_primary_gains',[])}；两对共同违反的保护：{verdict.get('same_protection_failures',[])}。",'',
                'A2相对A1漂移（正值表示A2数值更大；披露而不新增漂移门）：','']
        for name,change in result['A2_relative_to_A1_change_pct'].items():out.append(f"- {name}：{value(change)}%")
        out += ['', 'P50与快MISS实际值和两对保护均列于上表。60秒后只使用实际决策query读取投影，新增可见版本不等于发布时刻；未读取完整驻留/发布/过期总数保持UNKNOWN。','']
        for label,arm in arms.items():
            guard=arm['guard_after_60_seconds']
            out.append(f"- {label}：{guard['status']}；可见版本{guard['visible_versions']}；60秒后新见版本{guard['newly_seen_query_versions_after_60s']}。")
    else:
        out += ['没有臂激活；本报告仅交观察、资源和预算结果。性能、配对保护和模型更新NOT_EVALUATED/UNKNOWN。','']
    out += ['', f"累计{budget['charged_now']}/86400秒；本组实际预留{budget['actual_group_reserved_seconds']}秒、实际计费{budget['new_charge_seconds']}秒，终态活动预留0秒。保护14640秒和C64预留1000秒不动，未预留{budget['unreserved_seconds']}秒。历史继承{budget['inherited_charged_seconds']}＋后续实际计费{budget['subsequent_charged_seconds']}；失败费用保留，不退款。",'',
            f"身份保护复核{result['evidence']['passed']}；精确进程退出复核{result['cleanup']['passed']}；账本复核{budget['passed']}。完整原生字段、逐请求及20秒/cell/配对表见report目录，未知值不补0。",'',
            '旧FAILED_STARTUP组、eq32诊断、第17份归档及旧16份恢复映射/历史SHA保留。旧原路径需恢复后读取，恢复禁止覆盖已有文件。Mock单位不是模型token，单组不证明真实模型、跨轮稳定性或C64。', '',
            '按冻结规则裁决后收尾，不追加优化实验，不推送、部署或操作MC及其他任务。','']
    return '\n'.join(out)


def main():
    if OUT.exists() or any((HERE/name).exists() for name in ('RESULT.md','result.json','evidence-index.json')):
        raise FileExistsError('Never overwrite a finalized result')
    activated=assert_terminal()
    independent=HERE/'audit-failed-A1.json'
    if activated and read(CAMPAIGN/'a01/result.json').get('state')=='failed':
        if not independent.exists() or read(independent).get('passed') is not True:
            raise RuntimeError('Independent failed-A1 audit must pass before sealing')
    binding=read(HERE/'execution-binding.json')
    legacy=load('_memory_resume_closeout_helpers',PRIOR/'finalize.py')
    legacy.HERE=HERE;legacy.OUT=OUT;legacy.SCOPE=binding['scope']
    evidence=immutable_evidence(binding);budget=legacy.budget_audit();cleanup=cleanup_audit(legacy);safety=safety_audit()
    if any(r['state']=='ORIGINAL_ALIVE' or r['state'].startswith('UNKNOWN') for r in cleanup['processes']):
        raise RuntimeError('Owned process cleanup requires resolution before sealing')
    summary_path=HERE/'report/SUMMARY.json'
    summary=read(summary_path) if summary_path.exists() else None
    arms=actual_metrics(summary,legacy) if activated else {}
    partial=read(HERE/'partial-A1-analysis.json') if (HERE/'partial-A1-analysis.json').exists() else None
    if partial:
        arms['A1']['integrity_passed']=False
        arms['A1']['partial_completed_subset_latency_ms']=partial['partial_completed_subset_latency_ms']
        arms['A1']['partial_analysis_source']=identity(HERE/'partial-A1-analysis.json')
        arms['A1']['metric_status']='PARTIAL_UNACCEPTED_OFFICIAL_METRICS_UNKNOWN'
    verdict=adjudication(summary,arms) if activated else dict(decision='NOT_EVALUATED',pairs=[],b24_retained=True)
    drift={k:percent_change(arms['A1']['metrics'][k],arms['A2']['metrics'][k]) for k in arms['A1']['metrics']} if arms else {}
    complete=bool(summary) and all(arm['state']=='complete' for arm in arms.values())
    result=dict(schema='online_epochs_memory_resume_final_v1',scope=binding['scope'],
        at_beijing=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        state='COMPLETE' if complete else 'STOPPED_ACTIVATED_GROUP' if activated else 'STOPPED_BEFORE_ACTIVATION',
        activated_arms=activated,execution_binding=identity(HERE/'execution-binding.json'),
        evidence=evidence,budget=budget,cleanup=cleanup,safety=safety,arms=arms,partial_A1=partial,
        independent_failed_A1_audit=identity(independent) if independent.exists() else None,
        adjudication=verdict,A2_relative_to_A1_change_pct=drift,b24_retained=True,
        candidate_conditionally_kept=verdict['decision']=='CONDITIONAL_KEEP',
        candidate_retention_scope='This single frozen C32 Mock group only; B24 retained',
        no_additional_experiment=True)
    result['closeout_verified']=all(v['passed'] for v in (evidence,budget,cleanup,safety))
    OUT.mkdir()
    for name,value in (('evidence-verification',evidence),('budget-receipt',budget),('process-cleanup',cleanup),('safety-observation-admission',safety)):
        save(OUT/(name+'.json'),value)
    if activated:save(OUT/'final-metrics.json',dict(arms=arms,adjudication=verdict,A2_relative_to_A1_change_pct=drift))
    save(HERE/'result.json',result)
    with (HERE/'RESULT.md').open('x',encoding='utf-8') as stream:
        stream.write(markdown(result));stream.flush();os.fsync(stream.fileno())
    artifacts=[identity(path) for path in sorted(HERE.rglob('*')) if path.is_file() and '__pycache__' not in path.parts and path.suffix!='.lock']
    save(HERE/'evidence-index.json',dict(at_beijing=result['at_beijing'],artifacts=artifacts,
         references=[identity(FROZEN/'preparation-readiness.json'),identity(FROZEN/'runner/plan.json'),identity(LEDGER)],
         historical_ledger_prefix_semantics=True,self_excluded=True))
    print(json.dumps(dict(closeout_verified=result['closeout_verified'],state=result['state'],
                         decision=verdict['decision'],charged_now=budget['charged_now'],output=str(HERE))))
    if not result['closeout_verified']:raise SystemExit(2)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--partial-only',action='store_true');args=parser.parse_args()
    if args.partial_only:partial_analysis()
    else:main()
