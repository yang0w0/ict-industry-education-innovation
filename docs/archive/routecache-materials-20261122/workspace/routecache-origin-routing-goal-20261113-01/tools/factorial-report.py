"""Describe the predeclared eight-arm reverse factorial; no cross-build route claims."""
import argparse
import json
from pathlib import Path
from decision_report import compare,pool

ap=argparse.ArgumentParser();ap.add_argument('batch',type=Path);args=ap.parse_args()
b=args.batch
states={'old':['01-R0','08-R0'],'cache_only':['02-G-R0','07-G-R0'],
        'route_only':['03-R1','06-R1'],'combined':['04-G-R1','05-G-R1']}
data={k:pool([b/x for x in names]) for k,names in states.items()}
assert data['old']['gateway_sha256']==data['route_only']['gateway_sha256']
assert data['cache_only']['gateway_sha256']==data['combined']['gateway_sha256']
def metric(d):return {k:v for k,v in d.items() if k!='samples'}
def effect(a,c):
    return dict(P99_reduction_pct=100*(1-c['ttft']['p99']/a['ttft']['p99']),
        mean_TPOT_reduction_pct=100*(1-c['native_tpot_ms']['mean']/a['native_tpot_ms']['mean']),
        rps_change_pct=100*(c['rps']/a['rps']-1),
        both_strict_stop=a['current_zero_queue_stop_all'] is True and c['current_zero_queue_stop_all'] is True)
result=dict(scope='Local frozen C32/4Mock/60s factorial; whole sealed cache source changes plus guard-only config are the cache factor',
    no_speculation_delay='P100 is rejected separately; adopted route factor is C500 with delay0',
    state_arms=states,states={k:metric(d) for k,d in data.items()},
    route_old_cache=compare(b,[('01-R0','03-R1'),('08-R0','06-R1')]),
    route_new_cache=compare(b,[('02-G-R0','04-G-R1'),('07-G-R0','05-G-R1')]),
    pooled_effects=dict(cache=effect(data['old'],data['cache_only']),
        route=effect(data['old'],data['route_only']),combined=effect(data['old'],data['combined'])),
    descriptive_P99_interaction_ms=(data['combined']['ttft']['p99']-data['cache_only']['ttft']['p99'])-
        (data['route_only']['ttft']['p99']-data['old']['ttft']['p99']),
    limits=['Quantiles recomputed from native samples, never averaged round P99',
        'Cache comparisons cross two intentionally declared builds; routing comparisons remain within one build',
        'Two reversed repetitions do not establish a confidence interval, broad correctness or real-engine gains',
        'P99 interaction is descriptive and not additive causal stage timing; no formal D/G acceptance claim'])
out=b/'FACTORIAL-METRICS.json';assert not out.exists()
out.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result['pooled_effects']))
