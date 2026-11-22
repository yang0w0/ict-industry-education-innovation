import json,pathlib
R=pathlib.Path(__file__).resolve().parent
OLD=R.parent/'routecache-real4-c64-update-20261117'
current=json.loads((R/'comparison-summary.json').read_text())['pairs'][0]
previous=json.loads((OLD/'comparison-summary.json').read_text())['pairs'][0]
def window(w):
 return {k:w[k] for k in ['requests','errors','error_pct','oracle_accuracy_pct','truncated','peak_concurrency','ttft_ms','origin_ttft_ms','cache_hit_ttft_ms','rps','e2e_ms','reuse_quality','phase_metrics','dispatch_span_seconds']}
def tail(folder):
 d=json.loads((folder/'C64-G/diagnostics/after-latency-phases.json').read_text())
 return {'includes_seed_window':True,'observed':d['ttft']['observed'],'slow_fraction':d['slow_fraction'],'slow_tail':d['ttft']['slow_tail']}
def distribution(folder):
 b=json.loads((folder/'C64-G/diagnostics/before-instances.json').read_text())['candidates']
 a=json.loads((folder/'C64-G/diagnostics/after-instances.json').read_text())['candidates']
 before={x['instance']:x['ttft_sample_count'] for x in b}
 return {x['instance']:x['ttft_sample_count']-before[x['instance']] for x in a}
result={'current':{'direct':window(current['direct']),'gateway':window(current['gateway'])},'previous':{'direct':window(previous['direct']),'gateway':window(previous['gateway'])},'current_gateway_tail':tail(R),'current_backend_completed_ttft_samples':distribution(R),'previous_backend_completed_ttft_samples':distribution(OLD),'caveat':'Previous/current runs are separate windows, not randomized paired causal proof; current direct and gateway use identical input files and matching settings.'}
(R/'optimization-summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps({'current':{role:{k:current[role][k] for k in ['requests','errors','oracle_accuracy_pct','ttft_ms','rps']} for role in ['direct','gateway']},'distribution':result['current_backend_completed_ttft_samples']},ensure_ascii=True))
