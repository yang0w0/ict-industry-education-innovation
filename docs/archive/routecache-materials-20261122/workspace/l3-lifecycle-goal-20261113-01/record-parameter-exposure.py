"""Freeze analytical exposure limits before new native parameter measurements."""
import json
import math
from pathlib import Path
import benchlib as b

out=b.ROOT/'parameter-study-v8'
out.mkdir(exist_ok=False)
profiles=b.a.read(b.ROOT/'control-profiles-v8/FROZEN.json')
rows=[]
for name,record in profiles['profiles'].items():
    config=b.a.read(b.ROOT/'control-profiles-v8'/record['path'])
    e=config['cache']['l3']['eviction']
    if not e['enabled']:continue
    rows.append(dict(name=name,capacity=e['capacity'],high_start=math.ceil(e['high_watermark']*e['capacity']),
        low_target=math.ceil(e['low_watermark']*e['capacity']),
        initial_eligible_quota_upper_bound=math.ceil(e['delete_ratio']*33000),
        note='Quota assumes all33000 eligible; actual protected/hit/expired set and work budget must be measured.'))
small=[]
for capacity in [12,64,256,35000]:
    small.append(dict(capacity=capacity,H=.8,H_integer=math.ceil(.8*capacity),
        L=.799,L_integer=math.ceil(.799*capacity),same_integer=math.ceil(.8*capacity)==math.ceil(.799*capacity)))
receipt=dict(status='ANALYTICAL_LIMITS_NOT_NATIVE_RESULTS',controls_manifest_sha256=b.a.sha(b.ROOT/'control-profiles-v8/FROZEN.json'),
    policy_source_sha256=b.a.read(b.ROOT/'qualified/v8-answer/QUALIFIED.json')['source_sha256']['internal/cache/semantic_eviction.go'],
    frozen_bank_receipt_sha256=b.a.sha(b.ROOT/'banks/tagged-template/TAG-RECEIPT.json'),
    controls=rows,integer_examples=small,
    limitations=[
        'Frozen bank receipt reports33000 single-point groups with zero heat history. Recovery grace is conservative. If recovery protection dominates all created dates, old never-hit cold groups share time/frequency/never components; weight changes cannot distinguish their ranking. Equality of those timestamps requires actual observation, not assumption.',
        'D is the ceil fraction of the frozen eligible set each maintenance cycle, limited by remaining distance to ceil(L*capacity). Batch/work/query budgets may stop a cycle before quota; a D comparison without quota exposure is inconclusive.',
        'H/L integer targets can alias at small capacity. Rebinding .799 unchanged to capacity12/64/256 would not reproduce the full35000-capacity mild deletion geometry.',
        'The original60second dispatch remains unchanged. If L is not reached, report right-censored cleanup and use a separately disclosed longer lifecycle experiment; do not infer an optimum from deleted totals.',
        'Weighted age is -expm1(-idle), not a hard-clipped age. Idle starts after max(new,hit,recovery protection). All scale/grace/half-life comparisons must preserve this definition.'
    ],
    native_next='First execute single-instance12-capacity H.8/L.5/D.3 correctness/fault fixture. Then actual Gref and three discriminant configs vs same-build G0/guard controls; inspect activation, eligible/quota/deletion timelines. Preserve full original pool and independent reset pairing. No adoption from analytical or model scores.',
    retained_obligations='Independent baseline variation, three direction candidates, cross-neighborhood refinement, relevant boundaries, two real plateau rounds, auxiliary scales/grace/decay, final3-5 paired batches and fresh unseen terminal data; dedicated memo/replicas/e2e/integration evidence must be reviewed.')
b.save(out/'EXPOSURE.json',receipt)
print('parameter exposure limits frozen; native NOT_RUN')
