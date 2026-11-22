"""Bound a historical attribution claim; no simulated service or new workload."""
from pathlib import Path
import json,hashlib
from analyze_existing import q,read,save
ROOT=Path(__file__).resolve().parent

def main():
    evidence=ROOT/'evidence'
    refs=read(evidence/'INPUTS-SHA256.json')
    for ref in refs.values():
        assert hashlib.sha256(Path(ref['path']).read_bytes()).hexdigest()==ref['sha256']
    targets=[json.loads(x) for x in (evidence/'TARGET16.jsonl').read_text(encoding='utf-8-sig').splitlines()]
    ids={(x['arm'],x['gateway_request_id']) for x in targets}
    result=[]
    for arm in ('01-G-R0','04-G-R0','05-G-R0'):
        path=next(Path(x['path']) for x in refs.values() if x['path'].endswith(arm+'\\gateway\\requests-audited.json'))
        rows=read(path);success=[x for x in rows if x['success']]
        original=q([x['native_ttft_ms'] for x in success],.99)
        hypothetical=q([0 if (arm,x['gateway_request_id']) in ids else x['native_ttft_ms'] for x in success],.99)
        groups={}
        for row in rows:
            key=row['cohort']+'/'+('HIT' if row['cache_status'] in ('HIT','MERGED') else 'MISS')
            group=groups.setdefault(key,{'all':0,'L3_timing_present':0,'L3_gt400':0,'P99_tail_L3_gt400':0,'known_target_timeout':0})
            group['all']+=1
            if row.get('l3_ms') is not None:
                group['L3_timing_present']+=1
                if row['l3_ms']>400:
                    group['L3_gt400']+=1
                    group['P99_tail_L3_gt400']+=int(row['native_ttft_ms']>=original)
            group['known_target_timeout']+=int((arm,row['gateway_request_id']) in ids)
        result.append({'arm':arm,'requests_fixed':len(rows),'success_denominator_fixed':len(success),
            'target_count':sum((arm,x['gateway_request_id']) in ids for x in rows),
            'actual_TTFT_P99_ms':original,'hypothetical_target_TTFT_zero_P99_ms':hypothetical,
            'hypothetical_reduction_fraction':(original-hypothetical)/original,
            'cohorts':groups})
    out=evidence/'HISTORICAL-ATTRIBUTION-BOUNDARY.json'
    assert not out.exists(),'preserve previous analysis'
    save(out,{'state':'HISTORICAL_FIXED_DENOMINATOR_ATTRIBUTION_COUNTERFACTUAL_ONLY',
        'arms':result,'replacement':'Only the16 observed target client TTFT values set to0; all other TTFTs/denominators fixed.',
        'quantile':'Native per-request linear (n-1)*.99 interpolation, successful-request denominator.',
        'causal_limits':['Not a measured sync400 result or formal D/G upper bound.',
            'Does not model altered throughput, queueing, origin work, lost hits or indirect system effects.',
            'L3 timing>400 identifies observed exposure only, not causal client wait or guaranteed deadline preemption.',
            'L3<=400 does not prove no indirect change; broader indirect effects UNKNOWN.',
            'Single candidate400 retained; no second factor or parameter sweep.'],
        'native_runs':0})
    print(json.dumps({'arms':result,'native_runs':0}))

if __name__=='__main__':main()
