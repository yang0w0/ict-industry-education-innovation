"""Read-only native evidence audit; writes only a new independent receipt."""
from pathlib import Path
import argparse
import collections
import gzip
import hashlib
import json
import math

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
CAMPAIGN=BASE/'dg30v2'
SCOPE='native_C30_w4_RP2_DG22_ABBA_infra2_v1'


def located(path):
    path=Path(path)
    return path if path.exists() else Path(str(path)+'.gz')


def data(path):
    path=located(path)
    raw=path.read_bytes()
    return gzip.decompress(raw) if path.suffix=='.gz' else raw


def read(path): return json.loads(data(path))
def lines(path): return [json.loads(line) for line in data(path).splitlines()]
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def ids(rows): return {(r['pid'],r['create_time']) for r in rows}
def equal(a,b): return math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10)


def audit_arm(index,kind,plan):
    root=CAMPAIGN/f'a{index:02d}';b=root/'batches/c030-gateway'
    result=read(root/'result.json');window=read(b/'window.json');protocol=read(root/'protocol.json')
    assert (result['state'],result['kind'],result['index'],result['case'])==('complete',kind,index,'c030-gateway')
    assert window['state']=='complete' and window['exit_code']==0 and window['scope']==SCOPE
    for key,value in {'concurrency':30,'workers':4,'record_processors':2,'planned_requests':6000}.items():assert window[key]==value
    argv=read(b/'launch.json')['argv']
    for flag,value in [('--concurrency','30'),('--workers-max','4'),('--record-processors','2'),('--benchmark-duration','60'),('--request-count','6000')]:
        assert argv.count(flag)==1 and argv[argv.index(flag)+1]==value
    binary=plan['runtime']['control' if kind=='B24' else 'candidate']
    assert protocol['runtime_binary_sha256']==binary['sha256']==sha(binary['path'])
    assert sha(protocol['input_file'])==plan['input_sha256'] and sha(protocol['labels_file'])==plan['labels_sha256']
    assert (protocol['scope'],protocol['arm_kind'])==(SCOPE,kind)
    normalized=read(b/'configuration-verification.json')
    assert normalized['passed'] and normalized['cache_dependencies_disabled']
    assert normalized['normalized_config']['cache']['enabled'] is False
    assert normalized['normalized_config']['cache']['l3']['enabled'] is False
    matrix=read(b/'matrix-integrity-verification.json')
    count=result['issued'];counters=matrix['native_counters']
    assert matrix['passed'] and not matrix['issues']
    assert counters['issued']==counters['completed_including_errors']==count
    assert counters['errors']==counters['cancelled']==0
    assert matrix['raw_HTTP_status_counts']=={'200':count} and not matrix['all_raw_error_classification']
    assert matrix['all_raw_SSE_complete_count']==matrix['all_raw_records_including_errors']==matrix['all_trace_records_including_errors']==count
    raw=lines(b/'artifacts/profile_export_raw.jsonl')
    assert len(raw)==count and all(r['status']==200 and not r['metadata'].get('was_cancelled') for r in raw)
    assert len({r['metadata']['x_request_id'] for r in raw})==count
    workers={r['metadata']['worker_id'] for r in raw};assert len(workers)==4
    proof=read(b/'layout-verification.json');registry=read(b/'artifacts/native-record-end-v1/registry.json')
    assert proof['passed'] and not proof['issues'] and proof['worker_count']==4 and proof['record_processor_count']==2
    actual_workers=proof['actual_worker_pids_with_creation'];actual_rp=proof['actual_record_processor_pids_with_creation']
    assert len(ids(actual_workers))==4 and len(ids(actual_rp))==2
    assert {r['service_id'] for r in actual_workers}==workers
    assert registry['valid'] and ids(actual_rp)==ids(registry['writers'])
    resources=lines(b/'resources.jsonl');observed=ids([p for row in resources for p in row['processes']])
    assert ids(actual_workers).union(ids(actual_rp))<=observed
    assert not any(row.get('inventory_errors') for row in resources)
    assert all(p['rss']>=0 for row in resources for p in row['processes'])
    marker=read(b/'record-end-observation-verification.json')
    assert marker['passed'] and not marker['failures'] and marker['expected']==marker['rows']==marker['unique_UUIDs']==count
    assert marker['observed_read_marker_concurrency']['peak']==proof['actual_peak']==30
    for name in ('native-observer-parent-closure.json','native-processor-ownership-verification.json','dual-backend-quiescence.json',
                 'final-resource-check.json','final-role-resource-check.json'):
        assert read(b/name)['passed'],name
    cost=read(b/'backend-cost-verification.json')
    assert cost['passed'] and cost['count_complete'] and not cost['issues']
    assert cost['all_Do_call_counts_observed'] and cost['conditional_no_channel_overflow']
    assert cost['selected_native_requests']==count and cost['total_known_Do_calls_including_four_primes']==count+4
    assert cost['actual_dual_quiescence_v2']['passed']
    init=read(b/'native/prime/strict-initialization.json')
    assert init['passed'] and init['requests']==4 and init['single_dispatch_each']
    assert len(set(init['request_ids']))==4 and len(init['source_request_join'])==4
    assert all(row['request_id']==row['response_request_id']==init['request_ids'][i] for i,row in enumerate(init['source_request_join']))
    stable=read(root/'stable-headroom.json');start=read(b/'native-start-headroom.json')
    prearm_min=min(row['available'] for row in stable['samples']);runtime_min=min(row['available_memory_bytes'] for row in resources)
    assert stable['passed'] and stable['scope']==SCOPE and stable['seconds']>=30 and len(stable['samples'])==7
    assert prearm_min>=14495514624 and start['available']>=start['required']>=12884901888 and runtime_min>=8053063680
    assert start['owned_RSS_identity_complete'] and {p['role'] for p in start['owned_processes']}=={'controller_capture','mock','mock-slow','gateway'}
    native=read(b/'artifacts/profile_export_aiperf.json')
    assert native['request_count']['avg']==count and native['is_complete'] and not native['was_cancelled']
    return {'index':index,'kind':kind,'issued':count,'native_errors':0,'cancelled':0,'HTTP_200':count,'SSE_complete':count,
            'actual_peak':30,'worker_count':4,'record_processor_count':2,'actual_workers':actual_workers,'actual_record_processors':actual_rp,
            'init_four_exact_join_no_retry':True,'quiescence_and_process_closure_passed':True,'all_backend_calls_including_init':count+4,
            'precise_remote_lifetime_complete':cost['precise_remote_lifetime_complete'],
            'prearm_min_bytes':prearm_min,'native_start_available_bytes':start['available'],'runtime_min_bytes':runtime_min,
            'normalized_config_sha256':normalized['normalized_sha256'],'native_TTFT_ms':native['time_to_first_token'],
            'native_success_RPS':native['request_throughput']['avg'],
            'source_artifacts':{str(located(b/name)):sha(located(b/name)) for name in ('window.json','layout-verification.json','matrix-integrity-verification.json',
                 'backend-cost-verification.json','record-end-observation-verification.json','native-observer-parent-closure.json','resources.jsonl')}}


def audit_verdict(report_dir,arms):
    summary=read(report_dir/'SUMMARY.json');verdict=read(report_dir/'verdict.json');reg=read(HERE/'preregistration.json')
    s={arm['index']:arm for arm in summary['arms']};assert len(s)==4 and summary['phase']==SCOPE
    for arm in arms:
        a=s[arm['index']]
        assert a['issued']==arm['issued'] and a['native_TTFT_ms']==arm['native_TTFT_ms']
        assert equal(a['native_request_throughput']['avg'],arm['native_success_RPS'])
        assert a['effective_client_layout_witness']['passed']
    p99=[arms[i]['native_TTFT_ms']['p99'] for i in (0,3)]
    noise=abs(p99[0]-p99[1])/((p99[0]+p99[1])/2)
    required=max(reg['min_ttft_p99_improvement_fraction'],reg['noise_multiplier']*noise)
    assert equal(noise,verdict['baseline_noise_fraction']) and equal(required,verdict['required_p99_gain_fraction'])
    assert reg['min_ttft_p99_improvement_fraction']==.05
    if noise>reg['max_baseline_noise_fraction']:
        assert 'baseline_P99_noise_exceeds_preregistered_limit' in verdict['failed_gates']
        assert verdict['first_failed_gate']=='baseline_P99_noise_exceeds_preregistered_limit'
        assert not verdict['main_quantitative_gate_passed']
    metrics=[('TTFT_P99_ms',lambda a:a['native_TTFT_ms']['p99'],'gain',None),
             ('TTFT_P50_ms',lambda a:a['native_TTFT_ms']['p50'],'increase','max_ttft_p50_regression_fraction'),
             ('TTFT_P95_ms',lambda a:a['native_TTFT_ms']['p95'],'increase','max_ttft_p95_regression_fraction'),
             ('TPOT_all_request_mean_ms_per_Mock_unit',lambda a:a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],'increase','max_all_request_mean_tpot_regression_fraction'),
             ('native_success_RPS',lambda a:a['native_request_throughput']['avg'],'decrease','max_success_rps_regression_fraction'),
             ('Mock_work_units_per_second',lambda a:a['work_units_throughput'],'decrease','max_work_units_throughput_regression_fraction'),
             ('gateway_sampled_CPU_seconds_per_success',lambda a:a['gateway_cpu_seconds_per_success'],'increase','max_gateway_cpu_seconds_per_success_regression_fraction'),
             ('gateway_sampled_peak_RSS_bytes',lambda a:a['gateway_peak_rss_bytes'],'increase','max_gateway_peak_rss_regression_fraction')]
    comparisons=[]
    for pair,(old,new) in enumerate(reg['pairs'],1):
        for name,fn,direction,key in metrics:
            x,y=fn(s[old]),fn(s[new]);delta=(y-x)/x;limit=required if direction=='gain' else reg[key]
            passed=-delta>=limit if direction=='gain' else delta<=limit if direction=='increase' else delta>=-limit
            matching=[r for r in verdict['comparisons'] if r['pair']==pair and r['metric']==name]
            assert len(matching)==1
            r=matching[0]
            assert equal(x,r['B24']) and equal(y,r['DG22']) and equal(delta,r['relative_change']) and equal(limit,r['limit_fraction']) and passed==r['passed']
            comparisons.append({'pair':pair,'metric':name,'relative_change':delta,'limit_fraction':limit,'passed':passed})
    expected_failed=[f"pair_{r['pair']}:{r['metric']}" for r in comparisons if not r['passed']]
    assert all(gate in verdict['failed_gates'] for gate in expected_failed)
    assert verdict['candidate_retained'] is False and verdict['retained_baseline']=='B24'
    if expected_failed:
        assert not verdict['main_quantitative_gate_passed']
        assert verdict['recommendation']=='reject_C30_DG22_keep_B24_no_parameter_sweep'
    assert summary['common_input_work_mismatches']==summary['jitter_comparison_mismatches']==0
    return {'summary_sha256':sha(report_dir/'SUMMARY.json'),'verdict_sha256':sha(report_dir/'verdict.json'),
            'baseline_noise_fraction':noise,'required_P99_gain_fraction':required,'independently_recomputed_comparisons':comparisons,
            'noise_formula':'abs(B24_arm1_P99-B24_arm4_P99)/mean(B24_arm1_P99,B24_arm4_P99)',
            'gain_formula':'max(0.05,2*baseline_noise_fraction)',
            'baseline_noise_limit_fraction':reg['max_baseline_noise_fraction'],
            'whole_candidate_comparison_passed':verdict['main_quantitative_gate_passed'],
            'expected_numerical_failures':expected_failed,'published_failed_gates':verdict['failed_gates'],
            'recommendation':verdict['recommendation'],'candidate_retained':False,'retained_baseline':'B24'}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--report-dir',type=Path);parser.add_argument('--write',action='store_true');args=parser.parse_args()
    plan=read(HERE/'plan.json');ledger=BASE/'load-ledger.jsonl';ledger_before=sha(ledger)
    assert plan['schema']==SCOPE and plan['initial_charge_seconds']==49762
    for path,digest in plan['files'].items():assert sha(path)==digest,'Frozen artifact changed: '+ascii(path)
    arms=[audit_arm(i,kind,plan) for i,kind in enumerate(('B24','DG22','DG22','B24'),1)]
    assert len({a['normalized_config_sha256'] for a in arms})==1
    entries=lines(ledger);charges=[r for r in entries if r.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION' and r.get('phase')==SCOPE]
    closed=[r for r in entries if r.get('event')=='PHASE_CLOSED' and r.get('phase')==SCOPE]
    assert len(charges)==len(closed)==4 and all(r['charged_seconds']==250 for r in charges)
    assert [r['arm'] for r in charges]==['B24','DG22','DG22','B24'] and all(r['state']=='complete' for r in closed)
    assert charges[-1]['charged_total_seconds']==50762
    output={'schema':'C30_infra2_independent_native_review_v1','status':'PASS_FOUR_ARM_EVIDENCE', 'scope':SCOPE,'arms':arms,
            'frozen_file_hashes_verified':len(plan['files']),'all_normalized_configurations_equal':True,
            'phase_charge_seconds':1000,'prior_failed_setup_charge_seconds':250,'charged_total_seconds':50762,
            'original_raw_records_total':sum(a['issued'] for a in arms),'no_requests_reissued':True}
    if args.report_dir:
        output['report_verdict_audit']=audit_verdict(args.report_dir.resolve(),arms)
        output['status']='PASS_EVIDENCE_AND_PREREGISTERED_VERDICT'
    assert sha(ledger)==ledger_before
    output['ledger_sha256']=ledger_before
    if args.write:
        path=HERE/'independent-native-review.json'
        with path.open('x',encoding='utf-8') as handle:json.dump(output,handle,ensure_ascii=True,indent=2);handle.write('\n')
    print(json.dumps({'status':output['status'],'issued':[a['issued'] for a in arms],'report_checked':bool(args.report_dir)},ensure_ascii=True))


if __name__=='__main__': main()
