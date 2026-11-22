"""Exclusive repair closeout; never starts services, load, admission or billing."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter
import ctypes, hashlib, importlib.util, json, os, sys, time
import psutil

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;BASE=HERE.parent;OUT=HERE/'postrun'
PRIOR=BASE/'c32-online-epochs-memory-resume-20261106'
ARCHIVE=BASE/'c32-online-epochs-resume17-20261106'
SHORT=BASE/'c32-online-epochs-shortpath-20261106'
OWNER=BASE/'ir32/d01';DIAG=HERE/'diagnostic';LEDGER=BASE/'load-ledger.jsonl'
FORECAST=2924431086;GATE=24*1024**3;TAIL_ALLOWANCE=64*1024**2
CACHE={};TAIL_FILES=[];TAIL_ACTIVE=False


class TailStandard(ctypes.Structure):
    _fields_=[('allocation',ctypes.c_longlong),('end',ctypes.c_longlong),('links',ctypes.c_ulong),
              ('delete_pending',ctypes.c_ubyte),('directory',ctypes.c_ubyte)]


def tail_metadata(scanner,path,expected_bytes):
    kernel=scanner._kernel();handle=scanner._open(kernel,Path(path),pin=True)
    try:
        witness=scanner._witness(kernel,handle,Path(path))
        info=scanner._query(kernel,handle,1,TailStandard)
        if (witness['kind']!='file' or witness['reparse'] or info.directory or info.delete_pending
                or info.end!=expected_bytes or info.allocation<0):
            raise RuntimeError('Finalization receipt identity/type/length drift: '+str(path))
        return dict(path=str(path),logical_bytes=int(info.end),allocated_bytes=int(info.allocation),
                    identity=witness['identity'],kind=witness['kind'],reparse=witness['reparse'],
                    hardlink_count=int(info.links),delete_pending=bool(info.delete_pending),
                    expected_written_bytes=expected_bytes,same_handle_metadata=True)
    finally:kernel.CloseHandle(handle)


def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def optional(path,default=None):return read(path) if Path(path).exists() else default
def identity(path):
    path=Path(path);key=str(path.resolve()).lower()
    if key not in CACHE:
        with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        CACHE[key]=dict(bytes=path.stat().st_size,sha256=digest)
    return dict(path=str(path),**CACHE[key])
def save(path,value):
    raw=(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8')
    if TAIL_ACTIVE and sum(r['logical_bytes'] for r in TAIL_FILES)+len(raw)>TAIL_ALLOWANCE//2:
        raise RuntimeError('Closeout receipts exceed their included64MiB allowance')
    with Path(path).open('xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    if TAIL_ACTIVE:TAIL_FILES.append(dict(path=str(path),logical_bytes=len(raw)))
    return len(raw)
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module;spec.loader.exec_module(module);return module
def records(rows):
    failures=[];prefixes=[]
    for row in rows:
        try:
            path=Path(row['path'])
            if path.resolve()==LEDGER.resolve():
                with path.open('rb') as stream:data=stream.read(row['bytes'])
                passed=len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
                prefixes.append(dict(path=str(path),bytes=row['bytes'],verified=passed))
                if not passed:failures.append(row)
            else:
                actual=identity(path)
                if any(actual[k]!=row[k] for k in ('bytes','sha256')):failures.append(dict(expected=row,actual=actual))
        except Exception as error:failures.append(dict(path=row['path'],error=repr(error)))
    return dict(passed=not failures,count=len(rows),failures=failures,ledger_prefixes=prefixes)


def historical_evidence(initial):
    source=read(BASE/'c32-online-epochs-candidate-20261106/source-identity.json')
    preparation=read(SHORT/'preparation-readiness.json')
    old=read(BASE/'c32-online-epochs-execution-20261106/evidence-index.json')
    previous=read(PRIOR/'evidence-index.json');supplement=read(PRIOR/'evidence-index-supplement-01.json')
    archive=read(ARCHIVE/'archive17/completion.json')
    race_path=BASE/'c32-online-epochs-abba-20261106/race/race-result.json';race=read(race_path)
    checks=dict(initial_twelve_preserved=records(initial['preserved_files']),
        candidate453_and_normal_binary=records(source['source_inputs']+[source['binary']]),
        shortpath682=records(preparation['frozen_artifacts']),old_failed217=records(old['artifacts']+old['references']),
        prior_failed_group_index=records(previous['artifacts']+previous['references']),
        prior_group_supplement=records([supplement['original_index']]+supplement['artifacts']+supplement['references']),
        old16_archives_mappings_SHA87=records(read(ARCHIVE/'archive17/preserved-before.json')),
        archive17_and_durable_receipts=records([r for r in archive.values() if isinstance(r,dict) and {'path','bytes','sha256'}<=r.keys()]),
        successful_windows_race_sources=records(race['source_checks']))
    race_ok=race.get('verdict')=='PASS' and race.get('negative_control_DATA_RACE_observed') is True
    return dict(passed=all(r['passed'] for r in checks.values()) and race_ok and not Path(archive['source']).exists(),
        checks=checks,race_reused=identity(race_path),race_PASS_and_negative_control_verified=race_ok,
        race_rerun=False,shortpath_diagnostic_rerun=False,archive_original17_absent=not Path(archive['source']).exists())


def old_A1_facts():
    result=read(PRIOR/'result.json');partial=read(PRIOR/'partial-A1-analysis.json')
    batch=BASE/'ep32/a01/batches/c032-gateway'
    drain=read(batch/'dual-backend-quiescence.json');audit=read(PRIOR/'audit-failed-A1.json')
    return dict(state=read(BASE/'ep32/a01/result.json')['state'],window_failure=read(batch/'window.json')['failure'],
        old_35_inventory_errors=partial['inventory_failure']['errors'],full_inventory_fields_remain_null=True,
        root_cause_status='Observed stat-time disappearance; Qdrant compaction remains inference only.',
        drain_before_stop_passed=drain.get('passed') is True and drain.get('before_stop') is True,
        formal_export_missing=partial['missing_standard_aggregates'],gzip_stream_errors=partial['stream_decode_errors'],
        processed_records=partial['native_export_processed_records'],raw_record_count=sum(r['records'] for r in partial['raw_record_files']),
        end_record_count=sum(r['records'] for r in partial['end_record_files']),
        observer_closed_and_accepted=partial['observer_closed_and_accepted'],
        prior34_process_exit_evidence=result['cleanup'],independent_failure_audit=identity(PRIOR/'audit-failed-A1.json'),
        old_adjudication=result['adjudication']['decision'],B1_B2_A2='NOT_RUN',old_group_resume_allowed=False)


def validation_facts(binding):
    scanner=read(HERE/'scanner-tests-01.json');retry=read(HERE/'retry-tests-final.json');tests=read(HERE/'binding-tests-01.json')
    timing=read(HERE/'full-inventory-timing.json')
    design=read(HERE/'audit-binding-design.json')
    checks=dict(binding_six_source_identities=records(binding['artifacts']),
                scanner_source_and_test=records([scanner['source'],scanner['test_source']]),
                retry_source_and_tests=records(retry['artifacts']),
                binding_test_artifacts=records(tests['artifacts']))
    return dict(passed=all(r['passed'] for r in checks.values()) and scanner['passed'] and retry.get('passed') is True
        and tests['passed'] and design['passed'] and timing['passed'] and timing['full_static_parity'],checks=checks,
        scanner_tests=dict(count=scanner['tests_run'],passed=scanner['passed'],receipt=identity(HERE/'scanner-tests-01.json')),
        retry_tests=dict(expected_count=16,result=retry,receipt=identity(HERE/'retry-tests-final.json')),
        binding_tests=dict(count=tests['tests_run'],passed=tests['passed'],receipt=identity(HERE/'binding-tests-01.json')),
        timing=timing,binding_design=identity(HERE/'audit-binding-design.json'),
        scanner_coherent_record=True,typed_default_deny_retry=True,all_original_stopping_limits_unchanged=True)


def budget_facts(initial,diagnostic):
    data=LEDGER.read_bytes();old=initial['initial_ledger'];prefix=data[:old['bytes']]
    rows=[json.loads(line) for line in data.decode('utf-8-sig').splitlines() if line.strip()]
    changes=[json.loads(line) for line in data[old['bytes']:].decode('utf-8').splitlines() if line.strip()]
    seed=sum(r.get('inherited_charged_seconds',0) for r in rows if r.get('event')=='inheritance_seed')
    later=sum(r.get('charged_seconds',0) for r in rows);total=[r['charged_total_seconds'] for r in rows if 'charged_total_seconds' in r][-1]
    charges=[r for r in changes if r.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION'];amount=sum(r.get('charged_seconds',0) for r in charges)
    issues=[]
    if len(prefix)!=old['bytes'] or hashlib.sha256(prefix).hexdigest()!=old['sha256']:issues.append('old_ledger_prefix_changed')
    if initial['charged_before']!=64412 or total!=seed+later or total!=64412+amount:issues.append('charged_total_mismatch')
    if amount not in (0,250) or len(charges)!=(1 if amount else 0):issues.append('diagnostic_charge_mismatch')
    if any(r.get('path')!=str(OWNER) or r.get('phase')!='qdrant_payload_index_dynamic_inventory_v3_single_v1' or r.get('charged_seconds')!=250 for r in charges):issues.append('unexpected_charge_scope')
    if any(r.get('charged_seconds',0)<0 or 'refund' in str(r.get('event','')).lower() for r in changes):issues.append('refund_or_negative_charge')
    reservations=[r for r in changes if r.get('event')=='GROUP_RESERVED']
    closed=[r for r in changes if r.get('event')=='GROUP_RESERVATION_CLOSED']
    if len(reservations)!=len(closed) or len(reservations)>1:issues.append('unclosed_or_repeated_reservation')
    if diagnostic.get('new_charge_seconds')!=amount or diagnostic.get('remaining_reserved_seconds')!=0:issues.append('diagnostic_final_budget_receipt_mismatch')
    return dict(passed=not issues,issues=issues,initial_ledger=old,ledger_now=identity(LEDGER),append_rows=changes,
        inherited_seed_seconds=seed,subsequent_charged_seconds=later,charged_before=64412,charged_total_seconds=total,
        diagnostic_actual_charge_seconds=amount,diagnostic_paper_reserved_seconds=250 if reservations else 0,
        active_reserved_seconds=0,protected_seconds=14640,C64_reserved_seconds=1000,
        unreserved_seconds=86400-total-14640-1000,hypothetical_full_ABBA5200_balance_seconds=86400-total-14640-1000-5200,
        future_ABBA_reserved_seconds=0,failed_costs_retained=True)


def diagnostic_facts(result):
    turnover=optional(DIAG/'turnover-result.json',{});scans=optional(DIAG/'scanner-result.json',{})
    samples=scans.get('scan_coverage',[]);real_turnover=turnover.get('created_then_disappeared',0)>0
    overlap=any(r.get('target_created_then_disappeared_during_scan',0)>0 for r in samples)
    full_results=[]
    for index in (1,2):
        path=DIAG/f'full-roots-{index}.json';snapshot=optional(path,{})
        valid=bool(snapshot.get('complete') is True and snapshot.get('integrity_passed') is True and snapshot.get('errors')==[]
                   and type(snapshot.get('logical_bytes')) is int and type(snapshot.get('allocated_bytes')) is int
                   and snapshot.get('gate_bytes')==max(snapshot['logical_bytes'],snapshot['allocated_bytes']))
        full_results.append(dict(index=index,complete_snapshot_valid=valid,source=identity(path),
            scan_seconds=snapshot.get('scan_seconds'),retry_elapsed_seconds=snapshot.get('retry_elapsed_seconds'),
            retry_attempts=snapshot.get('retry_attempts'),roots=len(snapshot.get('roots',[]))))
    full=(scans.get('completed_full_scans')==2 and not scans.get('errors') and not scans.get('thread_still_alive')
          and all(r['complete_snapshot_valid'] for r in full_results))
    adequate=bool(real_turnover and overlap and full and not turnover.get('errors'))
    own_history=[]
    with (DIAG/'own-inventory.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            if line.strip():own_history.append(json.loads(line))
    failed=[r for r in own_history if r.get('event')=='scan' and r.get('original_inventory',{}).get('errors')]
    failed_details=[]
    for row in failed:
        snapshot=row['original_inventory'];errors=snapshot['errors'];causes=Counter(e['cause'] for e in errors)
        failed_details.append(dict(poll=row.get('poll'),attempt=row.get('attempt'),scan_seconds=snapshot['scan_seconds'],
            collector_elapsed_seconds=row.get('elapsed_seconds'),error_count=len(errors),unique_error_paths=len({e['path'] for e in errors}),
            cause_counts=dict(causes),unique_paths_by_cause={c:sorted({e['path'] for e in errors if e['cause']==c}) for c in causes},
            original_error_rows=errors,original_snapshot=snapshot,
            complete_fields_are_null=all(snapshot.get(k) is None for k in ('logical_bytes','allocated_bytes','gate_bytes'))))
    mixed=any(len(r['cause_counts'])>1 and 'identity_mismatch' in r['cause_counts'] for r in failed_details)
    return dict(script_result=result,turnover=turnover,full_scan_result=scans,full_snapshot_checks=full_results,
        own_collector_failure_snapshots=failed_details,own_history=identity(DIAG/'own-inventory.jsonl'),
        diagnostic_verdict='FAILED_NONRETRYABLE_MIXED_MUTATIONS' if not result.get('passed') and mixed else 'PASS' if result.get('passed') else 'FAILED_OTHER',
        production_GO=False,
        observed_owned_storage_guard_max_bytes=result.get('peak_owned_storage_bytes'),
        owned_storage_cap_bytes=256*1024**2,
        observed_maximum_is_not_all_time_peak_bound=True,
        actual_target_turnover_observed=real_turnover,turnover_during_full_scan_observed=overlap,
        two_full_original_roots_scans_complete=bool(full),
        natural_retry_exercised=any(r.get('natural_retry_triggered') for r in samples),
        natural_retry_strength='REAL_RETRY_OBSERVED' if any(r.get('natural_retry_triggered') for r in samples) else 'NOT_OBSERVED_SYNTHETIC_RETRY_ONLY',
        coverage_verdict='OBSERVED_REAL_DYNAMIC_SCAN_OVERLAP' if adequate else 'INSUFFICIENT',coverage_sufficient=adequate,
        note='Business/script PASS, target lifetime turnover, scan overlap and natural retry are separate evidence; no absent coverage is inferred.')


def ownership_facts(diagnostic):
    found={}
    def visit(value,path):
        if isinstance(value,list):
            for item in value:visit(item,path)
        elif isinstance(value,dict):
            for key,pid in value.items():
                if key=='pid' or key.endswith('_pid'):
                    created=value.get('create_time' if key=='pid' else key[:-3]+'create_time')
                    if type(pid) is int and type(created) in (int,float):found.setdefault((pid,created),set()).add(str(path))
            for item in value.values():
                if isinstance(item,(dict,list)):visit(item,path)
    visit(diagnostic,DIAG/'result.json')
    paths=list(DIAG.glob('process-*.json'))+list((HERE/'controller-processes').glob('*.json'))
    paths+=list(HERE.glob('*process*.json'))+list(DIAG.glob('activation.json'))+list(HERE.glob('audit-real-diagnostic.json'))
    for path in paths:visit(read(path),path)
    states=[]
    for (pid,created),sources in sorted(found.items()):
        try:
            process=psutil.Process(pid)
            state='ORIGINAL_ALIVE' if process.is_running() and abs(process.create_time()-created)<.001 else 'PID_REUSED_ORIGINAL_EXITED'
        except psutil.NoSuchProcess:state='ORIGINAL_EXITED_NO_SUCH_PID'
        except psutil.Error as error:state='UNKNOWN:'+repr(error)
        states.append(dict(pid=pid,create_time=created,state=state,sources=sorted(sources)))
    return dict(passed=all(r['state'].startswith(('ORIGINAL_EXITED','PID_REUSED')) for r in states),
        processes=states,read_only=True,signals_sent=0,
        note='Exact recorded PID/create_time identities only; inherited old34 exits remain a separate preserved receipt.')


def render(result):
    validation=result['validation'];coverage=result['diagnostic'];stock=result['storage'];budget=result['budget'];old=result['old_A1']
    timing=validation['timing'];diag=coverage['script_result']
    lines=['# 库存修复与单次真实Qdrant专项收尾','',
        '**下一组完整ABBA：NO_GO。B24保留。** 本轮无AIPerf；旧ep32 A1失败组不能续B，未授权新组。','',
        '1. **已证实问题与最小补丁**：旧A1的35个Qdrant payload_index文件在stat时消失；旧scanner存在path stat与新handle allocation混拼窗口。v3同批量目录record取ID/EOF/allocation，动态目标同handle核身份；默认拒绝权限、替换、reparse、未知变化。compaction只是与文件消失相符的推断。旧A1停止/双节点排空保留；3个gzip EOF及observer closed/accepted false不修补，原裁决INCONCLUSIVE不改。','',
        f"2. **动态文件及负向测试**：scanner {validation['scanner_tests']['count']}项、retry16项、binding {validation['binding_tests']['count']}项通过。真实删除、同名替换、增加、父路径阻断/替换、junction、DACL/handle denial、hardlink、共享deadline和跨attempt父身份均按独立回执保留。",'',
        f"3. **完整扫描和重试耗时**：原16行/14唯一根全量口径静态parity={timing['full_static_parity']}；v3完整扫描{timing['new_full_wall_seconds']}秒，旧实现{timing['legacy_full_wall_seconds']}秒；实际受控删除后两次完整扫描/重试共{timing['full_retry_wall_seconds']}秒，低于原45秒。该重试是fixture真实文件操作，不冒充自然Qdrant重试。",'',
        f"4. **真实Qdrant覆盖范围**：专项 **{coverage['diagnostic_verdict']}**；script={diag.get('state')} / passed={diag.get('passed')}，HTTP实际{diag.get('HTTP_calls','UNKNOWN')}/84次（非health {diag.get('HTTP_nonhealth_calls','UNKNOWN')}/83），wall={diag.get('wall_seconds','UNKNOWN')}秒，业务流程未完成。全程实际同目标创建后消失{coverage['turnover'].get('created_then_disappeared','UNKNOWN')}个；两次全库存完整={coverage['two_full_original_roots_scans_complete']}，各次wall区间耗时={[r['finished_elapsed_seconds']-r['started_elapsed_seconds'] for r in coverage['full_scan_result'].get('scan_coverage',[])]}秒、扫描期目标生灭={[r['target_created_then_disappeared_during_scan'] for r in coverage['full_scan_result'].get('scan_coverage',[])]}。natural retry={coverage['natural_retry_strength']}。覆盖事实 **{coverage['coverage_verdict']}** 与专项失败分开，不能据此判生产GO。",'',
        '5. **原资源口径**：原roots、三项dependency exclusions、硬链接物理ID去重、max(logical,allocated)、24GiB/32GiB及单臂门、192MiB报告与64MiB未知增长裕量均未降。错误保留typed完整snapshot且全量字段null；partial只作已观测下界。fresh库存事实与已观测最大值保守guard分开，后者不是真实峰值上界。', '',
        f"6. **能否容纳完整下一组**：最终全库存扫描时gate={stock['gate_bytes']} B；完整四臂forecast={FORECAST} B；合计{stock['forecast_total_bytes']} B，24GiB门{GATE} B，余量{stock['margin_bytes']} B。**最终全库存扫描时缺口{stock['shortfall_bytes']} B（非原子快照）**。旧A1、ir32实物与本轮准备文件已计入该扫描。结论 **NO_GO**：{result['next_ABBA']['reasons']}。",'',
        f"扫描后新增尾部文件没有冒充已在扫描值内；same-handle实际L/A字节另列finalization-tail.json。该处另加self/index2MiB预注册上界列保守current+future估算，完整{FORECAST} B预测不降低、也不对扫描缺口打折。既有64MiB未知/报告增长裕量的说明不改变扫描时点实际值。",'',
        f"预算：累计{budget['charged_total_seconds']}/86400秒，本次诊断计费{budget['diagnostic_actual_charge_seconds']}秒（失败不退），活动预留0；保护14640秒、C64预留1000秒不动，未预留{budget['unreserved_seconds']}秒。假设另行获准5200秒完整组后财务余额{budget['hypothetical_full_ABBA5200_balance_seconds']}秒，该假设不是准入或预留。",'',
        f"身份复用/历史保护={result['historical']['passed']}；所有记录的本轮精确PID/create_time已退出={result['ownership']['passed']}；原34进程退出证据另存旧组。旧16+第17归档/恢复映射/原mtime/历史SHA保留；原路径读取前需恢复，恢复禁止覆盖。",'',
        '按本轮授权停止。不推送、部署、清缓存、扩大归档或追加实验，不操作MC及其他任务。','']
    details=coverage['own_collector_failure_snapshots']
    if details:
        lines.insert(12,f"后续own collector失败："+'；'.join(f"poll{r['poll']} / attempt{r['attempt']} / scan{r['scan_seconds']}秒 / 原始error{r['error_count']}条 / unique路径{r['unique_error_paths']} / 类型{r['cause_counts']}" for r in details)+
            '。重复观测条目全保留；segment.json同名替换不在SST/LOG消失白名单，混合错误default-deny，不放宽规则、不重试专项。')
        lines.insert(13,'')
    lines += [f"专项自有存储采样/guard观测最大{coverage['observed_owned_storage_guard_max_bytes']} B，预注册监控门{coverage['owned_storage_cap_bytes']} B；记录中的观测未越门。离散扫描不能证明间隙真实峰值或全时刻hard peak≤cap，沿用peak字段名不改变这一语义。",'']
    return '\n'.join(lines)


def main():
    global TAIL_ACTIVE
    if OUT.exists() or any((HERE/name).exists() for name in ('RESULT.md','result.json','evidence-index.json')):
        raise FileExistsError('Never overwrite repair closeout')
    diagnostic=read(DIAG/'result.json')
    if diagnostic.get('state') not in ('complete','failed') or diagnostic.get('remaining_reserved_seconds')!=0:
        raise RuntimeError('Diagnostic is not terminal')
    independent=HERE/'audit-real-diagnostic.json'
    if not independent.exists() or read(independent).get('passed') is not True:
        raise RuntimeError('Independent terminal diagnostic audit must pass before sealing')
    initial=read(HERE/'initial-state.json');binding=read(HERE/'binding.json')
    ownership=ownership_facts(diagnostic)
    if not ownership['passed']:raise RuntimeError('Live/UNKNOWN recorded diagnostic process; do not seal')
    historical=historical_evidence(initial);validation=validation_facts(binding);old=old_A1_facts()
    budget=budget_facts(initial,diagnostic);coverage=diagnostic_facts(diagnostic)
    sys.path.insert(0,str(BASE));import storage_inventory_v3 as scanner
    roots=[Path(p) for p in validation['timing']['original_roots']]
    if len(roots)!=16 or len(set(roots))!=14:raise RuntimeError('Original full inventory shape changed')
    OUT.mkdir()
    for name,value in [('historical-preservation',historical),('old-failed-A1',old),('validation',validation),('budget',budget),('diagnostic-coverage',coverage),('process-cleanup',ownership)]:save(OUT/(name+'.json'),value)
    attribution=scanner.inventory([BASE/'ep32/a01',OWNER,HERE],deadline=time.monotonic()+45)
    save(OUT/'retained-owner-attribution.json',dict(snapshot=attribution,note='Descriptive subtrees only; not added again to the full-root gate.'))
    # All substantial prepared reports exist before this single final full scan.
    final_stock=scanner.inventory(roots,deadline=time.monotonic()+45)
    TAIL_ACTIVE=True
    save(HERE/'final-stock.json',final_stock)
    complete=not final_stock['errors'] and final_stock.get('complete') is True
    gate=final_stock['gate_bytes'] if complete else None
    total=gate+FORECAST if gate is not None else None;margin=GATE-total if total is not None else None
    storage=dict(complete=complete,gate_bytes=gate,forecast_total_bytes=total,forecast_bytes=FORECAST,
        original_gate_bytes=GATE,margin_bytes=margin,shortfall_bytes=max(0,-margin) if margin is not None else None,
        root_rows=len(final_stock['roots']),unique_roots=len({r['root'].lower() for r in final_stock['roots']}),
        final_stock=identity(HERE/'final-stock.json'),scan_is_atomic=False,
        finalization_tail_allowance_bytes=TAIL_ALLOWANCE,tail_allowance_already_included_in_frozen_forecast=True)
    reasons=[]
    if not complete:reasons.append('final_inventory_incomplete')
    elif margin<=0:reasons.append('complete_four_arm_forecast_exceeds_or_equals_original24GiB_gate')
    if not coverage['coverage_sufficient']:reasons.append('INSUFFICIENT_real_dynamic_scan_coverage')
    if not diagnostic.get('passed'):reasons.append(coverage['diagnostic_verdict'])
    reasons.append('new_ABBA_group_not_authorized_old_ep32_failed_not_resumable')
    result=dict(schema='inventory_v3_repair_closeout_v1',at_beijing=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        historical=historical,old_A1=old,validation=validation,diagnostic=coverage,budget=budget,ownership=ownership,
        storage=storage,independent_real_diagnostic_audit=identity(independent),next_ABBA=dict(decision='NO_GO',reasons=reasons,authorized=False,old_group_resumable=False),
        B24_retained=True,AIPerf_runs_this_task=0)
    result['closeout_verified']=all(v['passed'] for v in (historical,validation,budget,ownership)) and complete
    save(HERE/'result.json',result)
    content=render(result).encode('utf-8')
    with (HERE/'RESULT.md').open('xb') as stream:stream.write(content);stream.flush();os.fsync(stream.fileno())
    TAIL_FILES.append(dict(path=str(HERE/'RESULT.md'),logical_bytes=len(content)))
    # Same-handle metadata on only our newly written receipts, not another scan.
    tail=[tail_metadata(scanner,item['path'],item['logical_bytes']) for item in TAIL_FILES]
    observed=max(sum(r['logical_bytes'] for r in tail),sum(r['allocated_bytes'] for r in tail))
    if observed+2*1024**2>TAIL_ALLOWANCE:raise RuntimeError('Included64MiB receipt allowance exhausted')
    observed_logical=sum(r['logical_bytes'] for r in tail);observed_allocated=sum(r['allocated_bytes'] for r in tail)
    conservative_current=max(final_stock['logical_bytes']+observed_logical+2*1024**2,
                             final_stock['allocated_bytes']+observed_allocated+2*1024**2) if complete else None
    tail_expected=save(HERE/'finalization-tail.json',dict(files=tail,observed_tail_gate_bytes=observed,
        actual_same_handle_tail_logical_bytes=observed_logical,actual_same_handle_tail_allocated_bytes=observed_allocated,
        scanpoint_logical_bytes=final_stock['logical_bytes'],scanpoint_allocated_bytes=final_stock['allocated_bytes'],
        scanpoint_shortfall_bytes=storage['shortfall_bytes'],
        conservative_current_estimate_including_observed_tail_and_self_index_2MiB=conservative_current,
        conservative_current_plus_unchanged_future_bytes=conservative_current+FORECAST if conservative_current is not None else None,
        conservative_current_plus_future_shortfall_bytes=max(0,conservative_current+FORECAST-GATE) if conservative_current is not None else None,
        estimate_is_not_another_complete_scan=True,postscan_tail_not_claimed_in_scanpoint_counts=True,
        self_receipt_reserve_bytes=1024**2,final_evidence_index_reserve_bytes=1024**2,
        included64MiB_allowance_bytes=TAIL_ALLOWANCE,unused_allowance_bytes=TAIL_ALLOWANCE-observed-2*1024**2,
        full_group_forecast_unchanged_bytes=FORECAST,not_a_new_discount=True,
        final_stock_non_atomic=True,other_tasks_after_snapshot_growth_not_inferred=True))
    tail_path=HERE/'finalization-tail.json'
    tail_self=tail_metadata(scanner,tail_path,tail_expected)
    if max(tail_self['logical_bytes'],tail_self['allocated_bytes'])>1024**2:
        raise RuntimeError('Finalization tail receipt exceeds its included reserve')
    items=[identity(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.lock']
    index_expected=save(HERE/'evidence-index.json',dict(artifacts=items,references=[identity(LEDGER),identity(BASE/'storage_inventory_v3.py'),identity(BASE/'live_inventory_retry_v3.py'),identity(BASE/'inventory_binding_v3.py')],
        self_excluded=True,finalization_tail_receipt_included=True,postscan_tail_covered_by_included64MiB=True))
    index_path=HERE/'evidence-index.json';index_self=tail_metadata(scanner,index_path,index_expected)
    if max(index_self['logical_bytes'],index_self['allocated_bytes'])>1024**2:
        raise RuntimeError('Final index exceeds its included reserve')
    print(json.dumps(dict(closeout_verified=result['closeout_verified'],coverage=coverage['coverage_verdict'],next_ABBA='NO_GO',charged=budget['charged_total_seconds'],stock_gate=gate,margin=margin,output=str(HERE))))
    if not result['closeout_verified']:raise SystemExit(2)


if __name__=='__main__':main()
