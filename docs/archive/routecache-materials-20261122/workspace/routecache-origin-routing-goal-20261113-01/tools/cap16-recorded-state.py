"""Screen only original recorded admission states; never infer new queueing."""
import collections
import csv
import hashlib
import json
from pathlib import Path
from recompute import lines, stats

ROOT=Path(__file__).resolve().parents[1]
BATCH=ROOT/'runs/routing-wc08-screen-02'
out=ROOT/'analysis/cap16-recorded-state';out.mkdir(exist_ok=True)
all_rows=[];summaries={}
for arm in sorted(BATCH.iterdir()):
    if not (arm/'RESULT.json').exists():continue
    folder=arm/'gateway'
    audited={r['gateway_request_id']:r for r in json.loads((folder/'requests-audited.json').read_text('utf-8-sig'))}
    log=folder/'instance/gateway.log'
    for g in lines(log):
        rid=g.get('request_id')
        if rid not in audited:continue
        for e in g.get('route_decision_evidence',[]):
            load={f['candidate_backend_id']:f['value'] for f in e['fields'] if f['field']=='effective_inflight' and f.get('valid')}
            selected=e['selected_backend'];ids=e['candidate_backend_ids']
            assert set(load)==set(ids) and selected in load
            a=audited[rid]
            all_rows.append(dict(arm=arm.name,gateway_id=rid,selected=selected,
                recorded_selected_effective_inflight=load[selected],
                original_eligible=len(ids),cap16_eligible_in_recorded_state=sum(load[n]<16 for n in ids),
                cap16_would_exclude_original_choice=load[selected]>=16,
                cohort_offline_only=a['cohort'],cache_offline_only=a['cache_status'],
                visible_origin=a['generated_origin'],native_ttft_ms=a['native_ttft_ms']))
    sub=[r for r in all_rows if r['arm']==arm.name]
    removed=[r for r in sub if r['cap16_would_exclude_original_choice']]
    summaries[arm.name]=dict(decisions=len(sub),would_exclude_original_choice=len(removed),
        excluded_cohort_cache_counts=dict(collections.Counter(f"{r['cohort_offline_only']}/{r['cache_offline_only']}" for r in removed)),
        excluded_native_ttft_outcomes=stats([r['native_ttft_ms'] for r in removed]),
        remaining_eligible_counts=dict(collections.Counter(r['cap16_eligible_in_recorded_state'] for r in removed)),
        gateway_log_sha256=hashlib.sha256(log.read_bytes()).hexdigest())
with (out/'decisions.csv').open('w',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(all_rows[0]));w.writeheader();w.writerows(all_rows)
result=dict(status='OFFLINE_FILTER_SCREEN_ONLY',arms=summaries,
    limits=['Uses only recorded predecision candidate eligibility and effective inflight for filtering; cohort and outcome joined offline.',
        'Does not replay reservations, arrivals, remote canceled work, TTFT EWMA feedback or stochastic tie choices.',
        'Excluded-request TTFT is original observed outcome, never a prediction of the cap16 policy.',
        'A new route changes future state; these counts cannot prove P99, queue, throughput or forty-percent target gain.'])
(out/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({k:{q:v for q,v in s.items() if q not in ('excluded_native_ttft_outcomes','gateway_log_sha256')} for k,s in summaries.items()}))
