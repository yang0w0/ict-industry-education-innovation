"""Opaque trace-v2 artifact exporter; never connects to a gateway or reads private data."""
import argparse,hashlib,json
from collections import Counter,defaultdict
from pathlib import Path

SCOPES={'tenant_scope','model_scope','revision_scope','knowledge_scope','constraint_scope','extra_scope','prompt_scope'}
COMMON_STEPS=('entry','query_scopes','stage1_ids','stage1','lookup_branch')
BRANCH_STEPS={
    'normal':('normal_admission','embedding','qdrant','normal_hybrid_set','normal_shortlist',
              'candidate_validation','rerank','scoring'),
    'reuse_enforce':('reuse_gate','reuse_admission','reuse_embedding','reuse_search',
                     'reuse_local_eligible_set','reuse_candidate_validation','reuse_rerank',
                     'reuse_scoring','reuse_answer_guard','reuse_verifier','reuse_final_fence')}
OPTIONAL_STEPS=('store_candidates','reuse_candidate_filter','source_selected','profile_enqueue')
TERMINAL_STEPS=('final','lookup_return')
KNOWN_STEPS=COMMON_STEPS+sum(BRANCH_STEPS.values(),())+OPTIONAL_STEPS+TERMINAL_STEPS
EARLY_REUSE_GATES={'missing_reuse_or_question','known_closed_task','known_task_relation',
    'context_or_NoContext_proof','output_contract','reuse_begin_subgate_UNKNOWN'}
encode=lambda v:json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
digest=lambda v:hashlib.sha256(encode(v)).hexdigest()

def is_digest(value):
    if not isinstance(value,str) or len(value)!=64:return False
    try:int(value,16);return True
    except ValueError:return False


def opaque(value,key=''):
    if key in ('tenant','model','model_revision','knowledge_revision','question','answer','value','messages','session','evidence','slots','context','constraints'):
        return digest(value)
    if isinstance(value,dict):return {k:opaque(v,k) for k,v in value.items()}
    if isinstance(value,list):return [opaque(v,key) for v in value]
    if isinstance(value,str) and not is_digest(value):
        if key in ('stage','status','outcome','reason','site','subgate','path','kind','verdict','mode','raw_order_kind') and len(value)<=80 and all(c.isascii() and (c.isalnum() or c in '_-.') for c in value):return value
        return digest(value)
    return value


def summarize(rows):
    steps=sorted(set(KNOWN_STEPS)|{step for row in rows for step in row['steps']})
    counts={}
    for step in steps:
        values=[(r,r.get('step_coverage',{}).get(step,
            r['steps'].get(step,{'observed':False,'outcome':'UNKNOWN'}))) for r in rows]
        c=Counter(v['outcome'] for _,v in values)
        counts[step]={'requests':len(rows),'entered_observed':sum(v.get('entered_observed',v['observed']) for _,v in values),
            'observed':sum(v['observed'] for _,v in values),'pass':c['PASS'],'reject':c['REJECT'],'unknown':c['UNKNOWN'],
            'not_applicable':c['NOT_APPLICABLE'],
            'distinct_facts':len({r['fact_sha256'] for r in rows if r['fact_sha256']}),
            'facts_with_observation':len({r['fact_sha256'] for r,v in values if r['fact_sha256'] and v['observed']}),
            **{'facts_with_'+kind.lower():len({r['fact_sha256'] for r,v in values if r['fact_sha256'] and v['outcome']==kind})
               for kind in ('PASS','REJECT','UNKNOWN','NOT_APPLICABLE')},'fact_buckets_may_overlap':True}
    return counts


def coverage(stages,steps):
    """Source-bound control flow only; absence and coarse MISS never prove a gate."""
    paths={s.get('path') for s in stages if s['stage']=='lookup_branch'}
    branch=next(iter(paths)) if len(paths)==1 and paths.issubset(BRANCH_STEPS) else None
    issues=[]
    if paths and branch is None:issues.append('UNKNOWN_OR_CONFLICTING_BRANCH')
    if branch and any(k in steps for name,path in BRANCH_STEPS.items() if name!=branch for k in path):
        issues.append('OFF_BRANCH_EVENTS_PRESENT_MAIN_BRANCH_STILL_EXPLICIT')
    order=COMMON_STEPS+(BRANCH_STEPS[branch] if branch else ())
    index={name:i for i,name in enumerate(order)}
    stops=[]
    for s in stages:
        name=s['stage']
        if name not in index:continue
        if branch=='reuse_enforce' and name=='reuse_gate' and s.get('outcome')=='REJECT':
            subgate=s.get('subgate')
            cut='reuse_gate' if subgate in EARLY_REUSE_GATES else {
                'no_compatible_candidate':'reuse_candidate_validation',
                'verifier_reserve_subgate_UNKNOWN':'reuse_answer_guard'}.get(subgate)
            if cut and cut in steps:stops.append((index[cut],name,subgate))
        if name in ('normal_admission','reuse_admission') and s.get('accepted') is False:
            stops.append((index[name],name,'admission_rejected'))
        if name in ('embedding','qdrant','rerank','reuse_embedding','reuse_search','reuse_rerank') and (
                s.get('status')=='failed' or s.get('failed') is True or s.get('canceled') is True):
            stops.append((index[name],name,'dependency_failed_or_canceled'))
        if name=='qdrant' and s.get('returned_count')==0:
            stops.append((index[name],name,'empty_result'))
        if name=='normal_hybrid_set' and s.get('candidate_count')==0:
            stops.append((index[name],name,'empty_hybrid_set'))
        if name=='candidate_validation' and s.get('status')=='rejected':
            stops.append((index[name],name,'candidate_validation_rejected'))
        if name=='scoring' and s.get('accepted') is False:
            stops.append((index[name],name,'score_rejected'))
        if name=='reuse_answer_guard' and s.get('allowed') is False:
            stops.append((index[name],name,'answer_guard_rejected'))
    stop=min(stops,default=None)
    # An explicit not_executed event is observable, but does not contradict an early stop.
    reached=[index[k] for k,v in steps.items() if k in index and any(
        e.get('status') not in ('not_executed','skipped','disabled') for e in v['events'])]
    if stop and any(i>stop[0] for i in reached):
        issues.append('CONTRADICTORY_EARLY_STOP_EVENTS');stop=None
    furthest=max(reached,default=-1)
    result={}
    for name in KNOWN_STEPS:
        observed=name in steps
        state='OBSERVED' if observed else 'UNKNOWN_UNPROVEN_REACH'
        if observed and branch and any(name in path for b,path in BRANCH_STEPS.items() if b!=branch):
            state='OBSERVED_OUTSIDE_DECLARED_MAIN_BRANCH'
        if not observed:
            other=branch and any(name in path for b,path in BRANCH_STEPS.items() if b!=branch)
            if other:state='NOT_APPLICABLE_OTHER_BRANCH'
            elif name in OPTIONAL_STEPS:state='UNKNOWN_CONDITIONAL'
            elif name in index and stop and index[name]>stop[0]:state='NOT_APPLICABLE_EARLY_STOP'
            elif name in index and index[name]<=furthest:state='UNKNOWN_UNOBSERVED_REACHED_PREFIX'
            elif not branch and any(name in path for path in BRANCH_STEPS.values()):state='UNKNOWN_BRANCH'
        result[name]={'observed':observed,'entered_observed':observed and any(
            e.get('status') not in ('not_executed','skipped','disabled') for e in steps[name]['events']),
            'applicability':state,'outcome':steps[name]['outcome'] if observed else
                'NOT_APPLICABLE' if state.startswith('NOT_APPLICABLE') else 'UNKNOWN'}
    earliest=next((name for name in order if result[name]['outcome']=='UNKNOWN' and not result[name]['observed']),None)
    return {'actual_branch':branch or 'UNKNOWN','step_coverage':result,
        'earliest_unobserved_step_in_declared_order':earliest,
        'declared_order':list(order),'coverage_issues':issues,
        'legal_early_stop':{'stage':stop[1],'subgate':stop[2],'last_reachable_step':order[stop[0]]} if stop else None,
        'coverage_basis':'RECORDED_EVENTS_ONLY_SOURCE_BOUND_CONTROL_FLOW; not historical execution proof'}


def convert(request_id,fact_sha,stages):
    if not isinstance(stages,list) or not stages or not all(isinstance(s,dict)
            and type(s.get('diagnostic_version')) is int and s['diagnostic_version']==2
            and isinstance(s.get('stage'),str) and s['stage']
            and all(c.isascii() and (c.isalnum() or c=='_') for c in s['stage'])
            and all(k not in s or isinstance(s[k],str) for k in ('path','outcome','status','subgate'))
            and all(k not in s or type(s[k]) is bool for k in ('allowed','failed','canceled','hit','valid_at_check'))
            and all(k not in s or type(s[k]) is int and s[k]>=0 for k in ('returned_count','candidate_count'))
            and (s['stage'] not in ('normal_admission','reuse_admission','scoring') or
                 'accepted' not in s or type(s['accepted']) is bool) for s in stages):
        return {'request_sha256':digest(request_id),'fact_sha256':fact_sha,'steps':{},
                'trace_status':'UNKNOWN_MISSING_MALFORMED_OR_UNREVIEWED_VERSION',
                'actual_branch':'UNKNOWN','earliest_unobserved_step_in_declared_order':None,
                'request_lookup_outcome':'UNKNOWN',
                'step_coverage':{},'coverage_issues':['NO_VALIDATED_TRACE']}
    raw_queries=[s for s in stages if s.get('stage')=='query_scopes']
    raw_scopes=raw_queries[0].get('query_scope_values') if raw_queries else None
    scope_complete=isinstance(raw_scopes,dict) and set(raw_scopes)==SCOPES and all(is_digest(v) for v in raw_scopes.values())
    stages=opaque(stages)
    grouped=defaultdict(list)
    for stage in stages:grouped[stage['stage']].append(stage)
    steps={}
    for name,events in grouped.items():
        rejection=any(e.get('outcome') in ('REJECT','MISS','failure_open')
            or (name=='lookup_return' and e.get('hit') is False and bool(e.get('reason')))
            or e.get('accepted') is False or e.get('allowed') is False
            or e.get('valid_at_check') is False or e.get('failed') is True for e in events)
        passed=any(e.get('outcome')=='PASS' or e.get('accepted') is True or e.get('allowed') is True
            or e.get('valid_at_check') is True or e.get('hit') is True for e in events)
        steps[name]={'observed':True,'outcome':'REJECT' if rejection else 'PASS' if passed else 'UNKNOWN','events':events,
            'outcome_scope':'CANDIDATE_EVENTS_ONLY' if name=='reuse_candidate_filter' else 'STAGE_EVENTS_ONLY'}
    queries=[s for s in stages if s['stage']=='query_scopes']
    scopes=queries[0].get('query_scope_values') if queries else None
    terminals=[s for s in stages if s['stage'] in ('lookup_return','final')]
    first_reject=next((s['stage'] for s in stages if s.get('outcome')=='REJECT'
        or s.get('accepted') is False or s.get('allowed') is False or s.get('valid_at_check') is False),None)
    # Candidate rejects are evidence about that candidate, never the whole lookup.
    terminal_outcomes={('HIT' if s.get('hit') is True else 'MISS' if s.get('hit') is False else s.get('outcome'))
        for s in terminals} - {None}
    terminal_outcomes={'MISS' if x=='failure_open' else x for x in terminal_outcomes}
    request_outcome=next(iter(terminal_outcomes)) if len(terminal_outcomes)==1 and terminal_outcomes.issubset({'HIT','MISS'}) else 'UNKNOWN'
    return {'request_sha256':digest(request_id),'fact_sha256':fact_sha,'trace_status':'RECORDED_TRACE_V2',
        'actual_query_scopes_observed':scope_complete,'query_scope_values':scopes if scope_complete else None,
        'first_observed_reject':first_reject,'terminal_events':terminals,'steps':steps,
        'first_observed_reject_scope':'CANDIDATE' if first_reject=='reuse_candidate_filter' else
            'STAGE_EVENT_ONLY' if first_reject else None,
        'first_observed_reject_is_not_request_outcome':True,'request_lookup_outcome':request_outcome,
        'unfiltered_global_rank':'UNKNOWN','whole_live_scope_eligible_set':'UNKNOWN',
        'eligible_sets_are_only_captured_returned_or_local_candidates':True,**coverage(stages,steps)}


def main():
    p=argparse.ArgumentParser();p.add_argument('--arm',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--binding',type=Path,required=True);p.add_argument('--binding-sha256',required=True)
    p.add_argument('--fixture-only',action='store_true');args=p.parse_args()
    task=Path(__file__).resolve().parent.parent
    if not args.arm.resolve().is_relative_to(task.resolve()) or not args.out.resolve().is_relative_to(task.resolve()):
        raise ValueError('artifact paths must stay in this owned task')
    if hashlib.sha256(args.binding.read_bytes()).hexdigest()!=args.binding_sha256:raise ValueError('run binding drift')
    binding=json.loads(args.binding.read_text(encoding='utf-8-sig'))
    # A qualified source/binary binding must be supplied; version2 alone is not execution proof.
    if not args.fixture_only and (not binding.get('qualified_source_zip_sha256') or not binding.get('gateway_sha256')):
        raise ValueError('actual qualified source+gateway binding required; recipe JSON is not a runtime gate')
    sources={str(args.binding):args.binding_sha256}
    def read_json(path):
        sources[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
        return json.loads(path.read_text(encoding='utf-8-sig'))
    audited=read_json(args.arm/'gateway/requests-audited.json')
    labels_path=args.arm/'labels.jsonl';sources[str(labels_path)]=hashlib.sha256(labels_path.read_bytes()).hexdigest()
    labels={x['session_id']:x for x in (json.loads(l) for l in labels_path.read_text(encoding='utf-8-sig').splitlines())}
    public=task.parent/'l3-retrieval-opt-20261111-01/final-v7-positive-queries.jsonl'
    sources[str(public)]=hashlib.sha256(public.read_bytes()).hexdigest()
    positives={x['prompt_sha256']:digest(x['source_fact_intent_id']) for x in
        (json.loads(l) for l in public.read_text(encoding='utf-8-sig').splitlines())}
    log=args.arm/'gateway/instance/gateway.log';sources[str(log)]=hashlib.sha256(log.read_bytes()).hexdigest()
    events={};nonjson=0
    for line in log.read_text(encoding='utf-8-sig').splitlines():
        try:event=json.loads(line)
        except ValueError:nonjson+=1;continue
        if not isinstance(event,dict):nonjson+=1;continue
        if event.get('request_id'):
            if event['request_id'] in events:raise ValueError('ambiguous request terminal logs')
            events[event['request_id']]=event
    exported=[]
    for row in audited:
        label=labels.get(row['session_id'],{});event=events.get(row['gateway_request_id'],{})
        diagnostic=event.get('l3_diagnostic')
        result=convert(row['gateway_request_id'],positives.get(label.get('prompt_sha256')),
                       diagnostic.get('stages') if isinstance(diagnostic,dict) else None)
        result['historical_or_fixture']=args.fixture_only
        result['business_outcome']={k:row.get(k) for k in ('cohort','success','cancelled','cache_status','cache_layer','correct_reuse','wrong_reuse')}
        exported.append(result)
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/'REQUESTS.jsonl').write_text(''.join(encode(x).decode()+'\n' for x in exported),encoding='utf-8')
    summary={'records':len(exported),'steps':summarize(exported),
        'request_lookup_outcomes':dict(Counter(r['request_lookup_outcome'] for r in exported)),
        'step_reject_counts_are_not_request_failure_counts':True,'input_hashes':sources,'non_json_log_lines':nonjson,
        'mode':'FIXTURE_INPUT_ONLY_NO_PRODUCT_ORACLE' if args.fixture_only else 'RECORDED_ARTIFACTS_REQUIRE_SIGNED_RUN_REVIEW',
        'binding_ref':{'path':str(args.binding),'sha256':args.binding_sha256,
            'source_zip_sha256':binding.get('qualified_source_zip_sha256'),'gateway_sha256':binding.get('gateway_sha256')},
        'full_scope_universe':'UNKNOWN','fact_ids_not_independent_requests':True}
    (args.out/'SUMMARY.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'records':len(exported),'mode':summary['mode']}))


if __name__=='__main__':main()
