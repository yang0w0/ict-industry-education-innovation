"""Unscored C8 diagnostic snapshot. Missing terminal credit counters remain unknown."""
from pathlib import Path
import json
import math
import statistics
import independent_verify as strict
from matrix_timed_verify_v2 import rows
from helpers import sha
from round_report import resource_summary

BASE=Path(__file__).resolve().parent


def make():
    component=BASE/'matrix-c008-gateway-closed-independent-component-audit-v1.json'
    audit=json.loads(component.read_text(encoding='utf-8'))
    if audit.get('component_checks_passed') is not True or audit.get('original_pair_not_promoted') is not True:
        raise ValueError('Closed component audit required; original failed pair must remain unpromoted')
    result={'schema':'unscored_C8_diagnostic_only_v1','original_controller_state':'incomplete1/2',
            'performance_acceptance':None,'formal_pairs_added':0,'source_component_sha256':sha(component),
            'native_credit_cancelled_O':None,'native_phase_errors_O':None,'charged_seconds':34262,
            'unit':'Mock output work unit, not real-model token','arms':{},
            'limitations':['No reconstructed NOTICE, no assumption that HTTP success implies successful credit return.',
                           'Native worker teardown warnings retained. No formal stability acceptance.',
                           'No target/pass determination or selective rerun from these diagnostic numbers.']}
    labels={v['session_id']:v for v in rows(BASE/'matrix-001/data/c008/labels.jsonl')}
    for role in ('direct','gateway'):
        batch=BASE/'matrix-001/batches'/('c008-'+role)
        strict.require_closed(batch)
        native=json.loads((batch/'artifacts/profile_export_aiperf.json').read_text(encoding='utf-8'))
        values=[]; new=[]; count=0
        for row in rows(batch/'artifacts/profile_export_raw.jsonl'):
            decoded=strict.decode_sse(row)
            if decoded['errors'] or decoded['tpot_ms'] is None:raise ValueError('Incomplete client record')
            count+=1;values.append(decoded['tpot_ms'])
            if labels[row['metadata']['conversation_id']]['cohort']=='NEW':new.append(decoded['tpot_ms'])
        full=(json.loads((batch/'matrix-integrity-verification.json').read_text(encoding='utf-8'))['strict_result']
              if role=='direct' else audit['all_SSE_usage_header_cache_provenance'])
        result['arms'][role]={'complete_client_records':count,'actual_cohorts':full['cohort_counts'],
            'native_TTFT_ms':native['time_to_first_token'],'whole_request_TPOT_arithmetic_mean_ms':statistics.fmean(values),
            'NEW_generation_window_nearest_rank_P99_ms':sorted(new)[math.ceil(.99*len(new))-1],
            'observed_client_request_errors':full['request_error_classification'],
            'output_counts':full['counts'],'groups':full['groups'],'true_REPEAT_L3':full['repeat_real_l3_hit_rate'],
            'native_request_throughput':native.get('request_throughput'),
            'native_output_delivery_throughput':native.get('output_token_throughput'),
            'native_business_duration':native.get('benchmark_duration'),
            'read_marker':audit['marker_gate'] if role=='gateway' else json.loads((batch/'record-end-observation-verification.json').read_text(encoding='utf-8')),
            'resources':resource_summary(batch/'resources.jsonl'),
            'native_appendix':str(batch/'artifacts/profile_export_aiperf.json')}
    path=BASE/'matrix-001/c008-diagnostic-snapshot-v1.json'
    with path.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    return {role:{k:v for k,v in data.items() if k in ('complete_client_records','whole_request_TPOT_arithmetic_mean_ms','NEW_generation_window_nearest_rank_P99_ms')}
            for role,data in result['arms'].items()}


if __name__=='__main__':
    print(json.dumps(make()))
