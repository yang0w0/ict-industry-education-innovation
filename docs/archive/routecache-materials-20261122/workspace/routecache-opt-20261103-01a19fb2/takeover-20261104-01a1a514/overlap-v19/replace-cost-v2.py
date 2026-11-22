from pathlib import Path

path=Path(__file__).resolve().parent/'overlap_cost_gate_v2.py'
source=path.read_text('utf-8')
begin=source.index('def analyze(')
end=source.index('\n\ndef verify(',begin)
new='''def analyze(access,stages,units,prime_ids,role,quiescent,prime_access=None):
    """All real rows, including primes, determine actual calls and delivery."""
    if role not in ('control','treatment'):raise ValueError('Only frozen O/O roles')
    issues=[];per=[];statuses=Counter();by_delivery=Counter();rows=dict(access)
    prime_set=set(prime_ids);provided_prime=dict(prime_access or {})
    if set(provided_prime)-prime_set:issues.append('unexpected_prime_access_IDs')
    for rid,row in provided_prime.items():
        if rid in rows and rows[rid]!=row:issues.append('conflicting_prime_access_row:'+rid)
        rows[rid]=row
    known=set(access)|prime_set
    unexpected=sorted(set(stages)-known)
    duplicate=sorted(rid for rid,records in stages.items() if len(records)>1)
    valid={};known_partial=0;raw_reported=0;invalid_records=[]
    for rid,records in stages.items():
        valid[rid]=[]
        for index,record in enumerate(records):
            state=record.get('status');statuses[state]+=1;work=record.get('output_work_units')
            if integer(work):raw_reported+=work
            okay=(record.get('request_id')==rid and record.get('backend_id')=='mock-a'
                  and record.get('output_unit')=='mock_output_work_unit' and integer(work) and state in STATUSES)
            valid[rid].append(okay)
            if okay:
                known_partial+=work
                if rid not in known:by_delivery['UNEXPECTED']+=work
            else:
                invalid_records.append({'request_id':rid,'record_index':index,'raw_stage':record})
                issues.append('invalid_Mock_identity_unit_status_or_counter:'+str(rid))
            if state in FAULTS:issues.append('actual_Mock_failure:'+str(rid))
    calls_total=0;calls_known=True;unknown=[]
    for rid in sorted(known):
        row=rows.get(rid);records=stages.get(rid,[]);prime=rid in prime_set
        delivery=row.get('cache_status') if isinstance(row,dict) else None
        if delivery not in ('HIT','MISS'):issues.append('actual_delivery_or_access_missing:'+rid)
        group=('PRIME_' if prime else '')+str(delivery or 'UNKNOWN')
        calls=None
        if not isinstance(row,dict):
            issues.append('actual_Gateway_row_missing:'+rid)
        else:
            observation=row.get('gateway_observation') or {};attempts=observation.get('attempts') or []
            if not isinstance(attempts,list):issues.append('actual_attempt_list_invalid:'+rid);attempts=[]
            enabled=row.get('semantic_overlap_enabled') is True
            if role=='treatment':
                if not enabled:issues.append('treatment_overlap_not_active:'+rid)
                calls=row.get('semantic_overlap_do_calls')
                if not integer(calls):issues.append('Do_count_missing:'+rid);calls=None
                if calls is not None and len(attempts)!=calls:issues.append('Do_scalar_attempt_count_mismatch:'+rid)
            else:
                if enabled:issues.append('control_overlap_enabled:'+rid)
                calls=len(attempts)
            if integer(calls) and calls>1:issues.append('duplicate_business_backend_attempt:'+rid)
            if row.get('semantic_overlap_upstream_failed_before_cache_selection') is True:
                issues.append('actual_upstream_failure_hidden_by_cache_delivery:'+rid)
            if delivery=='HIT' and role=='control' and (records or calls):issues.append('control_HIT_has_backend_work:'+rid)
            if role=='treatment':
                begin=row.get('semantic_overlap_lookup_start_elapsed_ns');done=row.get('semantic_overlap_lookup_done_elapsed_ns')
                if not integer(begin) or not integer(done) or done<begin:issues.append('overlap_lookup_event_invalid:'+rid)
                if calls:
                    start=row.get('semantic_overlap_do_start_elapsed_ns');returned=row.get('semantic_overlap_do_return_elapsed_ns')
                    if not integer(start) or not integer(returned) or returned<start:issues.append('Do_interval_invalid:'+rid)
                elif calls==0 and any(row.get(k) is not None for k in ('semantic_overlap_do_start_elapsed_ns','semantic_overlap_do_return_elapsed_ns','semantic_overlap_response_close_elapsed_ns','semantic_overlap_returned_status')):
                    issues.append('zero_Do_has_returned_response_or_Do_events:'+rid)
                if delivery=='HIT':
                    cancel=row.get('semantic_overlap_cancel_requested_elapsed_ns')
                    if not integer(cancel) or not integer(done) or cancel<done:issues.append('cache_winner_cancel_witness_missing:'+rid)
                    released=row.get('semantic_overlap_work_released_elapsed_ns');closed=row.get('semantic_overlap_response_close_elapsed_ns');returned=row.get('semantic_overlap_do_return_elapsed_ns')
                    if calls and (not integer(released) or not integer(returned) or released<returned):issues.append('work_released_before_Do_return:'+rid)
                    if closed is not None and (not integer(closed) or not integer(released) or released<closed):issues.append('work_released_before_response_close:'+rid)
                    if row.get('semantic_overlap_returned_status') is not None and calls and closed is None:issues.append('returned_response_missing_Close_witness:'+rid)
        if integer(calls):calls_total+=calls
        else:calls_known=False
        population_complete=integer(calls) and len(records)==calls
        records_valid=all(valid.get(rid,[]))
        if not population_complete or not records_valid:
            unknown.append(rid)
            issues.append('Do_stage_or_valid_unit_population_incomplete:'+rid)
        if delivery=='MISS':
            if len(records)!=1 or records[0].get('status')!='completed':issues.append('selected_generation_not_complete:'+rid)
            delivered=units.get(rid)
            if not integer(delivered):issues.append('independent_delivered_units_missing:'+rid)
            elif len(records)==1 and records[0].get('output_work_units')!=delivered:issues.append('MISS_work_units_not_delivered_units:'+rid)
        elif delivery=='HIT' and len(records)==1 and records[0].get('status') not in ('completed','cancelled_or_incomplete'):
            issues.append('unused_generation_not_legal_terminal:'+rid)
        if prime and not integer(units.get(rid)):issues.append('prime_original_SSE_usage_missing:'+rid)
        partial=sum(r['output_work_units'] for r,okay in zip(records,valid.get(rid,[])) if okay)
        by_delivery[group]+=partial
        complete=population_complete and records_valid
        per.append({'request_id':rid,'is_prime':prime,'actual_delivery_path':delivery,
            'Do_calls':calls,'observed_Mock_records':len(records),'executed_Mock_units':partial if complete else None,
            'known_valid_Mock_units_partial':partial,'work_units_complete':complete,
            'independent_delivered_units':units.get(rid),'statuses':[r.get('status') for r in records],
            'raw_stage_records':records,'observed_stage_costs':[stage_values(r) for r in records],
            'precise_remote_lifetime_ms':None})
    if unexpected:issues.append('unexpected_backend_request_IDs')
    if duplicate:issues.append('repeated_backend_stage_IDs')
    no_overflow=calls_known and calls_total<CHANNEL_CAPACITY and not unknown and not unexpected and not duplicate
    if not no_overflow:issues.append('conditional_stage_channel_no_overflow_not_established')
    if not quiescent:issues.append('real_Mock_quiescence_missing_before_stop')
    count_complete=(calls_known and not unknown and not unexpected and not duplicate and not invalid_records
                    and no_overflow and quiescent and all(r['work_units_complete'] for r in per))
    if sum(by_delivery.values())!=known_partial:raise ValueError('Partial valid unit partition is inconsistent')
    return {'schema':'overlap_complete_Mock_cost_v2','passed':not issues,'issues':issues,'role':role,
        'count_complete':count_complete,'precise_remote_lifetime_complete':False,
        'all_observed_Mock_records':sum(len(r) for r in stages.values()),
        'known_valid_Mock_work_units_partial':known_partial,'raw_reported_Mock_work_units_including_untrusted':raw_reported,
        'all_observed_Mock_work_units':known_partial,'all_observed_units_scope':'Valid emitter/unit/status/counter records only; partial when any unknown/invalid attempt exists.',
        'all_executed_Mock_work_units':known_partial if count_complete else None,
        'observed_work_units_by_delivery':dict(by_delivery),'Mock_status_counts':dict(statuses),
        'unknown_Do_only_or_stage_only_IDs':unknown,'duplicate_backend_IDs':duplicate,'unexpected_backend_IDs':unexpected,
        'invalid_backend_records':invalid_records,'total_known_Do_calls_including_four_primes':calls_total,
        'all_Do_call_counts_observed':calls_known,'conditional_no_channel_overflow':no_overflow,
        'channel_capacity':CHANNEL_CAPACITY,'shutdown_flush_ACK':None,'requests':per,
        'limitations':['Every prime uses its actual Gateway row, real delivery and independently decoded original SSE usage; no assumed four generations.',
            'Do/Close is local ownership closure, not per-request remote-stop ACK; quiescence is aggregate only.',
            'Default zero phase fields without stage witnesses remain null; raw values and actual work counters are preserved.',
            'Old backend_new_mock_work_units_observed retains delivery-selected complete MISS scope.']}
'''
source=source[:begin]+new+source[end:]
path.write_text(source,'utf-8',newline='\n')
