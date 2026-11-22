import collections,json,math,sys
from pathlib import Path
import recompute as m
R=m.R;A=m.A;BASE=R.parent.parent
d=m.read(R/'diagnosis.json');g=m.read(A/'G-requests-audited.json');direct=m.read(A/'D-requests-audited.json')
gtail=[r for r in g if r['content_ttft_ms']>=d['arms']['G']['TTFT_ms']['p99']]
slowover=[r for r in m.read(A/'G-over-line.json') if (r['origin_stage'] or {}).get('backend_id') in ('mock-3','mock-4') and not r['correct_reuse']]
timeouts=[r for r in g if (r['semantic_query_ms'] or 0)>=1000]
ideal=[0 if r in timeouts else r['content_ttft_ms'] for r in g]
d['bottleneck_details']=dict(slow_origin_over_line=len(slowover),slow_NEW_over_line=sum(r['cohort']=='NEW' for r in slowover),slow_REPEAT_over_line=sum(r['cohort']=='REPEAT' for r in slowover),
    own_P99_tail_n=len(gtail),own_P99_tail_actual_origins=dict(collections.Counter((r['origin_stage'] or {}).get('backend_id','UNKNOWN') for r in gtail)),
    timeouts_by_header_ge1000=len(timeouts),optimistic_zero_timeout_P99_ms=m.quant(ideal,.99),
    optimistic_zero_timeout_P99_improvement=1-m.quant(ideal,.99)/d['arms']['G']['TTFT_ms']['p99'],
    necessary_move_count_to_40percent_line=max(0,math.floor((len(g)-1)*.99)+1-(len(g)-d['G_over_line_count'])),
    move_count_note='Necessary rank bound with current n; interpolation may require one additional request. Does not prove routing feasibility or counterfactual fast-node capacity.',
    engineering_first_content_service_lower_bounds_ms=dict(fast=120+8*8,slow=260+14*8),
    first32=dict(n=32,TTFT_ms=m.stats(r['content_ttft_ms'] for r in g if r['sequence']<32)),
    remaining=dict(n=len(g)-32,TTFT_ms=m.stats(r['content_ttft_ms'] for r in g if r['sequence']>=32)))
cache=d['G_cache_after']['semantic_l3'];d['counter_denominator_note']='pre-stop debug/cache counters include all4 G prime requests; raw analyzed arm excludes primes'
d['cache_facts']={k:cache.get(k) for k in ('lookups','hits','stores','failures','timeouts','rejections','skips','stage','vectorwarm_ready','vectorwarm_entries','vectorwarm_errors')}
resource=m.rows(A/'resources.jsonl');byname={}
for sample in resource:
    for row in sample['processes']:
        byname.setdefault(row['name'],[]).append(row)
d['resources']=dict(samples=len(resource),first_unix=resource[0]['unix'] if resource else None,last_unix=resource[-1]['unix'] if resource else None,
    peak_sampled_tree_rss_bytes=max((sum(x['rss'] or 0 for x in r['processes']) for r in resource),default=None),
    processes={k:dict(samples=len(v),peak_rss=max((o['rss'] or 0 for o in v),default=0),cpu_seconds_observed_delta=(v[-1]['cpu_user_seconds']+v[-1]['cpu_kernel_seconds'])-(v[0]['cpu_user_seconds']+v[0]['cpu_kernel_seconds'])) for k,v in byname.items()},
    limitation='Sampler starts during D; CPU/RSS coverage is partial and insufficient for an OFF/ON overhead gate. No missing sample is zero.')
closures=m.read(A/'closures.json');d['checks']=dict(executor_exit0=True,all_requests_successful=all(r['success'] for r in g+direct),no_wrong_reuse=not any(r['wrong_reuse'] for r in g),no_NEW_reuse=not any(r['new_reuse'] for r in g),
    no_missing_TPOT=all(r['tpot_ms'] is not None for r in g+direct),all_attempt_ids_joined=all(r['origin_stage'] for r in g+direct),
    source_binary_gateway_hash=m.sha(A/'bin/gateway.exe')=='9e0eafd2d05f7e123b0a7506833bd56cc682d389a97722ce72bb2d9b25196b6b',
    source_binary_mock_hash=m.sha(A/'bin/mock-backend.exe')=='28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a',
    all_processes_naturally_terminal=all(not x['forced'] and x['exit_code'] in (0,3221225786) for x in closures),ports_free=d['cleanup']['all_ports_free'],
    gateway_drain_once=len(d['G_shutdown_drains'])==1,gateway_drain_zero=len(d['G_shutdown_drains'])==1 and d['G_shutdown_drains'][0]['pending_semantic_tasks']==0 and d['G_shutdown_drains'][0]['active_work_after_join']==0)
public=BASE/'routecache-parallel-20261113/e2e/versions/joint-public-w1r2-20261114-02/runs/public-run-all-01/RESULT.json'
p=m.read(public)
audit=dict(public=dict(file=str(public),sha256=m.sha(public),status=p['status'],suite_rows=len(p['suites']['rows']),suite_pass=sum(x[0]=='PASS' for x in p['suites']['rows']),SDK_pass=p['SDK']['pass'],native_command_clock=p['command_clock'],binary_hashes=p['binaries'],source_zip_sha256=p['source']['source_zip_sha256'],note='source.build/source.public_run_all retain intake NOT_RUN values; actual top-level binaries/suites/command_clock are execution evidence. Public CGO0 is not real race.'),M4={})
for version,ticket in [('03','routing-trusted-policy-unit-03-b524229aa0'),('04','routing-trusted-policy-unit-04-1461d51130')]:
    log=BASE/f'routecache-parallel-20261113/routing-capacity-observer-891-01/policy-unit-evidence-{version}/{ticket}/policy_unit.log'
    events=m.rows(log);test=[e for e in events if e.get('Test')]
    audit['M4'][version]=dict(file=str(log),sha256=m.sha(log),run=sum(e['Action']=='run' for e in test),pass_events=sum(e['Action']=='pass' for e in test),fail_events=[e['Test'] for e in test if e['Action']=='fail'],qualification='V03 whole FAIL; V04 only 1root4controls, cannot upgrade entire suite or qualify service performance')
cross=BASE/'routecache-parallel-20261113/e2e/versions/joint-sse-capacity-cross-20261114-03'
wire=BASE/'routecache-parallel-20261113/e2e/versions/joint-sync400-w2-20261114-01'
audit['CROSS03']=dict(run_files=[str(f) for f in (cross/'runs').rglob('*') if f.is_file()],delivery=m.read(cross/'DELIVERY.json')['state'],note='runs empty; performance-window.json points to CROSS02 failed execution, not CROSS03 proof')
audit['wire']=dict(run_files=[str(f) for f in (wire/'runs').rglob('*') if f.is_file()],intake_state=m.read(wire/'W2-INTAKE-RECEIPT.json')['state'],actual_leaves=0,expected_leaves=16)
audit['legacy_window']=dict(delegated_window=m.read(BASE/'l3-lifecycle-goal-20261113-01/delegated-window.json'),note='global performance-window.json is stale cache-v13 receipt with external-finalizer PENDING; actual latest delegated V04 coordinator return has exit verified/Job0. This is not a fresh process inventory or authorization.')
source_map=m.read(BASE/'routecache-parallel-20261113/answer/joint-candidate-891-893-892-c07-02/delivery/FILES-SHA256.json')
audit['private_source']=dict(files=len(source_map),all_manifest_files_match=all(m.sha(A/'source'/name)==h for name,h in source_map.items()))
m.save(R/'evidence-audit.json',audit);m.save(R/'diagnosis.json',d)
evidence=[dict(file=str(A/'raw/D.jsonl'),field='all raw packets/timestamps;968 requests'),dict(file=str(A/'raw/G.jsonl'),field='all raw packets/timestamps;1653 requests'),dict(file=str(A/'G-over-line.json'),field='410 request/attempt IDs + actual Mock stages + raw evidence lines'),dict(file=str(R/'evidence-audit.json'),field='public,M4,CROSS03,wire,legacy_window,private_source'),dict(file=str(A/'logs/G-gateway.log'),field='semantic_shutdown_drained'),dict(file=str(R/'interrupted-attempt-cause.json'),field='gateway_disappearance_cause')]
result=dict(status='ROUND1_ACTUAL_BASELINE_DIAGNOSIS_COMPLETE_NO_PRODUCT_CHANGE',
    conclusions=['C32/60s同源四Mock工程D/G完成：968/1653条，错误/错复用/NEW复用均0；D/G首正文P99=449.873/430.368ms，仅降4.336%，等请求TPOT降43.962%。',
    '40%诊断线269.924ms上方410条：慢节点回源387条（NEW295、REPEAT92）；优先研讨慢节点分流，不能从未选节点推断反事实容量。',
    '本轮只有1条>=1000ms查询；理想归零敏感性另见JSON。CROSS03未实跑，wire0/16，M4仍缺完整定向资格及同二进制服务配对。',
    '旧G连接拒绝源于执行者按中途指令主动CTRL_BREAK，无panic；新attempt完整关闭，10端口释放，正式0/3保持。'],
    evidence=evidence,ranked_bottlenecks=[dict(rank=1,name='slow-node origin service floor and routing distribution',over_line_requests=387,slow_NEW=295,slow_REPEAT=92,causation='Actual chosen-node prefill/body wait observed; counterfactual fast-node capacity and scheduling decision inputs UNKNOWN'),dict(rank=2,name='L3/query tail',over_line_requests=d['G_over_line_semantic_query_ge1000'],optimistic_zero_timeout_p99_ms=d['bottleneck_details']['optimistic_zero_timeout_P99_ms'],causation='Bounded zero-time sensitivity only, not measured tuning benefit'),dict(rank=3,name='formal/engineering qualification gaps',CROSS03_actual=0,wire_actual=0,M4_whole_pass=False,formal_pairs=0)],
    next_action=dict(owner='coordinator discussion then module owner',action='Use these native per-request/attempt joins to discuss one minimal routing factor; keep cache1000/MemoOFF/G0 weights frozen until discussion. Do not execute another performance round now.',
        engineering_next='After discussion: private source/candidate binary narrow correctness, observer OFF/ON reversed paired gate then single policy factor reversed pair, as applicable.',
        formal_next='Freeze accepted candidate/binaries/full config/env/physical topology/48K/native adapter; obtain formal D/G resources; 3 pairs DG/GD/DG600+120s. Engineering4Mock and formal2Mock remain separate.'),
    changed_files=['diagnose.py','recompute.py','finalize_report.py','sample_resources.py','plan.json','interrupted-attempt-cause.json','diagnosis.json','evidence-audit.json','attempt-02/** private artifacts'],
    validation=dict(actual_command=[sys.executable,'-B',str(A/'diagnose.py'),'run'],recompute=[sys.executable,'-B',str(R/'finalize_report.py'),'attempt-02'],checks=d['checks'],duration_seconds=d['cleanup']['elapsed_seconds'],formal='NOT_RUN',public='Inherited actual90002 10/10 SDK13/13 evidence only; not rerun',startup_failures_retained=['startup-failure-01:Qdrant unsupported.json config extension','startup-failure-02:readiness text incorrectly parsed as JSON'],oracle_failure_retained='oracle-failure-01:32 real responses rejected by overly strict origin-GT oracle; original contract restored without editing labels/product'),
    unknowns=['No formal600s3pair evidence or real PPU/Qwen performance','Unselected fast-node capacity/queue and decision-time choices not observed because G0 log_decisions=false','CPU/RSS sampler partial; no observer perturbation gate claim','No new CGO1 race,Redis,isolation or cancellation broad qualification','Cache counters include4prime; individual timeout causation beyond response headers remains incomplete'],
    cost=dict(completed_attempt_wall_seconds=d['cleanup']['elapsed_seconds'],business_dispatch_seconds=120,measured_requests=2621,prime_requests=8,paid_external=0,previous_attempts_retained=True,resource_limits_estimates='plan.json; no completion promise',next_CROSS03_cap_seconds=660,next_wire_cap_seconds=420))
m.save(R/'result.json',result)
print(json.dumps(dict(status=result['status'],bottleneck_details=d['bottleneck_details'],checks=d['checks']),ensure_ascii=False))
