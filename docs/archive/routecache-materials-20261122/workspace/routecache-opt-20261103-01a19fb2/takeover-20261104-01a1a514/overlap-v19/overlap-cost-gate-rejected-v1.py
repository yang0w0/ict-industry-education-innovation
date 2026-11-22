"""Closed-only complete Mock attempt/unit accounting; no services or source changes."""
from collections import Counter, defaultdict
from pathlib import Path
import gzip
import hashlib
import json
import math
import re
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
if str(BASE) not in sys.path:sys.path.insert(0,str(BASE))
import independent_verify as strict

STATUSES=('completed','cancelled_or_incomplete','injected_error','injected_overload','injected_503','capacity_rejected')
FAULTS=set(STATUSES)-{'completed','cancelled_or_incomplete'}
CHANNEL_CAPACITY=4096


def integer(x):return type(x) is int and x>=0
def number(x):return type(x) in (int,float) and math.isfinite(x)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def stage_values(stage):
    """Scalar zero defaults without a reached-stage witness remain unknown."""
    first=stage.get('first_content_elapsed_ms')
    end=stage.get('generation_done_elapsed_ms')
    decode=stage.get('decode_start_elapsed_ms')
    prefill_end=stage.get('prefill_end_elapsed_ms')
    queue_end=stage.get('queue_end_elapsed_ms')
    observed=lambda x:number(x) and x>0
    queue_seen=any(observed(x) for x in (queue_end,prefill_end,decode,end))
    prefill_seen=any(observed(x) for x in (prefill_end,decode,end))
    decode_done=observed(end) and observed(decode) and end>=decode
    field=lambda name,seen:stage.get(name) if seen and number(stage.get(name)) and stage[name]>=0 else None
    return {'queue_wall_ms':field('queue_wall_ms',queue_seen),
            'prefill_wall_ms':field('prefill_wall_ms',prefill_seen),
            'decode_wall_ms':field('decode_wall_ms',decode_done),
            'decode_sleep_sum_ms':field('decode_sleep_sum_ms',decode_done),
            'first_content_elapsed_ms':first if number(first) and first>=0 else None,
            'generation_done_elapsed_ms':end if observed(end) else None,
            'remote_whole_work_lifetime_ms':None}


def analyze(access,stages,units,prime_ids,role,quiescent):
    """Pure audit. Every raw stage, duplicate, error and unknown stays in output."""
    if role not in ('control','treatment'):raise ValueError('Only frozen O/O roles')
    issues=[];per=[];status=Counter();units_by_path=Counter();calls_total=0
    observed_units=0;unknown=[];duplicate=[];unexpected=[];known=set(access)|set(prime_ids)
    for rid,records in stages.items():
        if rid not in known:unexpected.append(rid)
        if len(records)>1:duplicate.append(rid)
        for record in records:
            state=record.get('status');status[state]+=1
            work=record.get('output_work_units')
            if state not in STATUSES:issues.append('unknown_Mock_terminal_status:'+str(rid))
            if state in FAULTS:issues.append('actual_Mock_failure:'+str(rid))
            if record.get('backend_id')!='mock-a' or record.get('output_unit')!='mock_output_work_unit' or not integer(work):
                issues.append('invalid_Mock_counter_or_emitter:'+str(rid))
            else:observed_units+=work
    for rid in sorted(known):
        row=access.get(rid);records=stages.get(rid,[]);prime=rid in prime_ids
        path='PRIME' if prime else ('HIT' if row.get('cache_status')=='HIT' else 'MISS')
        if prime:
            calls=1
        else:
            observation=row.get('gateway_observation') or {}
            attempts=observation.get('attempts') or []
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
            if path=='HIT' and role=='control' and (records or calls):issues.append('control_HIT_has_backend_work:'+rid)
            if role=='treatment':
                begin=row.get('semantic_overlap_lookup_start_elapsed_ns');done=row.get('semantic_overlap_lookup_done_elapsed_ns')
                if not integer(begin) or not integer(done) or done<begin:issues.append('overlap_lookup_event_invalid:'+rid)
                if calls:
                    start=row.get('semantic_overlap_do_start_elapsed_ns');returned=row.get('semantic_overlap_do_return_elapsed_ns')
                    if not integer(start) or not integer(returned) or returned<start:issues.append('Do_interval_invalid:'+rid)
                if path=='HIT':
                    cancel=row.get('semantic_overlap_cancel_requested_elapsed_ns')
                    if not integer(cancel) or cancel<done:issues.append('cache_winner_cancel_witness_missing:'+rid)
                    release=row.get('semantic_overlap_work_released_elapsed_ns')
                    close=row.get('semantic_overlap_response_close_elapsed_ns')
                    returned=row.get('semantic_overlap_do_return_elapsed_ns')
                    if calls and (not integer(release) or not integer(returned) or release<returned):issues.append('work_released_before_Do_return:'+rid)
                    if close is not None and (not integer(close) or not integer(release) or release<close):issues.append('work_released_before_response_close:'+rid)
                    if row.get('semantic_overlap_returned_status') is not None and calls and close is None:issues.append('returned_response_missing_Close_witness:'+rid)
        if integer(calls):calls_total+=calls
        if calls is None or len(records)!=calls:
            unknown.append(rid)
            issues.append('Do_only_or_stage_only_population:'+rid)
        if path in ('MISS','PRIME'):
            if len(records)!=1 or records[0].get('status')!='completed':issues.append('selected_generation_not_complete:'+rid)
            if path=='MISS' and len(records)==1 and records[0].get('output_work_units')!=units.get(rid):issues.append('MISS_work_units_not_delivered_units:'+rid)
        elif len(records)==1 and records[0].get('status') not in ('completed','cancelled_or_incomplete'):
            issues.append('unused_generation_not_legal_terminal:'+rid)
        work_values=[r.get('output_work_units') for r in records]
        complete=integer(calls) and len(records)==calls and all(integer(x) for x in work_values)
        actual=sum(work_values) if complete else None
        if actual is not None:units_by_path[path]+=actual
        per.append({'request_id':rid,'delivery_path':path,'Do_calls':calls,'observed_Mock_records':len(records),
                    'executed_Mock_units':actual,'work_units_complete':complete,
                    'statuses':[r.get('status') for r in records],
                    'raw_stage_records':records,
                    'observed_stage_costs':[stage_values(r) for r in records],
                    'precise_remote_lifetime_ms':None})
    if unexpected:issues.append('unexpected_backend_request_IDs')
    if duplicate:issues.append('repeated_backend_stage_IDs')
    no_overflow=integer(calls_total) and calls_total<CHANNEL_CAPACITY and not unknown and not unexpected and not duplicate
    if not no_overflow:issues.append('conditional_stage_channel_no_overflow_not_established')
    if not quiescent:issues.append('real_Mock_quiescence_missing_before_stop')
    counts_complete=not unknown and not unexpected and not duplicate and no_overflow and quiescent and all(r['work_units_complete'] for r in per)
    return {'schema':'overlap_complete_Mock_cost_v1','passed':not issues,'issues':issues,
        'role':role,'count_complete':counts_complete,'precise_remote_lifetime_complete':False,
        'all_observed_Mock_records':sum(len(r) for r in stages.values()),'all_observed_Mock_work_units':observed_units,
        'all_executed_Mock_work_units':observed_units if counts_complete else None,
        'observed_work_units_by_delivery':dict(units_by_path),'Mock_status_counts':dict(status),
        'unknown_Do_only_or_stage_only_IDs':unknown,'duplicate_backend_IDs':duplicate,'unexpected_backend_IDs':unexpected,
        'total_known_Do_calls_including_four_primes':calls_total,'conditional_no_channel_overflow':no_overflow,
        'channel_capacity':CHANNEL_CAPACITY,'shutdown_flush_ACK':None,'requests':per,
        'limitations':['Do/Close is local transport ownership closure; no per-request remote-stop ACK.',
            'Quiescence supplies aggregate work-ended evidence, not per-request whole-work lifetime.',
            'Default zero phase values without stage witnesses remain null; actual decode work counters include undelivered work.',
            'Old backend_new_mock_work_units_observed remains delivery-selected complete MISS scope; this is a separate all-backend ledger.']}


def verify(batch,result,role):
    batch=Path(batch).resolve();strict.require_closed(batch)
    if result.get('passed') is not True:raise ValueError('Original whole-population gate must pass first')
    sources={};traces={};units={};access={};primes={};prime_access={};stages=defaultdict(list)
    def bind(path):
        path=Path(path);sources[str(path)]=sha(path);return path
    from matrix_timed_verify_v2 import rows
    path=bind(strict.choose_file(batch/'artifacts/profile_export.jsonl'))
    for row in rows(path):
        headers={str(k).lower():v for k,v in row['trace_data']['response_headers'].items()}
        rid=headers['x-request-id']
        if rid in traces:raise ValueError('Duplicate native response request ID')
        traces[rid]=row['metadata']['conversation_id'];units[rid]=row['metrics']['usage_completion_tokens']['value']
    for i in range(1,5):
        path=bind(batch/f'native/prime/source-{i:02d}.json');p=json.loads(path.read_text('utf-8'));rid=p.get('response_request_id')
        if not rid or rid in primes or rid in traces or p.get('status')!=200 or p.get('sse_done') is not True:raise ValueError('Four original prime identities do not close')
        primes[rid]=p
    audit=strict.Audit()
    for _,row in audit.lines(bind(strict.choose_file(batch/'native/gateway.stdout.log')),allow_banner=True):
        if isinstance(row,dict) and row.get('msg')=='request' and row.get('path')=='/v1/chat/completions':
            rid=row.get('request_id')
            if rid in traces:
                if rid in access:raise ValueError('Duplicate selected Gateway access row')
                access[rid]=row
            elif rid in primes:
                if rid in prime_access:raise ValueError('Duplicate original prime access ID')
                prime_access[rid]=row
            else:raise ValueError('Unexpected non-native/non-prime business request')
    if audit.issues or set(access)!=set(traces) or set(prime_access)!=set(primes):raise ValueError('Gateway cost access/prime population incomplete')
    path=bind(strict.choose_file(batch/'native/mock.stderr.log'))
    opener=gzip.open if strict.gzip_encoded(path) else open
    with opener(path,'rt',encoding='utf-8') as stream:
        for line in stream:
            text=re.sub(r'^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2} ','',line,count=1)
            if not text.lstrip().startswith('{'):continue
            row=json.loads(text)
            if isinstance(row,dict) and row.get('event')=='mock_request_stages':stages[row.get('request_id')].append(row)
    qpath=bind(batch/'backend-quiescence.json');q=json.loads(qpath.read_text('utf-8'))
    qlog=bind(Path(q['poll_log']['path']))
    if sha(qlog)!=q['poll_log']['sha256']:raise ValueError('Quiescence original poll log changed')
    quiescent=q.get('passed') is True and q.get('before_Mock_stop') is True and q.get('forced_or_stop_to_reduce_work') is False
    if quiescent:
        last=json.loads(qlog.read_text('utf-8').splitlines()[-1])['status']
        quiescent=all(type(last.get(k)) is int and last[k]==0 for k in ('inflight','waiting','decoding_tokens'))
    value=analyze(access,stages,units,primes,role,quiescent)
    value['source_sha256']=sources
    value['selected_native_requests']=len(traces)
    value['unmodified_delivery_scope_counters']=result['strict_result']['counts']
    for name,digest in sources.items():
        if sha(name)!=digest:raise ValueError('Cost source changed during closed verification')
    return value
