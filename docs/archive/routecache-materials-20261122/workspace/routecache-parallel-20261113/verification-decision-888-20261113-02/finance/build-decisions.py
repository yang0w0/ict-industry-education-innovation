"""Build evidence-specific decisions; never substitute elapsed time for money."""
from collections import Counter
from pathlib import Path
import json
from review import Sources, uid, norm
from catalog import ROOT, write_json

LEAD = '验证与验收组长01a1d4a5-a285-7a91-ba62-c3b0d6c07853'
OWNERS = {
    'finance': '唯一ledger/controller财务拥有者；由'+LEAD+'转交总协调明确实际身份/规则/批准',
    'routing': '路由与性能组→路由线01a1d27a-5d9d-7303-9ee8-a0c26b83976a，经本组长转交',
    'cache': '缓存与正确性组→缓存根01a1d1f8-f6c1-7b43-888b-d54d3aba4a66，经本组长转交',
    'e2e': '验证与验收组→E2E线01a1d356-9a61-7e83-856d-6fbbf3f7fe90',
    'holdout': '验证与验收组→独立留出线01a1d356-92d1-73a1-8ba1-1f6913b38eda（原件只读）',
    'memo': '缓存与正确性组→memo线01a1d356-96c4-7391-b186-323efaafefe2，经本组长转交',
    'replicas': '缓存与正确性组→分库线01a1d356-94ce-7d83-a6e0-75562d688688，经本组长转交',
    'answer': '缓存与正确性组→答案线01a1d356-90d7-7372-b6f4-9f0db82ef61d，经本组长转交',
    'cancel': '路由与性能组→取消线01a1d356-98b8-7c51-b720-c7a844826d25，经本组长转交',
}

def main():
    s = Sources()
    native = json.loads((ROOT/'ATTEMPT-RUN-REGISTER.json').read_text(encoding='utf-8'))
    commands = json.loads((ROOT/'COMMAND-REGISTER.json').read_text(encoding='utf-8'))
    financial = json.loads((ROOT/'FINANCIAL-DECISION.json').read_text(encoding='utf-8'))
    cases = []
    def add(key, title, facts, disposition, evidence, owner, missing=(), quota=None, note=None):
        refs = []
        for path in evidence:
            try:
                row = s.row(path)
                refs.append({'source_id':row['source_id'],'path':row['path'],'sha256':row['sha256']})
            except ValueError:
                refs.append({'path':path,'available':False})
        cases.append({'decision_key':key,'title':title,'facts':facts,'disposition':disposition,'proven_amount':quota,'amount_unit':'quota_seconds' if quota is not None else None,'currency':None,'monetary_amount':None,'actual_expense_interval':None,'source_provider':OWNERS[owner],'settlement_owner':OWNERS['finance'],'evidence':refs,'exact_missing_items':list(missing),'note':note})
    canonical = financial['canonical']
    add('CANONICAL','真实已计账',{'inherited':22402,'later_121_charge_events':43670,'total':66072,'unit':'额度秒','prefix_chain_verified':canonical['prefix_chain_events_verified']},'ALREADY_POSTED_DO_NOT_ADD_AGAIN',['routecache-opt-20261103-01a19fb2/load-ledger.jsonl'],'finance',quota=66072,note='不是现金金额；继承22402已经包含在66072中。')
    for key,value in [('unreserved',8540),('protected',10758),('C64_reserved',1030),('active_reserved',0)]:
        add('BOOK-'+key,'账面分桶 '+key,{'as_of_last_ledger_event':'2026-11-08T08:34:43.907419+00:00','unit':'额度秒','new_local_settlement_absent':True},'RECORDED_BUCKET_NOT_CURRENT_SPENDABLE_BALANCE',['routecache-opt-20261103-01a19fb2/load-ledger.jsonl'],'finance',quota=value,note='仅准确描述冻结账本；不替拥有者扣款、退款、清零或转拨。C64专款不进入C32可用量。')
    add('OLD-FINITE','旧9800/230计划',financial['old_9800'],'OLD_RULE_OR_PLAN_NOT_APPLICABLE_AS_NEW_888_APPROVAL',['c32-final-restart-seal-r13/plans/budget.json','c32-final-restart-seal-r13/executor/financial_provider.py','c32-final-restart-seal-r14-20261108/runs/PENDING-APPROVAL-GRANT.json'],'finance',['匹配当前888完整包/新nonce/base ledger/预算/provider的实际非模板用户财务决定','当前未入账工作核销后的真实funding缺口'],note='9800仅旧提案数学总额；不作为本轮实耗。原230转拨不能代当前缺口。')
    for key,title in [('routing_legacy35','路由旧35完成（36尝试中的完成部分）'),('routing_warm_failure','旧第36次warm失败'),('routing_cap16_05','新cap16-05首R0后处理失败'),('routing_cap16_06_snapshot','cap16-06增量快照'),('cache_root_service','缓存根另12臂原生工作')]:
        facts = native['groups'][key]
        subset=[a for a in native['arms'] if a['event_key'] in facts['event_keys']]
        facts={k:v for k,v in facts.items() if k!='event_keys'}
        if key=='routing_warm_failure':
            facts['actual_all_HTTP_requests']=None
            facts['missing_export_zero_is_not_all_HTTP_zero']=True
            facts['raw_errors']=[a['error'] for a in subset]
        if key=='routing_cap16_05':facts.update(valid_pairs=0,candidate_arms=0,failure='native exit0/export completed, then duplicate invalid_delta_role_packets postprocess failure')
        if key=='routing_cap16_06_snapshot':
            d,_=s.get('runs/routing-v12-cap16-screen-02/COMPLETE.json');facts['batch_success']=d.get('success');facts['batch_complete_fields']={k:v for k,v in d.items() if isinstance(v,(bool,int,float,str))}
            closed,cref=s.get('analysis/window-return-routing-cap16-06.json')
            facts.update(current_state='RELEASED',actual_return_source_id=cref['source_id'],actual_return_sha256=cref['sha256'],driver_exit_code=closed['driver_exit_code'],planned_arms=closed['planned_arms'],native_complete_arms=closed['native_complete_arms'],native_requests=closed['native_requests'],next_unstarted_index=closed['next_unstarted_index'],all_50_closures_normal_unforced=closed['all_50_closures_normal_unforced'],old05_excluded_only_from_performance_comparison=closed['old05_R0_excluded'])
        add('RUN-'+key,title,facts,'NOT_IN_LEDGER_AWAIT_OWNER_SETTLEMENT',[a['receipt_path'] for a in subset],'cache' if key=='cache_root_service' else 'routing',['新工作与有效计费/配额规则的覆盖映射和单位','完整启动/prime/负载/清理/共享依赖一次归属的计量边界','若核货币：币种、费率、最小增量/舍入及实际provider usage/invoice'],note='60s与2100/2160等只为配置发出时长；回执span不是完整wall，不据此估费用或把失败退款。')
    build, br = s.get('build-minimal-v12/RECEIPT.json')
    add('FINAL-BUILD','最终888构建/结构',{'source_files':888,'commands':[{'name':x['name'],'exit_code':x['exit_code']} for x in build['commands']],'command_elapsed_seconds':None},'NOT_IN_LEDGER_RAW_TIME_BOUNDARY_NOT_EXPORTED',[br['path'],'analysis/window-return-build-final-v12-01.json'],'routing',['各命令真实启动/结束或有效明确固定收费额（不能用票max120/expected30代替）','对应财务规则/单位/费率/授权'])
    go=[c for c in commands if '/development-drain-v12/' in norm(c['source_path'])]
    add('ROOT01','Root01各Go/race/修复与signal父调用',{'invocations':len(go),'recorded_invocation_seconds':[{'parent_key':x['parent_key'],'seconds':x['recorded_elapsed_seconds'],'exit_code':x['exit_code']} for x in go],'nested_native_signal_not_extra_wall_fee':True},'NOT_IN_LEDGER_RECORD_EACH_REAL_ATTEMPT_FAILURE_RETAINED',[x['source_path'] for x in go],'cache',['Go/本地诊断是否在该财务额度范围及其收费单位','完整父调用启动/结束/共享资源边界；不能把子signal时钟加到父wall重计'],note='失败父race与后续fixture修复单项补验分开保留，不写成整批race全通过。')
    signal=[]
    for row in s.latest.values():
        if row['role'] not in ('root01_child_signal_receipt','E2E_nested_actual_signal_receipt'):
            continue
        d=s.data(row)
        signal.append({'event_key':uid('signal',norm(row['path']),d.get('pid'),d.get('signal_start')),'parent_path':str(Path(row['path']).parent.parent),'source_id':row['source_id'],'case':d.get('case'),'pid':d.get('pid'),'signal_start':d.get('signal_start'),'exit_time':d.get('exit_time'),'signal_to_exit_ms':d.get('signal_to_exit_ms'),'exit_code':d.get('exit_code'),'forced_cleanup':d.get('forced_cleanup'),'unique_puts':d.get('unique_puts'),'put_503':d.get('put_503'),'embedding_503':d.get('embedding_503'),'request_count':None,'limit':'unique_puts/503 counts are not full business HTTP counts; no double-add to parent elapsed'})
    assert len({x['event_key'] for x in signal})==len(signal)
    write_json(ROOT/'NESTED-SIGNAL-ATTRIBUTION.json',signal)
    add('SIGNAL-CHILDREN','12份原始signal子回执',{'child_receipts':len(signal),'root_standalone_and_parent_race':sum('development-drain-v12' in x['parent_path'] for x in signal),'final_E2E_nested':sum('e2e' in norm(x['parent_path']) for x in signal),'separate_PID_and_clocks_retained':True},'PARENT_ATTRIBUTION_NOT_AN_ADDITIONAL_FEE',['development-drain-v12/NATIVE-SIGNAL-AUDIT.json'],'cache',['如需要按HTTP/RPC计费：完整受测API计数及其计费定义，而非unique_puts代替请求数'])
    e2e, er=s.get('e2e/versions/final-drain-mock-v12-06/runs/public-run-all-01/RESULT.json')
    add('E2E888','最终888 E2E',{'script_wall_seconds':e2e['seconds'],'started_unix':e2e['started_unix'],'finished_unix':e2e['finished_unix'],'exit_code':e2e['exit_code'],'suites':len(e2e['suite_summary']),'nested_signal_cases':len(e2e['signal_fixture_receipts']),'all_resource_handles_terminal':e2e['all_resource_handles_terminal'],'all_business_HTTP_total':None},'NOT_IN_LEDGER_SCRIPT_WALL_IS_NOT_FEE',[er['path'],'e2e/versions/final-drain-mock-v12-06/WINDOW-RETURN.json'],'e2e',['E2E/Go/SDK/内嵌signal的有效计量范围和费率','若按HTTP计：完整API请求数；不能用检查/套件个数替代','外部服务生命周期的起止与父脚本归属，不能再加signal重复记账'])
    prior,ps=s.get('e2e/versions/final-minimal-v11-05/WINDOW-RETURN.json')
    add('E2E-HISTORICAL','此前v11最小组合E2E',{'raw_return_scalars':{k:v for k,v in prior.items() if isinstance(v,(int,float,bool,str))},'distinct_from_final888':True},'NOT_IN_LEDGER_OLD_RUN_NOT_FINAL888_REUSE',[ps['path'],'analysis/window-e2e-final-minimal-v11-01.json'],'e2e',['该旧E2E的适用计量规则/费率与完整生命周期边界；不能因已被新版本替代而删账'])
    mock,mr=s.get('service/mock-stream-native-v12-01/RESULT.json');mp,pr=s.get('service/mock-stream-native-v12-01/PROTOCOL.json');ret,rr=s.get('analysis/window-return-mock-stream-native-v12-01.json')
    assert mock['passed'] and len(mock['observations'])==3
    runner=s.row('tools/mock_stream_native_probe.py');ticket,_=s.get('analysis/window-mock-stream-native-v12-01.json');assert runner['sha256']==ticket['runner_sha256']
    add('MOCK03','Mock03原生三控及独立Go-only',{'native_cases':3,'gateway_HTTP_calls_in_passed_bound_runner':5,'direct_Mock_control_POSTs':3,'point_count_control_POSTs':3,'proof':'3 cases each directMock+seed; only 2 expected-admitted cases repeat once; passed exact bound runner','prime_count_separate':None,'start_observed_unix':mp.get('started_unix'),'actual_return_unix':ret['released_unix'],'strict_drains':ret['strict_three_drains'],'repeated_response_raw_separately_saved':False},'NOT_IN_LEDGER_SCOPE_AND_TARIFF_NOT_BOUND',[mr['path'],pr['path'],rr['path'],'tools/mock_stream_native_probe.py','analysis/mock-stream-go-01/RECEIPT.json'],'routing',['完整控制/健康轮询及模型RPC计量边界（若该类计费）','适用诊断/Go费用规则、币种/费率和财务授权'],note='5与3来自已通过的精确runner执行路径，不是独立全量HTTP账单；重复响应原始报文未单独保存的限制保留。')
    hold,hr=s.get('holdout/public/NATIVE-native-v7-yaml-02-METHOD.json');ret,rr=s.get('holdout/WINDOW-RETURN-native-v7-yaml-02.json')
    rpc={}
    for arm in ['native-v7-G0-v1','native-v7-guard-v1']:
        rpc[arm]={}
        for phase in ['seed','query']:
            d,row=s.get('holdout/native/runs/native-v7-yaml-02/'+arm+'/'+phase+'-final-stats.json')
            rpc[arm][phase]={'source_id':row['source_id'],'rpc':d['semantic_l3'].get('rpc'),'semantic_stores':d['semantic_l3'].get('stores')}
    add('HOLDOUT1272','旧v7两臂1272请求',{'business_HTTP':1272,'seed_HTTP':120,'readonly_HTTP':1152,'recorded_batch_wall_including_cleanup_seconds':hold['actual_wall_seconds_including_cleanup'],'request_initiation_budget_seconds':900,'budget_is_not_fee':True,'formal_prime_not_this_protocol':True,'RPC_counters':rpc,'readonly_banks_unchanged':ret['readonly_banks_unchanged'],'strict_gateway_drain_pass':ret['strict_gateway_drain_pass']},'NOT_IN_LEDGER_AWAIT_OWNER_SETTLEMENT',[hr['path'],rr['path'],'holdout/public/NATIVE-native-v7-yaml-02-INTEGRITY.json'],'holdout',['该C1正确性/训练seed/控制/RPC/共享模型的计量单位、覆盖范围和费率','新工作财务拥有者/授权/扣款源；不能把900或576.403直接作为费用'],note='逐seed enqueue→Put身份链没有完整导出；合成judge/闭集oracle不是真实生成模型账单。792未读、未开考，原holdout交付不改。')
    failed,fr=s.get('holdout/WINDOW-RETURN-native-v7-01.json')
    add('HOLDOUT-FAIL','旧v7首次启动失败',{'business_HTTP':failed['business_requests'],'native_correctness':failed['native_correctness'],'actual_native_processes':3,'all_owned_terminal':failed['all_owned_processes_terminal'],'forced_termination':failed['forced_termination'],'qdrant_default_ports_6333_6334_audited':True},'NOT_IN_LEDGER_ZERO_BUSINESS_IS_NOT_ZERO_EXPENSE',[fr['path'],'holdout/public/NATIVE-native-v7-01-FAILURE.json'],'holdout',['启动失败/清理的明确费用规则、共享资源归属、费率','全调用计费起止；依赖started与BATCH end仅提供记录，不自行用wall计费'])
    source,sr=s.get('holdout/public/SOURCE-RESULT-SUMMARY.json')
    add('HOLDOUT-SOURCE-GO','旧v7源码Go留出及前置失败',{'per_arm_functional_lookups':576,'arms':2,'logical_lookups_not_business_HTTP':True,'raw_private_rows_not_read':True,'actual_Go_wall_for_all_attempts':None},'NOT_IN_LEDGER_SEPARATE_SOURCE_PROBE_NOT_NATIVE_HTTP',[sr['path']],'holdout',['四次前置/源码尝试的脱敏Go命令开始/结束/退出原件（不索取私有观察）','Go/工具链失败/编译是否计费以及单位/费率'])
    follow,ar=s.get('answer/followup/RESULT.json');run,rr=s.get('answer/followup/runs/20261113-174915/RESULT.json')
    add('ANSWER-FOLLOWUP','公开开发Go探针',{'go_seconds':run['seconds'],'go_exit':run['exit_code'],'logical_observations':run['rows'],'seeds':follow['seed_denominator'],'worker_L3_queries':128,'single_injection_controls':128,'actual_business_HTTP_total':None},'NOT_IN_LEDGER_LOGICAL_OBSERVATIONS_ARE_NOT_HTTP_BILLING',[ar['path'],rr['path']],'answer',['受控模型HTTP/Go的计量范围及费率；不将304观察当304业务HTTP'])
    for num in ['01','02']:
        d,row=s.get('memo/checks-'+num+'/RECEIPT.json')
        add('MEMO-'+num,'memo功能尝试'+num,{'commands':d.get('results'),'reused_passed_checks':d.get('reused_passed_checks'),'reused_receipt_sha256':d.get('reused_receipt_sha256'),'limits':'第二次只新增真实race；复用普通检查不是第二次执行'},'NOT_IN_LEDGER_REUSED_CHECKS_NOT_ADDITIONAL_EXECUTION',[row['path'],'memo/WINDOW-RETURN-functional-01.json'],'memo',['每次新执行的准确计量边界和适用费用规则；保留第一次race工具链失败不退款'])
    failed,fr=s.get('replicas/runs/native-supplement-v8-01/RESULT.json');ok,orr=s.get('replicas/runs/native-supplement-v8-yaml-02/RESULT.json');closed,cr=s.get('replicas/runs/native-supplement-v8-yaml-02/FINAL-VERIFIED.json')
    add('REPLICAS','分库首次失败与单票重启/故障补充',{'first_attempt_passed':failed['passed'],'first_error':failed.get('error'),'success_passed':ok['passed'],'reported_HTTP_SSE_answers':27,'reported_concurrent_subset':ok['concurrent_requests'],'actual_driver_final_verification':{k:v for k,v in closed.items() if isinstance(v,(int,float,bool,str))}},'NOT_IN_LEDGER_FAILURE_AND_SUCCESS_DISTINCT_ATTEMPTS',[fr['path'],orr['path'],cr['path'],'replicas/WINDOW-RETURN-02.md'],'replicas',['HTTP/SSE计数完整归属（16并发是27子集不能再相加）及故意kill/清理收费边界','适用费用规则、币种/费率/授权'])
    for n in ['01','02','03']:
        suffix='speculation/cancellation-observability-01/evidence/native-'+n+'/WINDOW-RETURN.json'
        try:d,row=s.get(suffix)
        except ValueError:continue
        facts={k:v for k,v in d.items() if isinstance(v,(str,int,float,bool))}
        facts['probe_requests_complete_counter']=None
        if n=='03':
            summary,ref=s.get('speculation/cancellation-observability-01/evidence/native-03/SUMMARY.json');facts.update(aligned_probe_requests=summary['requests'],expected_requests=summary['expected_requests'],missing_lifecycle=summary['missing_lifecycle'],missing_stage=summary['missing_stage'])
        add('CANCEL-'+n,'取消观测实际尝试'+n,facts,'NOT_IN_LEDGER_KEEP_FAILURE_NO_AUTOMATIC_REFUND',[row['path']],'cancel',['Go命令/Mock请求/prime/阶段清理的计量单位和费率；probe场景数不替代所有HTTP数'])
    guard,gr=s.get('answer/replay-guard-v12-01/window-01/RUN-RESULT.json');ret,rr=s.get('answer/replay-guard-v12-01/window-01/WINDOW-RETURN.json')
    add('ANSWER-GUARD','答案守卫新增普通Go票',{'begin_unix':guard.get('begin_unix'),'end_unix':guard.get('end_unix'),'seconds':guard['seconds'],'initial_status':guard['status'],'actual_return':{k:v for k,v in ret.items() if isinstance(v,(int,float,bool,str))},'source_correction_preserved':True},'NOT_IN_LEDGER_CORRECTED_CLEANUP_IS_NOT_SECOND_RUN',[gr['path'],rr['path'],'answer/replay-guard-v12-01/window-01/PROCESS-AUDIT-CORRECTION.json'],'answer',['普通Go和fixture的有效计费范围/规则；修正进程审计不能重复记执行'])
    guard,gr=s.get('answer/replay-guard-v12-02/window-01/RUN-RESULT.json');ret,rr=s.get('answer/replay-guard-v12-02/window-01/WINDOW-RETURN.json')
    add('ANSWER-GUARD02','新增答案02独立闭合票',{'begin_unix':guard['begin_unix'],'end_unix':guard['end_unix'],'execution_seconds':ret['execution_seconds'],'held_seconds_to_actual_return':ret['held_seconds_to_actual_return'],'state':ret['state'],'status':ret['status'],'cache_exit':ret['cache_exit'],'api_exit':ret['api_exit'],'all_owned_processes_stopped':ret['all_owned_processes_stopped'],'process_instance_records':ret['process_instance_records'],'raw_new_events':ret['raw_new_events'],'raw_exit_events':ret['raw_exit_events'],'raw_abnormal_events':ret['raw_abnormal_events'],'source_files_verified':ret['source_files_verified'],'source_zip_sha256':ret['source_zip_sha256'],'denominator_correction_did_not_rerun':ret['no_retry_or_source_fix']},'NOT_IN_LEDGER_NEW_EXECUTION_KEEP_SEPARATE_FROM01',[gr['path'],rr['path'],'analysis/window-answer-replay-guard-v12-02.json'],'answer',['112.9145执行秒与246.1425持窗秒采用哪种计量边界、规则/费率/费用单位','当前财务批准及funding归属；不因同主题误去重01或复用旧预算'])
    resource,rs=s.get('authority-resources-controller/read-window-01/RETURN.json');claim,cs=s.get('authority-resources-controller/read-window-01/CLAIM.json')
    assert rs['sha256']=='e073f4cacbf60b574c6b5bee79213ffae16b1790d0cc8370dfb8bd2d0dab97e4'
    mem=resource['memory_samples']
    add('RESOURCE-READ01','新增真实只读资源窗',{'ticket_id':resource['ticket_id'],'ticket_sha256':resource['ticket_sha256'],'status':resource['status'],'elapsed_seconds':resource['elapsed_seconds'],'RAM_samples':len(mem),'first_sample_unix':mem[0]['at_unix'],'last_sample_unix':mem[-1]['at_unix'],'RAM_sample_span_seconds':mem[-1]['monotonic']-mem[0]['monotonic'],'errors':resource['errors'],'scanner_finished':resource['scanner_finished'],'scanner_inflight':resource['scanner_inflight'],'stderr_reader_inflight':resource['stderr_reader_inflight'],'own_scanner_force_cutoff':resource['own_scanner_force_cutoff'],'HTTP':resource['HTTP'],'services_started':resource['services_started'],'volume_mutations':resource['volume_mutations'],'actual_financial_charge':resource['actual_financial_charge'],'financial_unit':resource['financial_unit'],'formal_nonce_consumed':claim['formal_nonce_consumed'],'no_retry':not resource['retry']},'CLOSED_READONLY_WORK_FINANCIAL_RULE_SCOPE_UNRESOLVED',[rs['path'],cs['path']],'finance',['只读RAM/库存/reader/审计工作是否计额度以及独立收费单位/规则/费率','原始完整资源票内容的可审阅路径（现有RETURN/CLAIM精确绑定其SHA与消费记录）'],note='42.045秒不是收费；43RAM点满足子门不把整体库存/absence失败升格正式准入。无新扫描；费用null保持null。')
    add('ROOT-OTHER-GO','其他已识别本地Go/build/race',{'command_rows_total':len(commands),'root01_rows_included_above':len(go),'all_individual_command_rows':'COMMAND-REGISTER.json','not_additive_parent_child_warning':True},'NOT_IN_LEDGER_RULE_SCOPE_NOT_BOUND',['analysis/window-build-integer-memo-v10-01.json','analysis/window-build-minimal-v11-01.json'],'cache',['裸Go wall是否属于纯负载额度、是否另有CPU/租用费率','跨root未出现在已签票/当前收据中的额外作业请拥有者提供明确清单，不能盲扫后猜总额'])
    for key,title,suffix in [('M7-OVERLAY','M7只读overlay Go票','analysis/window-return-m7-overlay-01.json'),('STORAGE-ARCHIVE','两批已闭合DB归档操作','analysis/window-return-storage-01.json')]:
        data,row=s.get(suffix)
        add(key,title,{'raw_scalar_data':{k:v for k,v in data.items() if isinstance(v,(int,float,bool,str))},'actual_return_source_id':row['source_id']},'ACTUAL_RETURN_RECORDED_NO_APPLICABLE_FEE_BOUND',[row['path']],'routing',['该类Go或归档IO的明确计量规则/费率、实际范围及父窗口归属','归档释放磁盘不等于退费用/退额度，不补造物理资源批准'])
    add('PRIME-SHARED','prime/共享依赖/清理',{'shared_process_register':'SHARED-PROCESS-OWNERSHIP.json','process_identity_rows':len(json.loads((ROOT/'SHARED-PROCESS-OWNERSHIP.json').read_text(encoding='utf-8'))),'formal_prime4_is_only_a_proposed_plan':True,'all_old_priming_and_health_HTTP_separately_metered':False},'RAW_SCOPE_GAP_NO_FEE_OR_ZERO_FILL',['constraints-audit.json','c32-final-restart-seal-r13/plans/budget.json'],'finance',['定义prime/health/readiness、后台RPC、共享进程和失败清理各自归属父window还是独立计量','缺失的实际prime计数/完整进程退出时钟/父子关联原件','禁止把共享依赖时长多次摊到各臂、把已有父wall再加子signal'])
    assert len({c['decision_key'] for c in cases})==len(cases)
    assert all(c['monetary_amount'] is None for c in cases)
    work_cut=json.loads((ROOT/'SOURCE-INDEX-final-cut.json').read_text(encoding='utf-8'))['snapshot_finished_asia_shanghai']
    write_json(ROOT/'FINAL-DECISION-TABLE.json',{'status':'CANONICAL_QUOTA_PROVED_NEW_WORK_DEFERRED_TO_OWNER_NO_FINANCIAL_GO','cases':cases,'snapshot_started_asia_shanghai':min(i['snapshot_started_asia_shanghai'] for i in s.indexes),'final_cutoff_asia_shanghai':work_cut,'source_acquisition_end_asia_shanghai':max(i['snapshot_finished_asia_shanghai'] for i in s.indexes),'after_cutoff_work':'EXCLUDED_REQUIRES_NEW_INCREMENT_NOT_GLOBAL_FOREVER_COVERAGE','missing_probe_paths_are_not_all_financial_gaps':True,'no_global_spendable_amount_or_currency_invented':True})
    print(json.dumps({'decision_cases':len(cases),'nested_signal_receipts':len(signal),'currency_amounts_fabricated':0,'ledger_writes':0},ensure_ascii=True))

if __name__=='__main__':main()
