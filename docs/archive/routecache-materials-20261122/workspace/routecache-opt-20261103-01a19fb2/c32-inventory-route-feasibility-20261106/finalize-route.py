"""Route-stop closeout from saved evidence/space-only stock; no probe or scan."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import argparse,hashlib,json,os,sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;BASE=HERE.parent;OUT=HERE/'postrun'
LEDGER=BASE/'load-ledger.jsonl';CAP=16*1024**2;ABBA=2924431086;ADDITIONAL=325058560
CACHE={};WRITTEN=[]


def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def identity(path):
    path=Path(path);key=str(path.resolve()).lower()
    if key not in CACHE:
        with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        CACHE[key]=dict(bytes=path.stat().st_size,sha256=digest)
    return dict(path=str(path),**CACHE[key])
def save(path,value):
    raw=(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8')
    if len(raw)+sum(v['written_bytes'] for v in WRITTEN)>CAP//2:raise RuntimeError('Closeout evidence exceeds its included16MiB envelope')
    with Path(path).open('xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    WRITTEN.append(dict(path=str(path),written_bytes=len(raw)));return len(raw)
def verify(rows):
    failures=[]
    for row in rows:
        try:
            actual=identity(row['path'])
            if any(actual[k]!=row[k] for k in ('bytes','sha256')):failures.append(dict(expected=row,actual=actual))
        except Exception as error:failures.append(dict(path=row['path'],error=repr(error)))
    return dict(passed=not failures,count=len(rows),failures=failures)


def preservation_and_budget():
    initial=read(HERE/'initial-audit.json')
    old=verify(initial['old_reference_identities'])
    ledger=identity(LEDGER);unchanged=ledger==initial['whole_ledger']
    data=LEDGER.read_bytes();rows=[json.loads(line) for line in data.decode('utf-8-sig').splitlines() if line.strip()]
    inherited=sum(r.get('inherited_charged_seconds',0) for r in rows if r.get('event')=='inheritance_seed')
    subsequent=sum(r.get('charged_seconds',0) for r in rows);total=inherited+subsequent
    latest=[r['charged_total_seconds'] for r in rows if 'charged_total_seconds' in r][-1]
    budget=dict(passed=unchanged and total==latest==64662,whole_ledger_bytes_and_SHA_unchanged=unchanged,
        ledger=ledger,inherited_seed_seconds=inherited,subsequent_charged_seconds=subsequent,
        charged_total_seconds=total,protected_seconds=14640,C64_reserved_seconds=1000,
        unreserved_seconds=86400-total-14640-1000,new_charged_seconds=0,new_reserved_seconds=0,
        conditional_future250_plus5200_balance_seconds=86400-total-14640-1000-250-5200,
        hypothetical_budget_is_not_reservation_or_permission=True)
    return old,budget


def minimum_facts():
    result=read(HERE/'probe-result02.json');audit=read(HERE/'audit-minimal-result.json')
    original=read(HERE/'probe-result.json');repair=read(HERE/'harness-repair02.json')
    checks=dict(original_prereg_sources=verify(read(HERE/'PREREGISTRATION.json')['sources']),
        corrected_prereg_sources=verify(read(HERE/'PREREGISTRATION02.json')['sources']))
    if (not result['experiment_completed'] or result['acceptance_passed'] is not False
            or result['decision']!='CONTRACT_CONFLICT' or not audit.get('passed')
            or audit.get('actual_route_acceptance_passed') is not False or not audit.get('route_must_stop')):
        raise RuntimeError('Expected audited route-stop evidence differs')
    if original['cases']!=[] or not repair.get('failure_before_any_writer_started'):
        raise RuntimeError('Original zero-writer harness failure evidence differs')
    core=next(c for c in result['cases'] if c['mode']=='child_directory_enum')
    ordered=[next(e for e in core['events'] if e['event']==name) for name in ('held','writer_start','attempt_done','close','closed')]
    if (core['outcome'].get('winerror')!=5 or core['writer_attempts']!=1 or core['automatic_writer_retry'] is not False
            or core['ordinary_file_handles_during_writer']!=0 or core['held_observer_handles']!=1
            or not core['attempt_completed_while_held'] or not core['required_event_order_passed']
            or not core['actual_bulk_enum_records'] or [e['sequence'] for e in ordered]!=sorted(e['sequence'] for e in ordered)):
        raise RuntimeError('Necessary directory-enumeration counterexample is not proved')
    if not any(c['info_class']==20 and c['success'] for c in core['actual_bulk_enum_API_calls']):
        raise RuntimeError('No actual GetFileInformationByHandleEx directory record')
    controls=[c for c in result['cases'] if c['mode'] in ('none','target_directory_enum','parent_directory_enum')]
    if len(controls)!=3 or not all(c['outcome']['completed'] for c in controls):raise RuntimeError('Control outcomes differ')
    return dict(passed=all(c['passed'] for c in checks.values()),checks=checks,
        minimum_experiment_state='FAILED_CONTRACT_ACCEPTANCE',writer_matrix_completed=True,
        route_acceptance_passed=False,decision='CONTRACT_CONFLICT',route_status='STOP',
        case_summary=audit['case_summary'],decisive_case=core,original_harness_writer_attempts=0,
        original_harness_failure_preserved=identity(HERE/'probe-result.json'),
        corrected_result=identity(HERE/'probe-result02.json'),independent_audit=identity(HERE/'audit-minimal-result.json'),
        minimal_verdict=identity(HERE/'MINIMAL-VERDICT.md'),contract_decision=identity(HERE/'CONTRACT-DECISION.md'),
        corrected_harness=identity(HERE/'probe_minimal02.py'),repair_receipt=identity(HERE/'harness-repair02.json'),
        required_decision_points=result['required_decision_points'],v5_created=False,
        formal_step2=dict(status='NOT_RUN',profiling='NOT_RUN',optimization='NOT_RUN',
            new_static_performance_control='NOT_RUN',single_wave_full_scope_benchmark='NOT_RUN',
            new_algorithm_integrity_and_negative_acceptance='NO_NEW_CANDIDATE_TO_TEST',
            old_v4_protection_contract='UNCHANGED_ONLY_NO_NEW_ACCEPTANCE'))


def space_facts(audit_path):
    stock=read(HERE/'space-stock.json');proposal=read(HERE/'space-comparison.json')
    five_document=read(HERE/'space-proposal.json');six_document=read(HERE/'space-proposal-6.json')
    maps={'five_optimal':read(HERE/'proposed-restore-map.json'),
          'six_comparison':read(HERE/'proposed-restore-map-6.json')};audit=read(audit_path)
    old=read(HERE/'old-prediction-comparison.json')
    if not audit.get('passed'):raise RuntimeError('Independent current-space audit must pass')
    if (stock.get('errors')!=[] or stock.get('complete') is not True or stock['gate_bytes']!=max(stock['logical_bytes'],stock['allocated_bytes'])
            or len(stock['roots'])!=16 or len({r['root'].lower() for r in stock['roots']})!=14):
        raise RuntimeError('Space-only stock is incomplete or changes scope')
    if stock.get('root_admission') is not False or stock.get('route_optimization_phase')!='NOT_RUN':
        raise RuntimeError('Resource-only stock must not become conditional step2')
    if (proposal['stock']!=identity(HERE/'space-stock.json') or proposal.get('actual_application_condition') is not False
            or proposal.get('current_route_status')!='STOP' or proposal['authorization']!='PROPOSAL_ONLY_NOT_AUTHORIZED'
            or proposal['ABBA_bytes']!=ABBA or proposal['additional_future_bytes']!=ADDITIONAL
            or proposal['total_future_bytes']!=ABBA+ADDITIONAL):
        raise RuntimeError('Current proposal does not match root stock/frozen future model')
    variants=proposal['variants'];five=variants['five_optimal'];six=variants['six_comparison']
    if (five['file_count']!=5 or six['file_count']!=6 or not {e['source'] for e in five['entries']}.issubset({e['source'] for e in six['entries']})):
        raise RuntimeError('Fixed-count five/six comparison differs')
    for label,variant in variants.items():
        document=five_document if label=='five_optimal' else six_document
        if (variant['entries']!=maps[label]['entries'] or variant['entries']!=document['entries']
                or variant['file_count']!=document['selected_file_count']
                or variant['net_safe_bytes']!=document['selected_net_safe_bytes']
                or variant['conditional_margin_bytes']!=document['terminal_margin_bytes']
                or document.get('actual_application_condition') is not False
                or document['stock']!=identity(HERE/'space-stock.json')
                or variant.get('actual_application_condition') is not False):
            raise RuntimeError('Variant exact restore map/condition differs')
        if sum(e['net_safe_bytes'] for e in variant['entries'])!=variant['net_safe_bytes']:
            raise RuntimeError('Variant expected safe net sum differs')
        for entry in variant['entries']:
            if (not Path(entry['source']).is_file() or os.path.lexists(entry['proposed_archive'])
                    or entry['restore_exact_original_path']!=entry['source'] or entry.get('restore_no_overwrite') is not True):
                raise RuntimeError('Source/target/no-overwrite restoration condition differs')
    return dict(passed=True,purpose='Independent third-item space proposal only; not step2/feasibility or admission',
        stock_identity=identity(HERE/'space-stock.json'),stock_scan_is_atomic=False,stock=stock,
        current_proposal=proposal,current_proposal_is_combined_comparison=True,
        comparison_identity=identity(HERE/'space-comparison.json'),
        primary_five_proposal=identity(HERE/'space-proposal.json'),six_comparison_proposal=identity(HERE/'space-proposal-6.json'),
        restore_map=identity(HERE/'proposed-restore-map.json'),restore_map_six=identity(HERE/'proposed-restore-map-6.json'),
        detailed_plan=identity(HERE/'SPACE-PLAN.md'),
        independent_space_audit=identity(audit_path),old_arithmetic_reference=old,
        old_arithmetic_is_not_current_admission=True,selection_objective='Minimum count for feasibility; MAX net_safe at fixed5/6 counts.',
        actual_application_condition=False,archive_actions=0,originals_removed=0,
        selected_source_SHA_basis='Already verified once by the independently audited space tool; finalizer does not rehash or select another pool.',
        poststock_growth_envelope_bytes=CAP,envelope_already_in_ADDITIONAL=True)


def render(result):
    minimal=result['minimum'];space=result['space'];p=space['current_proposal'];b=result['budget'];core=minimal['decisive_case']
    rows=['# 最小路线验证停止与空间方案收尾','',
        '**最小实验验收FAIL；当前路线STOP / CONTRACT_CONFLICT。** 必要child-directory枚举仍WinError5，未生成v5。','',
        '第一项：唯一实际writer矩阵（02）完成。目录核心case先真实GetFileInformationByHandleEx20/19取得FileID/EOF/allocation record，再保持1个share7必要child-dir枚举handle、普通file handles为0；另一线程仅一次合法祖先UUID目录rename失败，attempt_done早于close/closed。','',
        '| case | writer成功 | 原WinError | 一次尝试 |','| --- | --- | --- | --- |']
    for case in minimal['case_summary']:rows.append(f"| {case['case_id']} | {case['writer_completed']} | {case['winerror']} | {case['writer_attempts']} |")
    rows += ['', '三个成功control不能推翻必要目录枚举反例。首轮01是writer启动前日志参数错误，0次writer，不作为OS反例；原source/预注册/失败和仅改日志参数/02输出路径的harness修复全部保留。','',
        '第二项：条件未满足，完整实现、profiling、优化、新静态性能对照、单波全scope benchmark全部**NOT_RUN**。无新候选可做完整性/负向验收；只确认旧v4保护与旧证据未改，不能把最小机制结果称作新算法通过。','',
        '第三项：使用未改旧v4进行的一次space-only库存只服务资源方案，与第二项性能工作分开。旧算术比较仅reference，不是当前库存、准入或执行许可。当前方案改按固定文件数最大net_safe目标，五份最优与六份比较如下。','',
        f"当前space-only库存gate {p['existing_gate_bytes']} B；完整ABBA {ABBA} B＋额外未来{ADDITIONAL} B，原严格24GiB门下缺口{p['deficit_bytes']} B（非原子快照）。扫描后新增工具/方案/报告另受已计16MiB envelope限制，不折减完整预测。",'',
        '| 当前方案 | 文件数 | 固定数目标 | 预计安全净释放B | 条件余量B | 归档创建阶段峰值guard B |',
        '| --- | ---: | --- | ---: | ---: | ---: |']
    for label,variant in p['variants'].items():
        rows.append(f"| {label} | {variant['file_count']} | MAX net_safe | {variant['net_safe_bytes']} | {variant['conditional_margin_bytes']} | {variant['historical_archive_phase']['maximum_projected_guard_bytes']} |")
    rows += ['', '六份是额外比较，不替用户选择；两方案均PROPOSAL_ONLY。每target持有期64MiB cap、此前targets保持cap直到Batch闭合；closed净释放不得提前用于归档创建阶段。','',
        '| 精确候选源 | 原bytes / SHA256 | 拟archive路径 | 预计archive bytes / SHA256 | safe net B |',
        '| --- | --- | --- | --- | ---: |']
    for entry in p['variants']['six_comparison']['entries']:
        rows.append(f"| `{entry['source']}` | {entry['source_bytes']} / `{entry['source_sha256']}` | `{entry['proposed_archive']}` | {entry['archive_bytes']} / `{entry['archive_sha256']}` | {entry['net_safe_bytes']} |")
    rows += ['', '五份方案的精确成员/顺序、两个方案原mtime/恢复映射与逐阶段L/A见SPACE-PLAN.md/proposed-restore-map.json。源均仍在、拟target不存在；未压缩、归档、删除、扩大旧17份授权或操作缓存。原路径读取前需恢复，恢复不得覆盖已有文件。','',
        '机制/契约决定点见CONTRACT-DECISION.md：保留原严格非干扰契约则当前必要句柄路线不能继续；其他观察机制或writer契约边界需明确决定。当前没有执行提权、Windows策略/权限/环境变化，也没有自动放宽身份/reparse/资源门。','',
        f"累计{b['charged_total_seconds']}/86400秒，未预留{b['unreserved_seconds']}秒；保护14640、C64预留1000不动；本轮新计费/预留均0，账本整份bytes/SHA未变。另行许可250＋5200秒的条件财务余额{b['conditional_future250_plus5200_balance_seconds']}秒仅是假设。",'',
        'Qdrant/GW/AIPerf/ABBA全部NOT_RUN。真实专项申请FALSE，B24保留。按范围停止，不追加probe/扫描/优化，不推送、部署或操作MC及其他任务。','']
    return '\n'.join(rows)


def main(space_audit):
    if OUT.exists() or any((HERE/name).exists() for name in ('RESULT.md','result.json','evidence-index.json')):
        raise FileExistsError('Never overwrite route closeout')
    preserved,budget=preservation_and_budget();minimal=minimum_facts();space=space_facts(space_audit)
    if preserved['count']!=22 or not all(v['passed'] for v in (preserved,budget,minimal,space)):
        raise RuntimeError('Preservation/budget/minimum/space evidence check failed')
    result=dict(schema='minimum_route_STOP_closeout_v1',at_beijing=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        closeout_verified=True,preserved22=preserved,budget=budget,minimum=minimal,space=space,
        actual_route_acceptance_passed=False,decision='STOP_CONTRACT_CONFLICT',request_real_diagnostic=False,
        no_v5_created=True,formal_step2=minimal['formal_step2'],B24_retained=True,
        services=dict(Qdrant='NOT_RUN',GW='NOT_RUN',AIPerf='NOT_RUN',ABBA='NOT_RUN'),
        new_charge_seconds=0,new_reservation_seconds=0,archive_actions=0)
    OUT.mkdir();save(OUT/'preservation-budget.json',dict(preserved=preserved,budget=budget))
    save(HERE/'result.json',result)
    raw=render(result).encode('utf-8')
    with (HERE/'RESULT.md').open('xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    WRITTEN.append(dict(path=str(HERE/'RESULT.md'),written_bytes=len(raw)))
    # Metadata on known post-stock reports only. No inventory/probe is invoked.
    sys.path.insert(0,str(BASE));import storage_inventory_v4 as metadata
    paths=[HERE/name for name in ('space-stock.json','space-proposal.json','space-proposal-6.json','space-comparison.json',
        'proposed-restore-map.json','proposed-restore-map-6.json','SPACE-PLAN.md','finalize_route.py')]
    paths.append(Path(space_audit));paths += [Path(row['path']) for row in WRITTEN]
    expected={r['path']:r['written_bytes'] for r in WRITTEN};facts=[]
    for path in dict.fromkeys(paths):
        info=metadata.path_witness(path)
        if info['kind']!='file' or info['reparse'] or info['delete_pending']:raise RuntimeError('Poststock output type drift')
        if str(path) in expected and info['logical_bytes']!=expected[str(path)]:raise RuntimeError('Written output length drift')
        facts.append(info)
    used=max(sum(r['logical_bytes'] for r in facts),sum(r['allocated_bytes'] for r in facts))
    if used+2*1024**2>CAP:raise RuntimeError('Already-counted16MiB poststock growth envelope exceeded')
    tail_size=save(HERE/'finalization-tail.json',dict(known_poststock_files=facts,observed_known_poststock_gate_bytes=used,
        self_receipt_reserve_bytes=1024**2,index_reserve_bytes=1024**2,total_envelope_bytes=CAP,
        remaining_envelope_bytes=CAP-used-2*1024**2,envelope_already_counted_in_additional_future_bytes=ADDITIONAL,
        no_extra_inventory_or_probe=True,tail_not_claimed_in_original_stock=True,unchanged_full_future_forecast=ABBA+ADDITIONAL))
    info=metadata.path_witness(HERE/'finalization-tail.json')
    if info['logical_bytes']!=tail_size or max(info['logical_bytes'],info['allocated_bytes'])>1024**2:raise RuntimeError('Tail reserve exceeded')
    artifacts=[identity(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.lock']
    index_size=save(HERE/'evidence-index.json',dict(artifacts=artifacts,references=[identity(LEDGER)],self_excluded=True,
        no_final_full_root_scan=True,route_status='STOP',poststock_growth_envelope_bytes=CAP))
    info=metadata.path_witness(HERE/'evidence-index.json')
    if info['logical_bytes']!=index_size or max(info['logical_bytes'],info['allocated_bytes'])>1024**2:raise RuntimeError('Index reserve exceeded')
    print(json.dumps(dict(closeout_verified=True,decision=result['decision'],formal_step2='NOT_RUN',
        services='NOT_RUN',new_charge_seconds=0,new_reservation_seconds=0,output=str(HERE))))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--space-audit',type=Path,default=HERE/'audit-space-proposal.json')
    args=parser.parse_args();main(args.space_audit)
