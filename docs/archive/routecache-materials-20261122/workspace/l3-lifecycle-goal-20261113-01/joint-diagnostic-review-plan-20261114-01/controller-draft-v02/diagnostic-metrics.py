"""Bounded raw trace shape, associations and outcomes have separate denominators."""
from collections import Counter,defaultdict
from pathlib import Path
import math
from export_trace import convert,summarize,is_digest

CODES={'stage','status','outcome','reason','site','subgate','path','kind','verdict','mode','raw_order_kind'}
PRIVATE={'tenant','model','model_revision','knowledge_revision','collection','embedding_model','slots','question','answer','evidence','session','context','constraints'}

def raw_opaque_shape(value,key=''):
    if key in PRIVATE and value is not None:return is_digest(value)
    if key in ('id','actual_point_id','stage1_has_id') and value is not None:return False
    if isinstance(value,dict):return all(raw_opaque_shape(v,k) for k,v in value.items())
    if isinstance(value,list):return all(raw_opaque_shape(v,key) for v in value)
    if isinstance(value,str):
        return not value or is_digest(value) or key in CODES and len(value)<=80 and all(c.isascii() and (c.isalnum() or c in '_-.') for c in value)
    return value is None or type(value) in (bool,int) or isinstance(value,float) and math.isfinite(value)

def diagnostic_summary(rows,logs,mode,log_path):
    groups=defaultdict(list);traces=defaultdict(list)
    for event in logs:
        request_id=event.get('request_id')
        if request_id:groups[request_id].append(event)
        if request_id and 'l3_diagnostic' in event:traces[request_id].append(event['l3_diagnostic'])
    counts=Counter();stage_events=Counter();stage_requests=Counter();details=[];captured=[]
    all_private_records=sum(len(values) for values in traces.values())
    all_private_shape_violations=sum(not isinstance(x,dict) or not raw_opaque_shape(x.get('stages'))
        for values in traces.values() for x in values)
    candidate_rows=eligible_rows=reported_omissions=0;reported_counts=[];omission_fields=0
    ids=[r.get('gateway_request_id') for r in rows];business_ids={x for x in ids if x}
    for row in rows:
        request_id=row.get('gateway_request_id');found=traces.get(request_id,[])
        cache_header_l3=row.get('cache_status') in ('HIT','MERGED') and row.get('cache_layer')=='L3'
        final_l3=cache_header_l3 and row.get('success') is True
        counts['cached_header_incomplete_delivery']+=cache_header_l3 and row.get('success') is not True
        counts['successful_business']+=row.get('success') is True
        counts['final_adopted_l3']+=final_l3
        counts['ordinary_associated']+=bool(groups.get(request_id))
        counts['private_trace_associated']+=bool(found)
        if len(found)>1:counts['diagnostic_ambiguous']+=1;continue
        if not found:continue
        stages=found[0].get('stages') if isinstance(found[0],dict) else None
        trace=convert(request_id,None,stages)
        if trace['trace_status']!='RECORDED_TRACE_V2':counts['diagnostic_invalid']+=1;continue
        if any(s['stage']=='query_scopes' for s in stages) and not trace['actual_query_scopes_observed']:
            counts['observed_query_scope_malformed']+=1
        if not raw_opaque_shape(stages):counts['raw_opaque_shape_violations']+=1
        captured.append(trace);counts['diagnostic_v2_requests']+=1
        stage_events.update(s['stage'] for s in stages);stage_requests.update({s['stage'] for s in stages})
        for s in stages:
            if s['stage']!='store_candidates':continue
            arr=s.get('candidates',[])
            if isinstance(arr,dict):arr=arr.get('items',[])
            if isinstance(arr,list):
                candidate_rows+=len(arr);eligible_rows+=sum(isinstance(x,dict) and x.get('eligible') is True for x in arr)
            if type(s.get('raw_returned_count')) is int:reported_counts.append(s['raw_returned_count'])
            if type(s.get('raw_returned_count')) is int and type(s.get('captured_count')) is int:
                reported_omissions+=max(0,s['raw_returned_count']-s['captured_count']);omission_fields+=1
        lookup=[s for s in stages if s.get('stage')=='lookup_return' and type(s.get('hit')) is bool]
        hit=lookup[0]['hit'] if len(lookup)==1 else None
        if hit is None:counts['lookup_outcome_unknown']+=1
        else:
            counts['lookup_hit_observed']+=hit;counts['lookup_miss_observed']+=not hit
            counts['lookup_hit_not_final_l3_adoption']+=hit and not final_l3
        counts['truncated_trace_requests']+=any(s.get('truncated') is True for s in stages)
        details.append({'request_sha256':trace['request_sha256'],'actual_branch':trace['actual_branch'],
            'lookup_hit':hit,'final_adopted_l3':final_l3,'request_lookup_outcome':trace['request_lookup_outcome'],
            'candidate_rejection_does_not_determine_request_outcome':True,
            'earliest_unobserved_step_in_declared_order':trace['earliest_unobserved_step_in_declared_order']})
    total=len(rows);log_bytes=Path(log_path).stat().st_size
    okay=(counts['diagnostic_v2_requests']>0 and not all_private_shape_violations and not any(counts[k] for k in
          ('diagnostic_invalid','diagnostic_ambiguous','raw_opaque_shape_violations','observed_query_scope_malformed'))) if mode=='on' else not traces
    return {'mode':mode,'business_requests_started':total,'business_requests_successful':counts['successful_business'],
        'checks_pass':bool(okay),'counts':dict(counts),
        'all_gateway_private_trace_records':all_private_records,
        'all_gateway_raw_opaque_shape_violations':all_private_shape_violations,
        'ordinary_request_association':{'expected':total,'actually_linked':counts['ordinary_associated'],
            'missing':total-counts['ordinary_associated'],'duplicate_business_request_IDs':sum(n-1 for n in Counter(x for x in ids if x).values()),
            'meaning':'One or more gateway records with exact business request ID; multiple log stages do not create extra business requests.'},
        'private_trace_request_denominator':{'expected':0 if mode=='off' else None,
            'expected_scope':'NOT_APPLICABLE_OFF' if mode=='off' else 'UNKNOWN_EXACT_ELIGIBLE_HANDLER_REQUEST_COUNT',
            'actually_linked':counts['private_trace_associated'],'valid_v2':counts['diagnostic_v2_requests'],
            'missing_expected':0 if mode=='off' else None,
            'business_without_trace_observed':total-counts['private_trace_associated'],
            'unexpected_OFF':counts['private_trace_associated'] if mode=='off' else None,
            'unexpected_OFF_all_gateway_records':all_private_records if mode=='off' else None,
            'producer_dropped_requests':None,'logger_dropped_records':None},
        'stages':{'events_observed':dict(stage_events),'requests_observed':dict(stage_requests),
            'captured_request_coverage':summarize(captured),'expected_over_all_business':None,
            'producer_dropped_events':None,'fact_denominators':None,
            'scope':'Only captured requests and declared applicable paths; no absent eligibility/fact/producer count is inferred.'},
        'candidates':{'rows_observed':candidate_rows,'eligible_rows_captured':eligible_rows,
            'reported_returned_rows_in_observed_store_events':sum(reported_counts) if reported_counts else None,
            'reported_capture_omissions':reported_omissions if omission_fields else None,
            'expected_over_all_business':None,'producer_dropped_candidates':None,
            'whole_live_scope_universe':None,'scope':'Only captured returned/local candidates satisfying stated checks; not all live eligible points or unfiltered global rank.'},
        'setup_and_probes':{'complete_probe_count':None,'sampler_probe_subset':'SAMPLER-PROBES.json when produced',
            'log_records_not_linked_to_business':sum(not x.get('request_id') or x['request_id'] not in business_ids for x in logs),
            'unlinked_logs_are_not_assumed_to_be_probes':True,'excluded_from_business_success_denominator':True},
        'gateway_log_bytes':log_bytes,'log_bytes_per_started_business_request':log_bytes/total if total else None,
        'overhead_scope':'Gateway log bytes include setup/drain and other lines, not trace-only bytes. Service CPU includes logging and constant probe observer cost; mock/client/controller and remote/missing lanes reported separately or UNKNOWN.',
        'raw_opaque_scope':'Recursive wire shape/code/digest checks only. Source-bound Go controls prove ID hashing examples; a64hex preimage cannot be recognized from wire alone, so no all-input privacy/producer-coverage claim.',
        'missing_OFF_lookup':'UNKNOWN; final adoption never substituted for raw lookup result',
        'dropped_counts':'UNKNOWN where no producer interface; explicit truncation/omissions retained, never synthesized zero',
        'requests':details}
