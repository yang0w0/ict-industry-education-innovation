"""Tiny synthetic pre-registration verdict tests; never parse measured arms."""
import ast
import copy
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent
tree=ast.parse((HERE/'analyze.py').read_text('utf-8'))
namespace={'math':math}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('numeric','evaluate')],type_ignores=[]),'evaluate-fixture','exec'),namespace)
reg=json.loads((HERE/'preregistration.json').read_text('utf-8'))
base={'native_TTFT_ms':{'p99':100,'p50':50,'p95':90},'groups':{'ALL':{'delivery_TPOT_ms_per_Mock_unit':{'avg':10}}},
    'native_request_throughput':{'avg':20},'work_units_throughput':1000,'gateway_cpu_seconds_per_success':.001,
    'gateway_peak_rss_bytes':10000,'completion_counts':{'issued':100,'successful_complete':100,'native_errors':0,
        'cancelled':0,'timeouts':0,'failed':0,'missing_request_records':0,'missing_TPOT':0},'real_backend_calls':100,
    'decision_evidence':{'selected_request_records':100,'decisions':100,'selection_interval_ms':{'count':100}},
    'resources':{'issues':[],'inventory_error_samples':0}}
summary={'arms':[dict(copy.deepcopy(base),index=i) for i in range(1,5)],'common_input_count':100,
    'common_input_work_mismatches':0,'common_inputs_routed_to_both_nodes':20,'jitter_comparison_mismatches':0,
    'jitter_comparison_covered_inputs':80,'jitter_comparison_cross_node_inputs':20}
for arm in summary['arms'][1:3]:arm['native_TTFT_ms']['p99']=90
assert namespace['evaluate'](summary,reg,True)['main_quantitative_gate_passed']
cases=['passes_valid_pairs']
for name,change in [
    ('missing_cpu',lambda v:v['arms'][1].update(gateway_cpu_seconds_per_success=None)),
    ('p50_regression',lambda v:v['arms'][1]['native_TTFT_ms'].update(p50=53)),
    ('baseline_noise',lambda v:v['arms'][3]['native_TTFT_ms'].update(p99=110)),
    ('work_mismatch',lambda v:v.update(common_input_work_mismatches=1)),
    ('jitter_mismatch',lambda v:v.update(jitter_comparison_mismatches=1)),
    ('jitter_missing',lambda v:v.update(jitter_comparison_cross_node_inputs=0)),
    ('record_missing',lambda v:v['arms'][2]['completion_counts'].update(missing_request_records=1))]:
    value=copy.deepcopy(summary);change(value)
    assert not namespace['evaluate'](value,reg,True)['main_quantitative_gate_passed'],name
    cases.append(name)
assert not namespace['evaluate'](summary,reg,False)['main_quantitative_gate_passed']
cases.append('correctness_tests_failed')
threshold=copy.deepcopy(summary)
for arm in threshold['arms'][1:3]:arm['native_TTFT_ms']['p99']=95
assert namespace['evaluate'](threshold,reg,True)['main_quantitative_gate_passed']
cases.append('exact_five_percent_threshold_passes')
value={'passed':True,'cases':cases,'native_data_parsed':False}
(HERE/'analysis-fixtures.json').write_text(json.dumps(value,indent=2)+'\n','utf-8')
print(str(len(cases))+' verdict fixtures passed; no native data parsed')
