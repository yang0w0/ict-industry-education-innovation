"""Independent read-only score, reference, clock and closure checks."""
import csv
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parent.parent
REPORT=ROOT/'scheduler-c64-20261105-infra2'
checks=0;issues=[];inputs={}

def read(path):
    return json.loads(Path(path).read_text('utf-8'))
def check(ok,label):
    global checks
    checks+=1
    if not ok:issues.append(label)
def close(a,b,label):check(math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10),label)
def rows(path):
    with gzip.open(path,'rt',encoding='utf-8') as f:return [json.loads(line) for line in f]
def digest(path):
    inputs[str(path)]=hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    check(read(ROOT/'dispatch-owner.json')['state']=='closed','owner closed')
    for arm in range(1,5):
        out=REPORT/f'arm-{arm:02d}';records=rows(out/'switch-decisions.jsonl.gz')
        by_id={r['request_id']:r for r in records};boundaries=rows(out/'switch-boundaries.jsonl.gz');summary=read(out/'switch-summary.json')
        check(len(by_id)==len(records)==summary['requests'],f'arm{arm}: unique complete decisions')
        for r in records:
            cs=r['candidates'];minimum=min(c['cost'] for c in cs.values())
            weights={n:.02-(c['cost']-minimum)+1e-9 for n,c in cs.items() if c['cost']-minimum<=.02}
            check(sorted(weights)==r['tie_eligible_nodes'],f'arm{arm}: absolute epsilon eligible')
            check(r['selected_backend'] in weights,f'arm{arm}: actual chosen eligible')
            check([n for n,c in cs.items() if abs(c['cost']-minimum)<1e-12]==r['score_minimum_nodes'],f'arm{arm}: minimum score identity')
            for n,c in cs.items():
                parts=c['raw_contributions'];normalized={k:(v if k=='error_penalty' else v/1.3) for k,v in parts.items()}
                close(sum(normalized.values())+c['post_normalization_adjustment_residual'],c['cost'],f'arm{arm}: normalized cost')
                check(-.02-1e-10<=c['post_normalization_adjustment_residual']<=1e-10,f'arm{arm}: exploration residual range')
                close(c['tie_weight_probability_if_random_rule_applies'],weights.get(n,0)/sum(weights.values()),f'arm{arm}: exact conditional random probability')
        check(sum(a['selected_backend']!=b['selected_backend'] for a,b in zip(records,records[1:]))==summary['selected_switches'],f'arm{arm}: actual node switches')
        check(sum(a['score_minimum_nodes']!=b['score_minimum_nodes'] for a,b in zip(records,records[1:]))==summary['minimum_score_switches'],f'arm{arm}: minimum-score flips')
        for b in boundaries:
            check(b['before_request_id'] in by_id and b['after_request_id'] in by_id,f'arm{arm}: complete boundary references')
            old,new=by_id[b['before_request_id']],by_id[b['after_request_id']]
            check(b['selected_node_changed']==(old['selected_backend']!=new['selected_backend']),f'arm{arm}: boundary selection change')
            check(b['score_minimum_changed']==(old['score_minimum_nodes']!=new['score_minimum_nodes']),f'arm{arm}: boundary minimum change')
            oldgap=old['candidates']['mock-b']['cost']-old['candidates']['mock-a']['cost'];newgap=new['candidates']['mock-b']['cost']-new['candidates']['mock-a']['cost']
            close(sum(v['change'] for v in b['cost_gap_changes'].values()),newgap-oldgap,f'arm{arm}: source term decomposition')
            close(b['before_cost_gap_b_minus_a'],oldgap,f'arm{arm}: original before cost gap')
            close(b['after_cost_gap_b_minus_a'],newgap,f'arm{arm}: original after cost gap')
        for name in ('switch-bins-100ms.csv.gz','switch-bins-1s.csv.gz','dispatch-bins-100ms.csv.gz','dispatch-bins-1s.csv.gz'):
            with gzip.open(out/name,'rt',encoding='utf-8-sig',newline='') as f:
                bins=list(csv.DictReader(f))
            for b in bins:check((b['low_sample']=='True')==(int(b['total_requests'])<100),f'arm{arm}: explicit low sample flag')
            digest(out/name)
        for name in ('switch-decisions.jsonl.gz','switch-boundaries.jsonl.gz','switch-summary.json'):digest(out/name)
    env=read(REPORT/'clock-environment-v3.json')
    for name in ('monotonic','time','perf_counter'):
        check(vars(time.get_clock_info(name))==env['clock_info'][name],'independent same-runtime clock '+name)
    check(hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()==env['executable_sha256'],'clock executable identity')
    spec=importlib.util.spec_from_file_location('independent_clock_v3',REPORT/'quiescence-validator-v3.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    result=module.validate_evidence(ROOT/'sc64i2/a04/batches/c064-gateway',lambda p:p)
    check(result['passed'] is True,'a04 actual dual pre-stop validation plus exact producer closed')
    timing=result['time_crosscheck']
    check(timing['precise_quiescence_unix_ns'] is None,'exact drain timestamp remains unknown')
    check(timing['clock_uncertainty_ns_each_side']==46876002,'resolution-derived uncertainty')
    fixture=read(REPORT/'quiescence-clock-fixtures-v3.json')
    check(fixture['passed'] is True and all(c['accepted']==(c['case']=='within-derived-bound') for c in fixture['cases']),'clock and node negative fixtures')
    for name in ('clock-environment-v3.json','quiescence-validator-v2.py','quiescence-validator-v3.py','quiescence-clock-fixtures-v3.json','SWITCHING.md','SWITCHING-DETAILS.md','supplementary-numeric-check.json','switch-summary.json'):digest(REPORT/name)
    receipt={'passed':not issues,'checks':checks,'issues':issues,'source_sha256':inputs,'no_load_started':True,'no_sources_changed':True,
        'scope':'All decisions exact cost normalization, epsilon/probabilities, min-score flips, compressed boundary reference/decomposition integrity, low-sample flag, v3 clock evidence and actual PID-epoch closure. Probability conditional, not proof of RNG draw; temporal ordering remains quantized/concurrent. Clock bound assumes no wall-clock discontinuity and preserves unknown exact drain timestamp.'}
    (REPORT/'independent-switch-review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'passed':not issues,'checks':checks,'issues':issues[:20]}))
    if issues:sys.exit(1)

if __name__=='__main__':main()
