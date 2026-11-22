"""Audit the existing candidate-score evidence from finalized P_M7 business requests."""
import collections,csv,json,time
from prepare import R,save,sha
from analyze import stats

def main():
    start=time.perf_counter();root=R/'runs/P_M7'
    receipt=json.loads((root/'receipt.json').read_text('utf-8'));assert receipt['state']=='complete'
    requests=json.loads((root/'requests-audited.json').read_text('utf-8'))
    expected={x['request_id']:x for x in requests}
    epsilon=json.loads((R/'configs/P_M7.json').read_text('utf-8'))['routing']['tie_epsilon']
    rows=[];candidate_values=collections.defaultdict(lambda:collections.defaultdict(list));strategies=collections.Counter()
    for line in (root/'gateway.log').read_text('utf-8').splitlines():
        if not line.startswith('{'):continue
        logged=json.loads(line);rid=logged.get('request_id')
        if logged.get('msg')!='request' or rid not in expected:continue
        evidence=logged.get('route_decision_evidence');assert isinstance(evidence,list) and len(evidence)==1
        decision=evidence[0];scores=decision['candidate_scores'];assert len(scores)==4
        selected=decision['selected_backend'];assert selected==expected[rid]['backend']
        chosen=next(x for x in scores if x['backend_id']==selected)
        best=min(x['cost'] for x in scores)
        fast=min(x['cost'] for x in scores if x['backend_id'] in ['mock-1','mock-2'])
        slow=min(x['cost'] for x in scores if x['backend_id'] in ['mock-3','mock-4'])
        strategy=logged.get('route_strategy',chosen.get('selection_strategy'))
        strategies[strategy]+=1
        rows.append(dict(request_id=rid,cohort=expected[rid]['cohort'],selected=selected,strategy=strategy,
            best_cost=best,selected_cost=chosen['cost'],selected_minus_best=chosen['cost']-best,
            fast_best_cost=fast,slow_best_cost=slow,slow_minus_fast=slow-fast,tie_epsilon=epsilon,
            slower_node_selected_inside_epsilon=selected in ['mock-3','mock-4'] and 0<slow-fast<=epsilon and strategy=='tie_break_weighted_random'))
        for candidate in scores:
            for key,value in candidate['contributions'].items():candidate_values[candidate['backend_id']][key].append(value)
    assert len(rows)==len(expected) and len({x['request_id'] for x in rows})==len(expected)
    slow_selected=sum(x['selected'] in ['mock-3','mock-4'] for x in rows)
    favored_fast=sum(x['slower_node_selected_inside_epsilon'] for x in rows)
    out=dict(scope='Routing decision diagnostic only; excluded from primary improvement metrics.',n=len(rows),
        strategies=dict(strategies),tie_epsilon=epsilon,slow_selected=slow_selected,
        slow_selected_when_fast_had_lower_cost_inside_epsilon=favored_fast,
        selected_minus_best=stats(x['selected_minus_best'] for x in rows),
        slow_minus_fast=stats(x['slow_minus_fast'] for x in rows),
        candidate_contributions={backend:{k:stats(v) for k,v in values.items()} for backend,values in candidate_values.items()},
        gateway_log_sha256=sha(root/'gateway.log'),analysis_seconds=time.perf_counter()-start)
    save('routing-decision-audit.json',out)
    with (R/'routing-decisions.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,list(rows[0]));writer.writeheader();writer.writerows(rows)
    print('ROUTING_AUDIT',json.dumps({k:v for k,v in out.items() if k in ['n','strategies','slow_selected','slow_selected_when_fast_had_lower_cost_inside_epsilon']}),flush=True)

if __name__=='__main__':main()
