"""Success-only statistics from native 0.13.0 raw/metric records; no invented metrics."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

import core
import dataset


def distribution(values):
    values = sorted(v for v in values if v is not None and math.isfinite(v))
    if not values:
        return {'n':0, 'p1':None, 'p5':None, 'p50':None, 'p95':None, 'p99':None, 'mean':None, 'max':None}
    return dict(n=len(values), mean=sum(values)/len(values), max=values[-1],
                **{f'p{p}':values[max(0, math.ceil(len(values)*p/100)-1)] for p in (1,5,50,95,99)})


def metric(record, name, unit):
    item = (record or {}).get('metrics', {}).get(name)
    if item is None:
        return None
    v, u = item['value'], item['unit']
    if not isinstance(v, (int,float)) or not math.isfinite(v):
        raise ValueError('Invalid native metric value: ' + name)
    if unit == 'ms':
        scales = {'ns':1e-6, 'nanoseconds':1e-6, 'us':.001, 'µs':.001, 'ms':1, 'milliseconds':1, 's':1000, 'seconds':1000}
        if u not in scales:
            raise ValueError('Unknown native metric time unit: ' + u)
        return v * scales[u]
    return v


def events(raw):
    for response in raw.get('responses', []):
        if 'packets' in response:
            data = '\n'.join(p.get('value','') for p in response['packets'] if p.get('name') == 'data')
        else:
            data = response.get('text','')
        if data:
            yield response['perf_ns'], data


def parse_raw(raw, record, labels, phase):
    payload = raw.get('payload')
    label = labels.get(dataset.payload_hash(payload), {}) if payload else {}
    metadata = raw.get('metadata', {})
    trace = (record or {}).get('trace_data') or {}
    headers = {k.lower():v for k,v in (trace.get('response_headers') or raw.get('response_headers') or {}).items()}
    content, ticks, usage, done, finished, malformed = [], [], None, False, False, False
    server_error = False
    for tick, data in events(raw):
        if data.strip() == '[DONE]':
            done = True
            continue
        try:
            obj = json.loads(data)
            # A terminal marker can close a failed stream too. Never promote
            # an SSE error envelope to success because earlier content exists.
            if 'error' in obj and obj['error'] is not None:
                server_error = True
            for choice in obj.get('choices', []):
                delta = choice.get('delta') or {}
                text = delta.get('content')
                if text:
                    content.append(text)
                    ticks.append(tick)
                finished = finished or choice.get('finish_reason') is not None
            if obj.get('usage'):
                usage = obj['usage']
        except (ValueError, TypeError, AttributeError):
            malformed = True
    errors = []
    if server_error:
        errors.append('sse_error')
    if raw.get('error') or (record or {}).get('error'):
        e = raw.get('error') or record['error']
        errors.append(str(e.get('type', e.get('code','native_error'))) if isinstance(e,dict) else 'native_error')
    if raw.get('status') != 200:
        errors.append('http_' + str(raw.get('status')))
    if not done:
        errors.append('missing_done')
    if not finished:
        errors.append('missing_finish_reason')
    if not content:
        errors.append('empty_content')
    if malformed:
        errors.append('malformed_event')
    answer = ''.join(content)
    oracle_ok = None
    if label and done and finished and content and not malformed and raw.get('status')==200 and not errors:
        try:
            parsed = json.loads(answer)
            oracle_ok = type(parsed.get('result')) is int and parsed['result'] == label['answer']
        except (ValueError, AttributeError):
            oracle_ok = False

    measurement_errors=[]
    tokens = (usage or {}).get('completion_tokens')
    if tokens is None or type(tokens) is not int or tokens <= 0:
        measurement_errors.append('missing_output_usage')
        tokens = None
    if type((usage or {}).get('prompt_tokens')) is not int:
        measurement_errors.append('missing_input_usage')
    start_perf = raw.get('start_perf_ns')
    ttft = (ticks[0]-start_perf)/1e6 if ticks and start_perf is not None else None
    decode = (ticks[-1]-ticks[0])/1e6 if len(ticks)>1 else None
    # Exact token-by-token latency is unavailable without per-chunk token counts.
    tpot = decode/(tokens-1) if decode is not None and decode > 0 and tokens and tokens > 1 else None
    icl = [(b-a)/1e6 for a,b in zip(ticks,ticks[1:])]
    if any(b<a for a,b in zip(ticks,ticks[1:])) or (ticks and start_perf is not None and ticks[0]<start_perf):
        errors.append('nonmonotonic_stream_time')
    if metadata.get('request_start_ns') is not None and metadata.get('request_end_ns') is not None and metadata['request_end_ns']<metadata['request_start_ns']:
        errors.append('reversed_wall_time')
    return {'request_id':headers.get('x-request-id') or metadata.get('x_request_id'), 'client_request_id':metadata.get('x_request_id'), 'session_num':metadata.get('session_num'),
            'start_ns':metadata.get('request_start_ns'), 'end_ns':metadata.get('request_end_ns'),
            'kind':label.get('kind','unknown'), 'intent_id':label.get('intent_id'),
            'length_tier':label.get('length_tier'), 'input_chars':label.get('input_chars'),
            'output_cap':label.get('max_tokens'), 'ok':not errors, 'error':'|'.join(errors),
            'measurement_errors':measurement_errors,
            'oracle_ok':oracle_ok, 'status':raw.get('status'), 'ttft_ms':ttft,
            'native_ttft_ms':metric(record, 'time_to_first_token','ms'),
            'tpot_ms':tpot, 'itl_ms':metric(record, 'inter_token_latency','ms'),
            'e2e_ms':metric(record, 'request_latency','ms'), 'decode_ms':decode,
            'output_tps':1000/tpot if tpot is not None and tpot>0 else None,
            'output_tokens':tokens, 'input_tokens':(usage or {}).get('prompt_tokens'),
            'content_chunks':len(ticks), 'icl_ms':icl, 'done':done,
            'cache_status':headers.get('x-cache-status',''), 'cache_layer':headers.get('x-cache-layer',''),
            'backend':headers.get('x-backend-id',''), 'cache_outcome':headers.get('x-cache-outcome',''),
            'route_strategy':headers.get('x-route-strategy',''),
            'semantic_query_ms':headers.get('x-semantic-query-ms'),
            'answer_sha256':hashlib.sha256(answer.encode()).hexdigest(),
            'payload_sha256':dataset.payload_hash(payload) if payload else None,
            'trace':{k:v for k,v in trace.items() if k.endswith('_ns') and isinstance(v,(int,float))}}


def summarize(rows, issue_seconds):
    ok = [r for r in rows if r['ok']]
    metrics = {}
    for key in ('ttft_ms','native_ttft_ms','tpot_ms','itl_ms','output_tps','e2e_ms','decode_ms','input_tokens','output_tokens'):
        metrics[key] = distribution([r.get(key) for r in ok])
        metrics[key]['excluded_from_successes'] = len(ok)-metrics[key]['n']
    metrics['icl_ms'] = distribution([v for r in ok for v in r['icl_ms']])
    misses = [r for r in ok if r['kind']=='new' and r['cache_status'] not in ('HIT','MERGED')]
    counts = {'sent':len(rows), 'success':len(ok), 'failed':len(rows)-len(ok),
              'errors':dict(Counter(r['error'] for r in rows if not r['ok'])),
              'kinds':dict(Counter(r['kind'] for r in rows)),
              'cache_status':dict(Counter(r['cache_status'] or 'MISSING' for r in rows)),
              'cache_layer':dict(Counter(r['cache_layer'] or 'NONE' for r in rows)),
              'backends':dict(Counter(r.get('backend') or 'UNKNOWN' for r in rows)),
              'unexpected_new_reuse':sum(r['kind']=='new' and r['cache_status'] in ('HIT','MERGED') for r in rows),
              'wrong_answer':sum(r.get('oracle_ok') is False for r in rows)}
    eligible=sum(r['cache_status'] in ('HIT','MERGED','MISS') for r in rows)
    response_hits=sum(r['cache_status']=='HIT' for r in rows)
    merged=sum(r['cache_status']=='MERGED' for r in rows)
    cache_rates={
        'eligible_denominator':eligible,
        'response_hit_rate':response_hits/eligible if eligible else None,
        'exact_l1_l2_hit_rate':sum(r['cache_status']=='HIT' and r['cache_layer'] in ('L1','L2') for r in rows)/eligible if eligible else None,
        'semantic_l3_hit_rate':sum(r['cache_status']=='HIT' and r['cache_layer']=='L3' for r in rows)/eligible if eligible else None,
        'merge_rate':merged/eligible if eligible else None,
        'avoided_backend_request_rate':(response_hits+merged)/eligible if eligible else None,
        'note':'HIT and MERGED are separate; avoided requests are not generated token savings.'}
    start = [r['start_ns'] for r in rows if r.get('start_ns') is not None]
    end = [r['end_ns'] for r in rows if r.get('end_ns') is not None]
    span = (max(end)-min(start))/1e9 if start and end and max(end)>min(start) else None
    timeline = sorted([(r['start_ns'],1) for r in rows if r.get('start_ns') is not None] +
                      [(r['end_ns'],-1) for r in rows if r.get('end_ns') is not None])
    active = peak = 0
    for _, delta in timeline:
        active += delta
        peak = max(peak,active)
    return {'counts':counts, 'cache_rates':cache_rates,'success_rate':len(ok)/len(rows) if rows else None, 'metrics':metrics,
            'new_generation_tpot_ms':distribution([r['tpot_ms'] for r in misses]),
            'new_generation_tpot_excluded':sum(r['tpot_ms'] is None for r in misses),
            'success_rps_issue_window':len(ok)/issue_seconds,
            'success_output_tps_issue_window':sum(r.get('output_tokens') or 0 for r in ok)/issue_seconds,
            'success_rps_including_drain':len(ok)/span if span else None,
            'actual_issue_span_seconds':(max(start)-min(start))/1e9 if len(start)>1 else 0,
            'actual_completion_span_seconds':span, 'observed_peak_client_concurrency':peak,
            'quantile_method':'nearest_rank', 'latency_population':'complete valid successful responses only',
            'itl_definition':'native request-average ITL; ICL is separate content chunk gap distribution',
            'generation_limit':'NEW/MISS client delivery window is a proxy, not engine token timestamps'}


def jsonlines(files):
    for file in files:
        with Path(file).open(encoding='utf-8') as stream:
            for line in stream:
                if line.strip():
                    yield json.loads(line)


def analyze_arm(folder, label_file, seconds, request_cap, role,finite=False):
    folder = Path(folder)
    opener = gzip.open if str(label_file).endswith('.gz') else open
    with opener(label_file, 'rt', encoding='utf-8') as stream:
        labels = {x['payload_sha256']:x for x in map(json.loads,stream)}
    records = {}
    for r in jsonlines((folder/'artifacts').glob('**/profile_export.jsonl')):
        key = r['metadata'].get('x_request_id') or str(r['metadata']['session_num'])
        if key in records:
            raise ValueError('Duplicate native metric record')
        records[key] = r
    raws = list((folder/'artifacts').glob('**/profile_export_raw.jsonl'))
    if not raws:
        raws = list((folder/'artifacts').glob('raw_records/raw_records_*.jsonl'))
    if not raws:
        raise ValueError('Native raw export missing')
    rows, seen = [], set()
    for raw in jsonlines(raws):
        if raw.get('metadata',{}).get('benchmark_phase') == 'warmup':
            continue
        key = raw['metadata'].get('x_request_id') or str(raw['metadata']['session_num'])
        if key in seen:
            raise ValueError('Duplicate native raw request')
        seen.add(key)
        rows.append(parse_raw(raw,records.get(key),labels,None))
    summary = summarize(rows,seconds)
    gates = []
    if not rows or (not finite and len(rows)>=request_cap):
        gates.append('empty_or_input_exhausted')
    # At low closed-loop concurrency, a long final request can occupy the slot
    # through the end of the dispatch window; last-start alone is not its duration.
    native_summary_files=list((folder/'artifacts').glob('profile_export_aiperf.json'))
    native_info={}
    if native_summary_files:
        doc=json.loads(native_summary_files[0].read_text(encoding='utf-8'))
        native_info={'is_complete':doc.get('is_complete'),'was_cancelled':doc.get('was_cancelled'),
                     'benchmark_duration':doc.get('benchmark_duration'),
                     'phases':doc.get('input_config',{}).get('phases')}
        if not doc.get('is_complete') or doc.get('was_cancelled'):
            gates.append('native_incomplete_or_cancelled')
        phases=doc.get('input_config',{}).get('phases') or []
        if len(phases)!=1 or phases[0].get('duration')!=seconds or phases[0].get('requests')!=request_cap:
            gates.append('native_phase_identity_mismatch')
    else:
        gates.append('native_summary_missing')
    summary['native_runtime_evidence']=native_info
    if not finite and seconds >= 60 and max(summary['actual_issue_span_seconds'],summary['actual_completion_span_seconds'] or 0) < seconds*.98:
        gates.append('issue_window_short')
    if summary['counts']['kinds'].get('unknown'):
        gates.append('unmatched_payload')
    if len(records)!=len(rows):
        gates.append('metric_raw_inventory_mismatch')
    successful=[r for r in rows if r['ok']]
    if any(r['native_ttft_ms'] is None or r['e2e_ms'] is None for r in successful):
        gates.append('core_native_metric_missing')
    if any(r['measurement_errors'] for r in successful):
        gates.append('server_usage_missing')
    if any(r['output_tokens']>1 and r['content_chunks']>1 and r['itl_ms'] is None for r in successful):
        gates.append('native_itl_missing')
    if any(r['ok'] and r['cache_status'] not in ('HIT','MERGED','MISS','BYPASS','DISABLED') for r in rows) and role=='G':
        gates.append('missing_gateway_cache_headers')
    if role=='B' and any(r['cache_status'] in ('HIT','MERGED') for r in rows):
        gates.append('baseline_response_cache_active')
    if role=='G' and any(r['ok'] and r['cache_status']=='DISABLED' for r in rows):
        gates.append('optimized_response_cache_disabled')
    if summary['counts']['unexpected_new_reuse'] or summary['counts']['wrong_answer']:
        gates.append('answer_or_reuse_correctness_failure')
    summary.update(validity_failures=gates, valid=not gates, role=role)
    core.write_json(folder/'summary.json',summary)
    with (folder/'requests.jsonl').open('x',encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n')
    flat = [{k:v for k,v in row.items() if k not in ('icl_ms','trace')} for row in rows]
    with (folder/'requests.csv').open('x',encoding='utf-8',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(flat[0]) if flat else ['ok'])
        writer.writeheader()
        writer.writerows(flat)
    # Diagnostic views: kind, actual output length, backend, cache, length tier and ten-second windows.
    groups = defaultdict(list)
    origin = min((r['start_ns'] for r in rows if r['start_ns'] is not None),default=0)
    for r in rows:
        for axis in ('kind','length_tier','backend','cache_status','cache_layer'):
            groups[f'{axis}={r.get(axis)}'].append(r)
        groups[f'time_bin={int((r["start_ns"]-origin)/1e10) if r["start_ns"] else "unknown"}'].append(r)
        for axis in ('input_tokens','output_tokens'):
            value=r.get(axis)
            bucket='missing' if value is None else '0-127' if value<128 else '128-255' if value<256 else '256-4095' if value<4096 else '4096-16383' if value<16384 else '16384+'
            groups[f'actual_{axis}={bucket}'].append(r)
    core.write_json(folder/'breakdown.json',{k:summarize(v,10 if k.startswith('time_bin') else seconds) for k,v in groups.items()})
    return summary


def pair(b,g):
    def gain(x,y):
        return (x-y)/x if x is not None and y is not None and x>0 else None
    return {'invalid':not b['valid'] or not g['valid'],
            'ttft_gain':gain(b['metrics']['ttft_ms']['p99'],g['metrics']['ttft_ms']['p99']),
            'tpot_gain':gain(b['new_generation_tpot_ms']['p99'],g['new_generation_tpot_ms']['p99']),
            'throughput_gain':(g['success_rps_issue_window']/b['success_rps_issue_window']-1) if b['success_rps_issue_window'] else None,
            'baseline_success_rate':b['success_rate'], 'gateway_success_rate':g['success_rate']}
