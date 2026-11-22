import argparse,hashlib,json,math
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args();r=a.root
sha=lambda f:hashlib.sha256(Path(f).read_bytes()).hexdigest()
def save(f,j):
    with Path(f).open('x',encoding='utf8') as s:json.dump(j,s,ensure_ascii=False,sort_keys=True,indent=2)
protocol_sha=sha(r/'protocol.json')
ref={'schema':'extreme_G_reference_protocol_v1','protocol_sha256':protocol_sha,'user_requirement_sha256':sha(r/'main/user-full-range-requirement.txt'),'matrix_path':str(r/'a/full-range-matrix-v2.json'),'matrix_sha256':sha(r/'a/full-range-matrix-v2.json'),'arms':['G'],'scenario':'mixed','cache_state':'fixed4sources+64warm@12RPS','input_scope':'unchanged original short v9 corpus','steps':[12,18,24,36,48,72,96,144,192,256],'consecutive_failures_to_stop':2,'probe_seconds':60,'probe_seed':2026110101,'refinement_max':3,'refinement':'even midpoint of last stable and first greater unstable; stop resolution2','formal_seconds':600,'formal_rounds':3,'formal_seeds':[2026110101,2026110102,2026110103],'formal_selection':'highest new G-only short stable; if any formal round unstable retain failure and try next lower new short stable once with3fresh formal rounds','extreme_low':'strict RPS < G_ref/10; exact boundary is mandatory; cutoff null until3valid600s confirmations','G_ref':'highest independently confirmed new G reference in bounded search; report first failure and unresolved upper limits, never exact unlimited capacity','production_strategy':{'gateway_binary_sha256':'9745cbcd9322f8d76f15f0fbdb6602a5adad172ca7168a488f6349fadc30d95f','cache.enabled':False,'cache.l3.enabled':False,'routing.max_concurrency_per_instance':32,'routing.queue.enabled':False,'timeouts_transport_and_Mock_curve':'unchanged'},'capacity_criteria':'all business complete successful; TTFT P99<=1500ms; pre-registered NEWwindow<=35ms/unit; registered arrival precision/backlog; allsource/resource/control/lifecycle gates','limits':'original1GiB/768MiB/112MiB/64MiB;7GiB live,512MiB nextaction reserve;32GiB aggregate hard24GiB early;32GiB disk reserve','source_manifest_sha256':sha(r/'source-manifest.json'),'driver_path':str(r/'main/run-g-reference.py'),'driver_sha256':sha(r/'main/run-g-reference.py'),'old_O12':'retain pre-amendment negative exploration, never used in G selection; historical observations known, no claim of complete researcher blinding','G_data_only_for_selection':True,'maximum_formal_arms':6,'all_failed_and_unactivated_cells_retained':True,'full_range_goal_complete':False}
save(r/'main/reference-protocol.json',ref)
paths=[r/'batches'/n/'run/runtime-observation/runtime-samples.jsonl' for n in ['qa-d4','qa-g3','qa-o2','qa-reject2','qa-stop2','b-d-12','b-g-12','b-o-12']]
observed=[]
for path in paths:
    if path.exists():
        rows=path.read_bytes().splitlines(keepends=True)
        observed.append({'path':str(path),'sha256':sha(path),'samples':len(rows),'bytes':sum(map(len,rows)),'maximum_bytes_per_sample':max(map(len,rows))})
rate=max(j['maximum_bytes_per_sample'] for j in observed)
cap=max(16*1048576,math.ceil((rate*660*1.5+1048576)/1048576)*1048576)
assert cap<=128*1048576
save(r/'main/observer-budget.json',{'schema':'extreme_G_reference_observer_budget_v1','protocol_sha256':protocol_sha,'reference_protocol_sha256':sha(r/'main/reference-protocol.json'),'scope':'G-only600s reference','cap_bytes':cap,'formal_seconds':600,'source_warm_and_drain_allowance_seconds':60,'factor':1.5,'finish_extra_bytes':1048576,'maximum_observed_bytes_per_second':rate,'formula':'ceilMiB(max observed per1s sample*(600+60)*1.5+1MiB)','full_observation_no_drops':True,'observations':observed,'same_original_resource_caps':True})
print(json.dumps({'reference_protocol_sha256':sha(r/'main/reference-protocol.json'),'observer_budget_sha256':sha(r/'main/observer-budget.json'),'observer_cap_bytes':cap,'max_observed_bytes_per_sample':rate}))
