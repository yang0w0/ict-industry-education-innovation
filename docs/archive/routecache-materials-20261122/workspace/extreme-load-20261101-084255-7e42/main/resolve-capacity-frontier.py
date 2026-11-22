"""Freeze observed capacity brackets, without reading performance improvements."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'ict-industry-education-innovation-develop/tests/l3-acceptance'))
import extreme_load as E
import argparse
from fractions import Fraction
parser=argparse.ArgumentParser()
parser.add_argument('--case-id',choices=['l1-cap-11','l1-cap-12'],default='l1-cap-11')
args=parser.parse_args()
root=Path(__file__).resolve().parents[1]
flat=E.read(root/'main/finite-execution-manifest.json')
records=[]
for row in flat['runs']:
    if not row['case_id'].startswith('l1-cap-'): continue
    name='b-'+row['arm'].lower()+'-12' if row['case_id']=='l1-cap-01' else 'f1-'+row['execution_id']
    directory=root/'batches'/name
    path=directory/'independent-review.json'
    if not path.exists(): continue
    audit=E.read(path)
    if not audit['experiment_valid']: continue
    records.append(dict(arm=row['arm'],run_id=name,rps=str(Fraction(str(audit['rps']))),
        capacity_pass=audit['capacity_pass'],audit_path=str(path),audit_sha256=E.sha(path),
        plan_sha256=E.sha(directory/'plan.json'),runtime_sha256=E.sha(directory/'run/runtime-receipt.json')))
intervals=[]
for arm in ('D','O'):
    observations=[r for r in records if r['arm']==arm]
    stable=max(Fraction(r['rps']) for r in observations if r['capacity_pass'])
    failures=[Fraction(r['rps']) for r in observations if not r['capacity_pass'] and Fraction(r['rps'])>stable]
    if failures: intervals.append(dict(arm=arm,low=str(stable),high=str(min(failures))))
chosen=min(intervals,key=lambda x:(Fraction(x['high'])-Fraction(x['low']),x['arm']))
case_id=args.case_id
case=next(c for c in flat['cases'] if c['case_id']==case_id)
E.save(root/'main'/('refinement-resolution-'+case_id+'.json'),dict(schema='shared_capacity_refinement_v1',
    frozen=True,case_id=case_id,candidate_id='candidate-1',
    protocol_sha256=E.sha(root/'protocol.json'),execution_manifest_sha256=E.sha(root/'main/finite-execution-manifest.json'),
    selection_rule=case['RPS_resolution_rule'],pending_intervals=intervals,selected_arm=chosen['arm'],
    exact_RPS=str(((Fraction(chosen['low'])+Fraction(chosen['high']))//4)*2),
    previously_tested_rates=sorted({r['rps'] for r in records},key=Fraction),
    previous_shared_refinement_closed=all(any(r['run_id']=='f1-l1-cap-11-r1-'+a.lower() for r in records) for a in ('D','O')),
    evidence=records,nonmonotonic_D_failure_retained='18 below highest stable48; not an upper bound',
    no_latency_benefit_selection=True,formal_capacity_confirmation=False))
Dfail=[r for r in records if r['arm']=='D' and r['rps'] in ('72','96')]
if not (root/'main/D-capacity-escalation-stop.json').exists(): E.save(root/'main/D-capacity-escalation-stop.json',dict(schema='finite_capacity_arm_stop_v1',
    candidate_id='candidate-1',arm='D',reason='two consecutive valid capacity failures at72/96RPS',
    last_valid_short_stable_RPS='48',failure_evidence=Dfail,
    unexecuted=[dict(execution_id=f'l1-cap-{index:02d}-r1-d',RPS=str(rate),seconds=60,
        planned_formal=rate*60,planned_setup=68,all_business=rate*60+68,actual_HTTP=0)
        for index,rate in ((8,144),(9,192),(10,256))],
    status='not_admitted_after_capacity_stop_unverified_not_passed',
    denominator_scope='frozen rate60s/source4/warm64 recipe; no higher trace materialized',
    no_true_capacity_maximum_claim=True))
print(dict(pending_intervals=intervals,selected_rate=str(((Fraction(chosen['low'])+Fraction(chosen['high']))//4)*2)))
