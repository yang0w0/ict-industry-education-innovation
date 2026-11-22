"""Offline numeric contract and read-only historical budget/ownership audit."""
from pathlib import Path
import ast
import datetime
import gzip
import hashlib
import json
import math
import os
import psutil

HERE=Path(__file__).resolve().parent
REV=HERE.parent.parent
BASE=REV.parent.parent
PRIOR=REV.parent
REPORT=REV/'postprocess-recovery-01'
SOURCES={}


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def remember(path):
    path=Path(path);SOURCES[str(path)]=sha(path);return path
def read(path):return json.loads(remember(path).read_text(encoding='utf-8'))
def lines(path):
    path=remember(path)
    opener=gzip.open if path.suffix=='.gz' else open
    with opener(path,'rt',encoding='utf-8') as f:return [json.loads(line) for line in f]
def write(name,value):
    with (HERE/name).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=True,indent=2);f.write('\n')
def noise(a,b):return abs(a-b)/((a+b)/2)
def p99_safe(d,c):return c<=d and c<=479.0
def tpot_safe(d,c,n):return (d-c)/d>=max(.03,2*n)


def main():
    HERE.mkdir(parents=True,exist_ok=True)
    ledger=BASE/'load-ledger.jsonl';before=sha(ledger);entries=lines(ledger)
    charged=[r for r in entries if 'charged_total_seconds' in r][-1]['charged_total_seconds'];assert charged==50762
    previous=read(REV/'preregistration.json');old_budget=read(REV/'budget-reservation.json')
    stop=read(PRIOR/'plan-stop.json');assert stop['no_further_native_arms'] is True
    assert old_budget['old_C30_released_seconds']==750 and old_budget['old_C30_pending_seconds']==0
    phase='native_C30_w4_RP2_DG22_ABBA_infra2_v1'
    phases=[r for r in entries if r.get('phase')==phase]
    billed=[r for r in phases if r.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION']
    assert len(billed)==4 and sum(r['charged_seconds'] for r in billed)==1000
    assert len([r for r in phases if r.get('event')=='PHASE_CLOSED' and r.get('state')=='complete'])==4
    runtime=read(PRIOR/'candidate-runtime.json');seal=read(PRIOR/'source-candidate.json')
    binary_checks={name:{'path':value['path'],'sha256':sha(remember(value['path'])),'expected_sha256':value['sha256']}
                   for name,value in runtime.items()}
    assert all(v['sha256']==v['expected_sha256'] for v in binary_checks.values())
    source_checks={name:sha(remember(Path(seal['source_root'])/name))==digest for name,digest in seal['candidate_source_files'].items()}
    assert len(source_checks)==19 and all(source_checks.values())
    old_owner=read(BASE/'dispatch-owner.json');assert old_owner['state']=='closed'
    historical_processes={}
    historical_D=[]
    for index in range(1,5):
        arm=BASE/f'dg30v2/a{index:02d}';batch=arm/'batches/c030-gateway'
        assert read(arm/'result.json')['state']=='complete'
        closure=read(batch/'native-observer-parent-closure.json');assert closure['passed']
        for row in lines(batch/'resources.jsonl'):
            for p in row['processes']:
                historical_processes[p['pid'],p['create_time']]=p.get('role')
        if index in (2,3):
            native=read(batch/'artifacts/profile_export_aiperf.json')
            arm_summary=read(REPORT/f'arm-{index:02d}/summary.json')
            contexts=lines(REPORT/f'arm-{index:02d}/decode-guard-context.jsonl.gz')
            stages=lines(REPORT/f'arm-{index:02d}/request-stage-index.jsonl.gz')
            assert len(contexts)==len(stages)=={2:1541,3:1562}[index]
            historical_D.append({'historical_arm':index,'native_N':len(contexts),'TTFT_P99_ms':native['time_to_first_token']['p99'],
                'all_request_mean_TPOT_ms_per_Mock_work_unit':arm_summary['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],
                'successful_RPS':native['request_throughput']['avg'],'context_and_stage_counts_match':True})
    probe=[]
    for (pid,creation),role in historical_processes.items():
        try:
            current=psutil.Process(pid)
            state='SAME_IDENTITY_STILL_ALIVE' if abs(current.create_time()-creation)<.001 else 'PID_REUSED_NOT_OWNED_IDENTITY'
        except psutil.NoSuchProcess:state='CLOSED_NO_SUCH_PROCESS'
        except psutil.AccessDenied:state='UNKNOWN_ACCESS_DENIED'
        probe.append({'pid':pid,'create_time':creation,'historical_role':role,'current_status':state})
    assert not any(p['current_status']=='SAME_IDENTITY_STILL_ALIVE' for p in probe)
    admission_text=remember(BASE/'admission.py').read_text(encoding='utf-8')
    node=next(n for n in ast.parse(admission_text).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='LIMITS' for t in n.targets))
    limits=eval(compile(ast.Expression(node.value),'inherited-static-limits','eval'),{'__builtins__':{},'GIB':1<<30})
    assert limits['load_limit_seconds']==86400
    protected=14640;pending_C64=1000;unspent=86400-charged-protected;unreserved=unspent-pending_C64
    assert unreserved==19998
    numeric_checks={'P99_pair_bound_cannot_use_historical_B24_slack':not p99_safe(465.85102,466),
        'P99_absolute_479ms_bound':not p99_safe(480,479.0000001),
        'P99_exact_equality_allowed':p99_safe(478.97168,478.97168),
        'TPOT_below_three_percent_fails':not tpot_safe(100,97.00001,0),
        'TPOT_control_noise_twice_rule':not tpot_safe(100,96.1,.02),
        'control_TTFT_noise_over_five_percent_fails':noise(465,491)>.05}
    assert all(numeric_checks.values())
    contract={'schema':'DG22_TPOT_opportunity_numeric_acceptance_contract_v1','status':'FROZEN_NUMERIC_RULES_OFFLINE_ONLY_NO_LOAD_ADMISSION',
      'control':'same-round frozen DG22','formal_frozen_baseline':'B24','order':['DG22','C','C','DG22'],'pairs':[[1,2],[4,3]],
      'layout':{'concurrency':30,'workers':4,'record_processors':2,'issue_seconds':60,'observed_native_peak_required':30},
      'per_pair':{'candidate_TTFT_P99_ms_max_absolute':479.0,'candidate_TTFT_P99_must_be_no_greater_than_same_round_DG22':True,
          'TTFT_compare_full_original_precision':True,'minimum_TPOT_arithmetic_mean_gain':'max(0.03,2*abs(D1_TPOT-D4_TPOT)/mean(D1_TPOT,D4_TPOT))',
          'max_TTFT_P50_regression_fraction':previous['max_ttft_p50_regression_fraction'],
          'max_TTFT_P95_regression_fraction':previous['max_ttft_p95_regression_fraction'],
          'max_success_RPS_regression_fraction':.03,'max_work_throughput_regression_fraction':.03,
          'max_gateway_CPU_per_success_regression_fraction':previous['max_gateway_cpu_seconds_per_success_regression_fraction'],
          'max_gateway_peak_RSS_regression_fraction':previous['max_gateway_peak_rss_regression_fraction']},
      'shared_gate':{'DG22_TTFT_P99_noise_definition':'abs(D1_P99-D4_P99)/mean(D1_P99,D4_P99)','maximum_TTFT_P99_noise_fraction':.05},
      'errors_timeouts_cancellations_missing_records_leaked_work_allowed':0,'UNKNOWN_never_passes':True,
      'each_pair_required_no_averaging':True,'any_pair_TTFT_violation_stops_retention_decision':True,
      'populations':'Every native request in each actual completed arm; no equal-completion truncation, startup removal or work weighting',
      'metric_windows':previous['metric_windows'],'no_new_C64':True,
      'independent_confirmation':'Only after BOTH primary pairs and all gates pass; unused new input order, same C30 configuration and frozen variants',
      'offline_prerequisite':{'both_historical_DG22_tracks_must_have_validated_support_and_nonzero_opportunity':True,
          'alternative_TPOT_saving_lower_bound_strictly_positive':True,'alternative_minus_original_first_body_conservative_upper_bound_max_ms':0,
          'include_both_nodes_TPOT_and_first_body_errors':True,'if_existing_first_body_loss_is_clipped_nonnegative_require_exactly_zero':True,
          'target_occupancy_cell_independent_validation_required':True,'no_future_feedback_no_cross_node_speed_pooling_no_Mock_formula_or_node_label':True,
          'adjacent_direction_distance_and_temporal_split_rule':'PENDING owner freeze before opportunity assessment; missing target-validation support means keep original and NO_GO',
          'exact_cell_flow_existing_redirects_init_and_22p2_rule_unchanged':True},
      'current_gate_status':'UNKNOWN_PENDING_OFFLINE_EVIDENCE','candidate_implemented':False,'candidate_binary_sha256':None,
      'new_round_performance':[{'pair':i,'status':'UNKNOWN_NOT_MEASURED','absolute_TTFT_P99_ms':None,'all_request_mean_TPOT':None,'RPS':None,'work_per_second':None,'relative_changes':None,'TTFT_safety_margin_ms':None} for i in (1,2)],
      'no_go_policy':'If either track lacks reliable target-cell validation or a supported opportunity, stop this candidate offline; no native charge or performance claim'}
    resources={'schema':'DG22_TPOT_opportunity_resources_budget_audit_v1','status':'READ_ONLY_CONTRACT_NOT_LIVE_ADMISSION',
      'charged_seconds':charged,'budget_limit_seconds':86400,'protected_seconds':protected,'nonprotected_unspent_seconds':unspent,
      'C64_deferred_pending_seconds':pending_C64,'old_C30_released_seconds':750,'completed_C30_infra2_pending_seconds':0,
      'new_opportunity_reserved_seconds':0,'genuinely_unreserved_seconds':unreserved,
      'conditional_primary_ABBA_quote_seconds_NOT_RESERVED':1000,'conditional_confirmation_quote_seconds_NOT_RESERVED':1000,
      'old_failed_setup_charge_seconds_retained':250,'previous_complete_ABBA_charge_seconds':1000,
      'per_activated_arm_charge_seconds':250,'charge_failed_activations':True,'postprocessing_failure_never_replays_load':True,
      'memory':{'prearm_floor_bytes':max(14495514624,limits['prestart_memory_floor_bytes']),'stable_seconds':30,'sample_interval_seconds':5,
          'fresh_preflight_recheck_required':True,'native_start_floor_bytes':12884901888,
          'runtime_floor_bytes':max(8053063680,limits['memory_floor_bytes']+limits['next_action_memory_reserve_bytes']),
          'all_actually_applicable_stricter_rules_win':True},'inherited_hard_limits':limits,
      'inventory':'Fresh full union inventory/file-ID dedup + next complete-action forecast and audit/finish reserves required only if offline gate passes; not run or admitted now',
      'current_host_snapshot_NOT_ADMISSION':{'at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'available_memory_bytes':psutil.virtual_memory().available,'free_disk_bytes':psutil.disk_usage(BASE.anchor).free},
      'dispatch_owner':old_owner,'historical_identity_probe':probe,'no_process_intervention':True,
      'control_DG22_binary':binary_checks['candidate'],'formal_B24_binary':binary_checks['control'],'Mock_binary':binary_checks['mock'],
      'source_seal_sha256':sha(PRIOR/'source-candidate.json'),'sealed_DG22_source_files_verified':source_checks,
      'historical_DG22_metrics_NOT_new_round_controls':historical_D,'ledger_sha256':before,
      'no_budget_or_ownership_reset':True,'no_caches_chunking_lengths_seed_layout_or_observer_change':True,
      'future_source_and_runner_admission':'Required after supported offline opportunity, isolated implementation, directed validation, independent review and binary/config seals; absent now',
      'candidate_slot_and_cutoff':'Preserve inherited slots and timebox; do not infer a new formal-candidate slot or fresh budget from this directory',
      'numeric_boundary_checks':numeric_checks,'sources_sha256':SOURCES,'new_load_seconds':0}
    assert sha(ledger)==before and all(sha(path)==digest for path,digest in SOURCES.items())
    write('performance-contract.json',contract);write('resources-budget-audit.json',resources)
    freeze={'schema':'DG22_TPOT_numeric_contract_offline_freeze_v1','no_load_authorization':True,'new_reserved_seconds':0,
            'files_sha256':{name:sha(HERE/name) for name in ('audit-preregistration.py','performance-contract.json','resources-budget-audit.json')},'ledger_sha256':before}
    write('FREEZE.json',freeze)
    text=['# DG22 对照、保持 TTFT 并降低 TPOT：离线事前约束','',
          '数值验收已事前冻结；不构成实现、预算预留或发压准入。双历史轨迹的目标档独立验证/邻档支持/非零机会尚待核实；缺失即离线 NO_GO，两组新性能为 UNKNOWN。','',
          '|项目|要求|','|---|---|','|直接对照与顺序|同轮 DG22 / C / C / DG22；正式冻结仍是 B24|',
          '|TTFT P99 每对|C ≤ 同轮DG22，且 ≤479.0 ms；原精度比较，不平均抵消|',
          '|全请求均值 TPOT 每对|下降≥max(3%, 2×同轮两个DG22均值TPOT波动率)|',
          '|控制 P99 噪声|abs(D1−D4)/mean(D1,D4)>5%不判胜|',
          '|保护门|P50+5%、P95+3%、RPS/work最多降3%、CPU/成功+10%、gateway峰RSS+15%|',
          '|正确性|错误/超时/取消/漏记录/泄漏0；真实C30、worker4、RP2|',
          '|内存|13.5GiB连续30s及fresh复检；native启动12GiB；运行7.5GiB及所有适用更严门|','',
          '账本50762/86400；保护14640；C64独立待用1000；已完成C30待用0；旧未激活750已释放；真正未预留19998秒。本目录新增预留0、新负载0。未来主ABBA/条件独立复验各1000只是报价，不占用预算。',
          '冻结DG22 binary及19份源码、B24/Mock identity已核对；原dispatch-owner关闭，历史PID+creation逐一只读核对，结果见JSON。瞬时RAM/disk仅观察，未执行完整资源入场，不应写admitted。',
          '有限顺序/种子、节点参数、工作单位、初始化4次成功无重试、排空、原生AIPerf、观察器和布局保持；不改命中率/输出长度/分块，不挪等待改善表面指标；不发C64。','']
    with (HERE/'PREREGISTRATION.md').open('x',encoding='utf-8') as f:f.write('\n'.join(text))
    print(json.dumps({'numeric_contract_frozen':True,'charged':charged,'unreserved':unreserved,'new_reserved':0,'source_files':len(source_checks),'historical_process_identities':len(probe),'new_load_seconds':0},ensure_ascii=True))


if __name__=='__main__':main()
