"""Read-only O/P/P/O paired verdict; no load or cache mutation."""
from pathlib import Path
import argparse
import json
import math

ORDER=('O','P','P','O')
PAIRS=((1,2),(4,3))
LIMITS={'TTFT_P50':.05,'TTFT_P95':.03,'TPOT':.03,'RPS':.03,
        'work_per_second':.03,'CPU_per_success':.10,'gateway_RSS':.15}
REQUIRED=('all_requests_successful','no_errors_timeouts_cancellations','no_missing_records',
          'no_backend_leak','actual_C30_w4_RP2','resource_gates','initialization_actual_four_origins',
          'HIT_Do_zero','HIT_answer_provenance_correct','DG22_training_real_successful_origins_only',
          'explicit_DG22_full_cache','native_first_body_join_complete','request_equal_TPOT_reconstructed',
          'parser_binary_identity_bound','frozen_inputs_match')


def finite(value):return type(value) in (int,float) and math.isfinite(value)
def metrics(a):
    return {'TTFT_P99':a['native_TTFT_ms']['p99'],'TTFT_P50':a['native_TTFT_ms']['p50'],
            'TTFT_P95':a['native_TTFT_ms']['p95'],
            'first_body_TTFT_P99':a['first_body_TTFT_ms']['p99'],
            'TPOT':a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],
            'RPS':a['native_request_throughput']['avg'],'work_per_second':a['work_units_throughput'],
            'CPU_per_success':a['gateway_cpu_seconds_per_success'],'gateway_RSS':a['gateway_peak_rss_bytes']}


def noise(values):
    return abs(values[0]-values[1])/((values[0]+values[1])/2) if all(finite(x) and x>0 for x in values) else None


def evaluate(summary):
    if tuple(summary.get('order',()))!=ORDER:raise ValueError('Only O/P/P/O is registered')
    arms={a['index']:a for a in summary.get('arms',[])}
    if len(arms)!=len(summary.get('arms',[])):raise ValueError('Duplicate arm index')
    o_noise=noise([metrics(arms[i])['TTFT_P99'] for i in (1,4)]) if all(i in arms for i in (1,4)) else None
    p_noise=noise([metrics(arms[i])['TTFT_P99'] for i in (2,3)]) if all(i in arms for i in (2,3)) else None
    rows=[]
    for number,(oi,pi) in enumerate(PAIRS,1):
        if oi not in arms or pi not in arms:
            rows.append({'pair':number,'O_arm':oi,'P_arm':pi,'status':'NOT_MEASURED',
                         'valid_for_decision':False,'incremental_gain_supported':False});continue
        oa,pa=arms[oi],arms[pi];o,p=metrics(oa),metrics(pa)
        reductions={k:(o[k]-p[k])/o[k] if finite(o[k]) and finite(p[k]) and o[k]!=0 else None for k in o}
        quality={side:{key:arm.get('acceptance_checks',{}).get(key) is True for key in REQUIRED}
                 for side,arm in (('O',oa),('P',pa))}
        protection={key:(p[key]>=o[key]*(1-limit) if key in ('RPS','work_per_second') else p[key]<=o[key]*(1+limit))
                    if finite(o[key]) and finite(p[key]) else False for key,limit in LIMITS.items()}
        valid=(o_noise is not None and o_noise<=.05 and all(all(q.values()) for q in quality.values()) and
               all(finite(v) for v in (*o.values(),*p.values())))
        incremental={'native_P99_not_worse':finite(p['TTFT_P99']) and finite(o['TTFT_P99']) and p['TTFT_P99']<=o['TTFT_P99'],
                     'all_request_mean_TPOT_not_worse':finite(p['TPOT']) and finite(o['TPOT']) and p['TPOT']<=o['TPOT'],
                     'some_delivery_metric_strictly_improved':any(finite(p[k]) and finite(o[k]) and p[k]<o[k] for k in ('TTFT_P99','TPOT'))}
        rows.append({'pair':number,'O_arm':oi,'P_arm':pi,'O':o,'P':p,'reduction_fraction':reductions,
                     'P_minus_O':{k:p[k]-o[k] if finite(o[k]) and finite(p[k]) else None for k in o},
                     'native_P99_delta_ms':p['TTFT_P99']-o['TTFT_P99'] if finite(p['TTFT_P99']) and finite(o['TTFT_P99']) else None,
                     'first_body_P99_delta_ms':p['first_body_TTFT_P99']-o['first_body_TTFT_P99'] if finite(p['first_body_TTFT_P99']) and finite(o['first_body_TTFT_P99']) else None,
                     'correct_HIT_count_delta':pa['actual_correct_HIT']['verified']-oa['actual_correct_HIT']['verified'],
                     'correct_HIT_rate_delta_percentage_points':100*(pa['actual_correct_HIT']['rate_all_issued']-oa['actual_correct_HIT']['rate_all_issued']),
                     'quality':quality,'protection_gates':protection,'incremental_gates':incremental,
                     'valid_for_decision':valid,'incremental_gain_supported':valid and all(protection.values()) and all(incremental.values())})
    return {'schema':'DG22_parser_OPPO_incremental_verdict_v1','order':ORDER,
            'pairs':rows,'original_P99_noise_fraction':o_noise,'original_noise_limit_fraction':.05,
            'patched_P99_repeat_variation_fraction_descriptive':p_noise,
            'both_pairs_valid':all(r['valid_for_decision'] for r in rows),
            'both_pairs_incremental_gain_supported':all(r['incremental_gain_supported'] for r in rows),
            'no_averaging_pairs_to_hide_failure':True,
            'contemporaneous_B24_or_DG22_cache_disabled_controls':'NOT_MEASURED in this O/P/P/O round',
            'scope':'Incremental O/P DG22+full-cache only; not the old D/A or D/C goal and not native proof from544 controlled queries.',
            'qualification':'Two paired arms support only this registered primary round; no significance or independent confirmation claim.'}


def main():
    p=argparse.ArgumentParser();p.add_argument('summary',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise FileExistsError('Preserve prior verdict')
    a.output.write_text(json.dumps(evaluate(json.loads(a.summary.read_text('utf-8'))),ensure_ascii=False,indent=2)+'\n','utf-8')


if __name__=='__main__':main()
