"""Mutable small progress index; immutable plans/audits remain authoritative."""
import json
from fractions import Fraction
from pathlib import Path
import time
import hashlib
root=Path(__file__).resolve().parents[1]
def read(path): return json.loads(path.read_bytes())
flat=read(root/'main/finite-execution-manifest.json')
active=set()
for line in (root/'main/execution-ledger.jsonl').read_bytes().splitlines():
    event=json.loads(line)
    if event.get('event')=='CELL_ACTIVATED': active.add(event['name'])
    elif event.get('event')=='CELL_CLOSED': active.discard(event['name'])
conditions={c['case_id']:c for c in flat['cases']}
stops={}
for decision in (root/'main').glob('*capacity-escalation-stop.json'):
    for item in read(decision)['unexecuted']:
        stops[item['execution_id']]=dict(item,decision=str(decision))
cancelled={}
for decision in (root/'main').glob('l3-*-round-stop.json'):
    for item in read(decision)['unexecuted']:
        cancelled[item['execution_id']]=dict(item,decision=str(decision))
runs=[]
for row in flat['runs']:
    item=dict(row)
    item['condition']=conditions[row['case_id']]
    name=('b-'+row['arm'].lower()+'-12') if row['case_id']=='l1-cap-01' else 'f1-'+row['execution_id']
    directory=root/'batches'/name
    audit=directory/'independent-review.json'
    denied=directory/'not-activated-resource-receipt.json'
    item['run_id']=name
    if audit.exists():
        data=read(audit)
        item.update(status='reused_closed' if row['case_id']=='l1-cap-01' else 'closed',
            audit=str(audit),experiment_valid=data['experiment_valid'],capacity_pass=data['capacity_pass'],
            planned_business=data['planned'],complete_success=data['complete_success'],
            failures_or_undispatched=data['all_planned_failure_or_undispatched'],
            formal=data['phases']['formal'])
    elif denied.exists():
        data=read(denied)
        item.update(status='not_activated_resource_limited',planned_business=data['planned'],
            complete_success=0,failures_or_undispatched=data['planned'],reason=data['reason'])
    elif name in active:
        plan=read(directory/'plan.json')
        item.update(status='running_or_finalizing',passed=False,
            planned_business=plan['business_chat_cap'],complete_success=None,
            reason='exclusive owned window in progress; no verdict before immutable closure')
    elif row['execution_id'] in cancelled:
        stop=cancelled[row['execution_id']]
        item.update(status='not_dispatched_after_valid_formal_failure',passed=False,
            planned_business=stop['all_business'],actual_HTTP=0,undispatched=stop['all_business'],
            reason='remaining formal rounds cancelled; failed round retained',decision=stop['decision'])
    elif row['execution_id'] in stops:
        stop=stops[row['execution_id']]
        item.update(status='not_admitted_after_capacity_stop',passed=False,
            planned_business=stop['all_business'],actual_HTTP=0,undispatched=stop['all_business'],
            reason='two consecutive capacity failures; unverified, not passed',decision=stop['decision'])
    else:
        item.update(status='unexecuted',passed=False,planned_business=None,
            reason='exact case/input/source/resource/C admission pending; not implied pass')
    runs.append(item)
pairs=[read(p) for p in sorted((root/'main').glob('verdict-l*-*.json'))
       if not p.name.endswith('incomplete.json')]
observed={}
for metric in ('TTFT_improvement','NEW_improvement'):
    values=[p for p in pairs if p.get(metric) is not None and Fraction(p['rps'])>=Fraction(8,5)]
    observed[metric]=min(values,key=lambda p:Fraction(p[metric])) if values else None
budget=read(root/'main/finite-policy.json')['prior_reserved_load_seconds']
ledger=root/'main/load-time-ledger.jsonl'
if ledger.exists(): budget+=sum(json.loads(line)['reserved_seconds'] for line in ledger.read_bytes().splitlines())
result=dict(schema='finite_live_progress_index_v1',updated_unix_ns=time.time_ns(),
    current_protocol_sha256=hashlib.sha256((root/'protocol.json').read_bytes()).hexdigest(),
    current_C_protocol_sha256=read(root/'c/protocol-review.json').get('protocol_sha256'),
    primary_comparison='D/O',candidate_id=flat['candidate_id'],runs=runs,pairs=pairs,
    closed_or_reused_arms=sum(r['status'] in ('closed','reused_closed') for r in runs),
    active_arms=sum(r['status']=='running_or_finalizing' for r in runs),
    unexecuted_arms=sum(r['status'] not in ('closed','reused_closed','running_or_finalizing') for r in runs),
    pure_load_conservative_charged_seconds=budget,pure_load_cap_seconds=86400,
    observed_subset_worst=observed,global_worst=None,
    all_scope_target_complete=False,formal_three_round_pass=False,
    warning='finite incomplete coverage;60s/180s never600s formal; unexecuted/N/A/insufficient/failure never pass')
result['current_protocol_C_bound']=result['current_protocol_sha256']==result['current_C_protocol_sha256']
temporary=root/'main/finite-status.tmp.json'
temporary.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
temporary.replace(root/'main/finite-status.json')
print(json.dumps({k:result[k] for k in ('closed_or_reused_arms','active_arms','unexecuted_arms','pure_load_conservative_charged_seconds','all_scope_target_complete')}))
