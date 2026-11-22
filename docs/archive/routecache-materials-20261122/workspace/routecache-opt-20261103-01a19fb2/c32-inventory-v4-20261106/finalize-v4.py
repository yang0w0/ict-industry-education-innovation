"""Offline v4 closeout using the root's one saved fresh stock; no scanner call."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import argparse, hashlib, importlib.util, json, os, re, sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;BASE=HERE.parent
LEDGER=BASE/'load-ledger.jsonl';OUT=HERE/'postrun'
ABBA=2924431086;ADDITIONAL=325058560;TAIL_CAP=16*1024**2;LIMIT=24*1024**3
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
    if sum(item['written_bytes'] for item in WRITTEN)+len(raw)>TAIL_CAP//2:
        raise RuntimeError('New closeout output exceeds its preregistered16MiB envelope')
    with Path(path).open('xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    WRITTEN.append(dict(path=str(path),written_bytes=len(raw)))
    return len(raw)
def verify(rows):
    failures=[]
    for row in rows:
        try:
            actual=identity(row['path'])
            if any(actual[k]!=row[k] for k in ('bytes','sha256')):failures.append(dict(expected=row,actual=actual))
        except Exception as error:failures.append(dict(path=row['path'],error=repr(error)))
    return dict(passed=not failures,count=len(rows),failures=failures)


def preserved_and_budget(initial):
    old=verify(initial['preserved_originals']);ledger=identity(LEDGER)
    unchanged=ledger==initial['initial_ledger']
    rows=[json.loads(line) for line in LEDGER.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    inherited=sum(r.get('inherited_charged_seconds',0) for r in rows if r.get('event')=='inheritance_seed')
    subsequent=sum(r.get('charged_seconds',0) for r in rows)
    charged=[r['charged_total_seconds'] for r in rows if 'charged_total_seconds' in r][-1]
    budget=dict(passed=unchanged and inherited+subsequent==charged==64662,
        whole_ledger_bytes_unchanged=unchanged,ledger=ledger,inherited_seed_seconds=inherited,
        subsequent_charge_seconds=subsequent,charged_total_seconds=charged,protected_seconds=14640,
        C64_reserved_seconds=1000,unreserved_seconds=86400-charged-14640-1000,
        new_charged_seconds=0,new_reserved_seconds=0,active_new_reservation_seconds=0,
        conditional_future_diagnostic250_and_ABBA5200_balance_seconds=86400-charged-14640-1000-250-5200,
        hypothetical_only_no_future_authorization=True)
    return old,budget


def offline_facts():
    audit=read(HERE/'audit-v4-final.json');binding=read(HERE/'binding.json')
    scanner=read(HERE/'v4-scanner-tests-04.json');lifecycle=read(HERE/'v4-lifecycle-tests-04.json')
    binding_tests=read(HERE/'v4-binding-tests-04.json');v3scanner=read(HERE/'v3-scanner-regression-01.json')
    v3reg=read(HERE/'v3-regression-results.json');v3binding=read(HERE/'v3-binding-regression.json')
    retry_command=next(row for row in v3reg['commands'] if row['name']=='v3-retry-regression')
    if retry_command['exit_code']!=0 or not re.search(r'Ran 16 tests',retry_command['stdout_tail']):
        raise RuntimeError('Persisted v3 retry regression evidence differs')
    revisions=read(HERE/'timing01-source-snapshot.json')
    revision_rows=[dict(path=r['preserved_path'],bytes=r['bytes'],sha256=r['sha256']) for r in revisions['sources']]
    checks=dict(current_nine_source_binding=verify(binding['artifacts']),
        preserved_timing01_sources=verify(revision_rows),independent_audit_evidence=verify(audit['evidence']))
    counts=dict(v4_scanner=scanner['tests_run'],v4_lifecycle=lifecycle['tests_run'],v4_binding=binding_tests['tests_run'],
        v3_scanner=v3scanner['tests_run'],v3_retry=16,v3_binding=v3binding['tests_run'])
    flags=[scanner['passed'],lifecycle['passed'],binding_tests['passed'],v3scanner['passed'],v3reg['passed'],v3binding['passed'],audit['passed']]
    narrow=[row for row in scanner['observations'] if row.get('noninterference_verdict')=='NONINTERFERENCE_BLOCKED']
    if len(narrow)!=1:raise RuntimeError('Original deterministic child-handle probe is missing')
    same_probe=narrow[0]['narrow_window_single_attempt']
    control=[row for row in scanner['observations'] if row.get('distinct_path_no_handle_control')]
    if same_probe['completed'] is not False or same_probe.get('winerror') not in (5,32) or not control:
        raise RuntimeError('Noninterference blocker or control evidence differs')
    return dict(passed=all(flags) and all(v['passed'] for v in checks.values()) and len(binding['artifacts'])==9,
        checks=checks,test_counts=counts,implementation_offline_passed=True,classification_offline_passed=True,
        noninterference_verdict='NONINTERFERENCE_BLOCKED',child_handle_single_attempt=same_probe,
        distinct_path_no_handle_control=control,common_retry_time_verdict='TIME_BUDGET_BLOCKED',
        timings=audit['timings'],actual_acceptance_passed=False,eligible_for_real_Qdrant_diagnostic=False,
        timeout_anchor_interpretation='Deadline-limited anchor revalidation was incomplete. Raw labels are retained; they are not proof of actual root replacement.',
        source_binding=identity(HERE/'binding.json'),independent_final_audit=identity(HERE/'audit-v4-final.json'))


def space_facts(audit_path):
    stock=read(HERE/'fresh-stock.json');proposal=read(HERE/'space-proposal.json')
    mapping=read(HERE/'proposed-restore-map.json');audit=read(audit_path)
    if not audit.get('passed'):raise RuntimeError('Independent exact-space proposal audit must pass')
    if stock.get('errors')!=[] or any(type(stock.get(k)) is not int for k in ('logical_bytes','allocated_bytes','gate_bytes')):
        raise RuntimeError('Root-supplied fresh stock is incomplete')
    if stock['gate_bytes']!=max(stock['logical_bytes'],stock['allocated_bytes']) or len(stock['roots'])!=16 or len({r['root'].lower() for r in stock['roots']})!=14:
        raise RuntimeError('Original stock roots/accounting differs')
    if proposal['stock']!=identity(HERE/'fresh-stock.json'):raise RuntimeError('Proposal does not bind root fresh stock')
    if (proposal['authorization']!='PROPOSAL_ONLY_NOT_AUTHORIZED' or proposal.get('actual_application_condition') is not False
            or proposal['ABBA_forecast_bytes']!=ABBA or proposal['additional_future_total_bytes']!=ADDITIONAL
            or proposal['total_future_projected_bytes']!=ABBA+ADDITIONAL):
        raise RuntimeError('Frozen complete future forecast or proposal-only condition differs')
    entries=proposal['entries']
    if entries!=mapping['entries'] or len(entries)!=proposal['selected_file_count'] or len({r['source'] for r in entries})!=len(entries):
        raise RuntimeError('Exact selected sources/restore map disagree')
    if sum(r['net_safe_bytes'] for r in entries)!=proposal['selected_net_safe_bytes']:
        raise RuntimeError('Selected conditional net arithmetic differs')
    for row in entries:
        if not Path(row['source']).is_file() or os.path.lexists(row['proposed_archive']):
            raise RuntimeError('Proposal original absent or target already exists: '+row['source'])
        if row['restore_exact_original_path']!=row['source'] or row.get('restore_no_overwrite') is not True:
            raise RuntimeError('Exact no-overwrite restore rule differs')
    return dict(passed=True,stock=stock,stock_identity=identity(HERE/'fresh-stock.json'),proposal=proposal,
        proposal_identity=identity(HERE/'space-proposal.json'),proposed_restore_map=identity(HERE/'proposed-restore-map.json'),
        detailed_plan=identity(HERE/'SPACE-PLAN.md'),independent_space_audit=identity(audit_path),
        archive_actions_performed=0,originals_removed=0,selected_source_SHA_reverified_by_finalizer=False,
        source_SHA_basis='The independently audited read-only proposal binds exact source SHA/identity; no redundant reread or archive action here.',
        post_stock_extra_growth_envelope_bytes=TAIL_CAP,envelope_already_in_ADDITIONAL=True,
        stock_is_non_atomic=True,actual_application_condition=False)


def render(result):
    offline=result['offline'];space=result['space'];proposal=space['proposal'];budget=result['budget'];counts=offline['test_counts']
    rows=['# 库存v4离线收尾与精确空间提案','',
        '**是否申请最后一次真实专项：FALSE。** NONINTERFERENCE_BLOCKED与TIME_BUDGET_BLOCKED同时成立。实现/离线分类测试通过不等于实际准入通过。','',
        '1. **规则补丁**：目录record一次取得FileID/EOF/allocation；原/现对象另存同handle事实，不拼接旧stat与新对象allocation。全部handle share7、短生命周期；根/祖先、canonical实际路径、reparse/type仍核验。活跃版本布局内普通生命周期与有证据的目录轮转才允许整scan作废后有界fresh重试；历史或任一不可接受混合异常default-deny。v3与旧失败证据不改。','',
        f"2. **综合测试**：v4 scanner/lifecycle/binding为{counts['v4_scanner']}/{counts['v4_lifecycle']}/{counts['v4_binding']}项通过；原v3回归{counts['v3_scanner']}/{counts['v3_retry']}/{counts['v3_binding']}项通过。受控writer停止后的独立samehandle复算parity通过，最终仍保留以下两个阻断。",'',
        f"3. **非干扰**：实际child metadata handle打开期间，合法UUID目录rename跨线程仅试一次，原结果WinError{offline['child_handle_single_attempt']['winerror']}，没有自动writer重试；独立无handle路径对照成功。四种宏观writer操作成功及share7不能推翻该窄窗口证据：**NONINTERFERENCE_BLOCKED**。",'',
        '4. **全量扫描、共同重试时间及口径**：原16行/14唯一根、排除项、物理ID去重、max(L,A)、45秒共同deadline不降；两轮静态bytes/dedupe parity均通过。','',
        '| 轮次 | v3 closed秒 | v4 closed秒 | mixed两scan秒 | 共同耗时/45秒 | 结果 |', '| --- | ---: | ---: | --- | --- | --- |']
    for index,row in enumerate(offline['timings'],1):
        rows.append(f"| {index:02d} | {row['v3_static_wall_seconds']} | {row['v4_static_wall_seconds']} | {row['scan_seconds']} | {row['mixed_retry_wall_seconds']} / 45 | {row['failure_reason']} |")
    rows += ['', '最后第二scan不完整，完整L/A/gate为null，没有完整errors=[]返回。原始deadline_exceeded/anchor_identity_mismatch等记录全部保留；timeout后的anchor标签仅表示未完成复验，不能误称看到了真实根目录替换。结论：**TIME_BUDGET_BLOCKED**，不继续优化或循环测到通过。','',
        f"5. **精确空间清单（仅提案）**：root唯一fresh扫描gate={space['stock']['gate_bytes']} B；未来附加{ADDITIONAL} B＋完整ABBA {ABBA} B，总计{proposal['forecast_before_any_archive_bytes']} B，相对严格24GiB门缺口{proposal['deficit_bytes']} B（非原子快照）。具体仅选择以下{proposal['selected_file_count']}份，候选池不视为授权。",'',
        '| 序号 | 精确源路径及原字节/SHA256 | 拟归档路径及字节/SHA256 | 预计安全净释放B |', '| --- | --- | --- | ---: |']
    for entry in proposal['entries']:
        rows.append(f"| {entry['rank']} | `{entry['source']}`<br>{entry['source_bytes']} / `{entry['source_sha256']}` | `{entry['proposed_archive']}`<br>{entry['archive_bytes']} / `{entry['archive_sha256']}` | {entry['net_safe_bytes']} |")
    rows += ['', f"预计安全净释放合计{proposal['selected_net_safe_bytes']} B；严格按独立方案归档闭合后，条件预测余量{proposal['terminal_margin_bytes']} B。归档创建阶段单独计算仍持有的原件与每target64MiB allocation cap，不能提前套用closed净释放。详细阶段L/A、原mtime、唯一source SHA与精确恢复路径见SPACE-PLAN.md/proposed-restore-map.json。",'',
        '所有选定原件仍在、拟target不存在；未压缩、删除或扩大旧17份授权。旧路径读取前必须恢复，恢复禁止覆盖已有文件。扫描后新增产物使用已经计入附加预测的16MiB envelope，实际samehandle字节另列finalization-tail.json；不把尾部冒充已在扫描值内、不折减完整未来预测。','',
        '6. **最后真实专项条件**：FALSE。空间提案仅条件算术，不能豁免非干扰及共同45秒阻断，也不授权归档、服务或负载。Qdrant/GW/AIPerf/ABBA均NOT_RUN；B24继续保留。','',
        f"账本整份bytes/SHA未变：累计{budget['charged_total_seconds']}/86400秒，保护14640、C64预留1000，未预留{budget['unreserved_seconds']}秒；本轮新计费/预留均0。另行获准250秒专项＋5200秒ABBA的财务假设余额{budget['conditional_future_diagnostic250_and_ABBA5200_balance_seconds']}秒；不是当前预留或执行许可。",'',
        '旧15份source/失败hash与两轮原始timing、timing01精确source副本均保留。按本轮范围停止；不推送、部署、清缓存、归档或操作MC及其他任务。','']
    return '\n'.join(rows)


def main(space_audit):
    if OUT.exists() or any((HERE/name).exists() for name in ('RESULT.md','result.json','evidence-index.json')):
        raise FileExistsError('Never overwrite v4 closeout')
    for name in ('fresh-stock.json','space-proposal.json','proposed-restore-map.json','SPACE-PLAN.md'):
        if not (HERE/name).exists():raise RuntimeError('Root stock/space proposal not ready: '+name)
    initial=read(HERE/'initial-state.json');preserved,budget=preserved_and_budget(initial)
    offline=offline_facts();space=space_facts(space_audit)
    if len(initial['preserved_originals'])!=15 or not all(v['passed'] for v in (preserved,budget,offline,space)):
        raise RuntimeError('Preservation, budget, offline or space evidence failed; retain all originals')
    result=dict(schema='inventory_v4_offline_closeout_v1',at_beijing=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        closeout_verified=True,preserved_originals=preserved,budget=budget,offline=offline,space=space,
        actual_acceptance_passed=False,decision=['NONINTERFERENCE_BLOCKED','TIME_BUDGET_BLOCKED'],
        request_last_real_diagnostic=False,production_GO=False,B24_retained=True,
        services=dict(Qdrant='NOT_RUN',GW='NOT_RUN',AIPerf='NOT_RUN',ABBA='NOT_RUN'),
        actual_archive_actions=0,new_charge_seconds=0,new_reservation_seconds=0)
    OUT.mkdir()
    save(OUT/'preservation-budget.json',dict(preserved=preserved,budget=budget))
    save(OUT/'offline-acceptance.json',offline)
    save(HERE/'result.json',result)
    content=render(result).encode('utf-8')
    with (HERE/'RESULT.md').open('xb') as stream:stream.write(content);stream.flush();os.fsync(stream.fileno())
    WRITTEN.append(dict(path=str(HERE/'RESULT.md'),written_bytes=len(content)))
    # This opens only known new reports for same-handle metadata. No inventory.
    sys.path.insert(0,str(BASE));import storage_inventory_v4 as scanner
    known=[HERE/name for name in ('fresh-stock.json','space-proposal.json','proposed-restore-map.json','SPACE-PLAN.md')]
    known.append(Path(space_audit));known += [Path(row['path']) for row in WRITTEN]
    measured=[]
    expected={row['path']:row['written_bytes'] for row in WRITTEN}
    for path in dict.fromkeys(known):
        info=scanner.path_witness(path)
        if info['kind']!='file' or info['reparse'] or info['delete_pending']:
            raise RuntimeError('Post-stock output changed type/identity')
        if str(path) in expected and info['logical_bytes']!=expected[str(path)]:raise RuntimeError('Written output length drift')
        measured.append(info)
    used=max(sum(r['logical_bytes'] for r in measured),sum(r['allocated_bytes'] for r in measured))
    # Two remaining1MiB caps cover the tail receipt and final self-excluded index.
    if used+2*1024**2>TAIL_CAP:raise RuntimeError('Already-counted16MiB post-stock envelope exhausted')
    tail_size=save(HERE/'finalization-tail.json',dict(measured_files=measured,observed_known_post_stock_gate_bytes=used,
        self_receipt_reserve_bytes=1024**2,final_index_reserve_bytes=1024**2,
        total_envelope_bytes=TAIL_CAP,remaining_envelope_bytes=TAIL_CAP-used-2*1024**2,
        envelope_already_counted_in_additional_future_bytes=ADDITIONAL,
        no_claim_tail_was_in_stock=True,no_extra_full_scan=True,no_future_forecast_discount=True,
        note='Known post-stock outputs counted conservatively; any other bounded post-stock evidence must fit the remaining envelope.'))
    tail_info=scanner.path_witness(HERE/'finalization-tail.json')
    if tail_info['logical_bytes']!=tail_size or max(tail_info['logical_bytes'],tail_info['allocated_bytes'])>1024**2:
        raise RuntimeError('Tail receipt exceeds its declared reserve')
    artifacts=[identity(path) for path in sorted(HERE.rglob('*')) if path.is_file() and '__pycache__' not in path.parts and path.suffix!='.lock']
    index_size=save(HERE/'evidence-index.json',dict(artifacts=artifacts,references=[identity(LEDGER)],self_excluded=True,
        no_new_inventory_or_service=True,post_stock_envelope_bytes=TAIL_CAP))
    info=scanner.path_witness(HERE/'evidence-index.json')
    if info['logical_bytes']!=index_size or max(info['logical_bytes'],info['allocated_bytes'])>1024**2:
        raise RuntimeError('Final index exceeds its declared reserve')
    print(json.dumps(dict(closeout_verified=True,decision=result['decision'],request_last_real_diagnostic=False,
        new_charge_seconds=0,new_reservation_seconds=0,conditional_archive_files=space['proposal']['selected_file_count'],output=str(HERE))))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--space-audit',type=Path,default=HERE/'audit-space-proposal.json')
    args=parser.parse_args();main(args.space_audit)
