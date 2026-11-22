"""Estimate usable 16/9 slot windows from a completed native gateway run."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import gzip
import json
from math import ceil
from pathlib import Path
import sys


MS = 1_000_000


def stats(values):
    values = sorted(values)
    return {'n':len(values), **{f'p{p}':round(values[ceil(len(values)*p/100)-1],3)
                                for p in (50,95,99,100)}} if values else {'n':0}


def load(folder, evidence, label):
    with gzip.open(evidence/f'{label}-requests.safe.jsonl.gz','rt',encoding='utf-8') as ledger:
        rows = {r['session']:r for r in map(json.loads,ledger) if r['origin']}
    ids = {}
    with (folder/'aiperf/profile_export.jsonl').open(encoding='utf-8') as native:
        for item in map(json.loads,native):
            meta = item['metadata']
            if meta.get('benchmark_phase')!='profiling' or meta['conversation_id'] not in rows:
                continue
            headers = {k.lower():v for k,v in item['trace_data']['response_headers'].items()}
            ids[headers['x-request-id']] = meta['conversation_id']
    report = {}
    counts = Counter()
    with (folder/'gateway.log').open(encoding='utf-8') as access:
        for line in access:
            if not line.startswith('{'):
                continue
            log = json.loads(line)
            sid = ids.get(log.get('request_id'))
            if not sid or log.get('msg')!='request':
                continue
            ob = log.get('gateway_observation') or {}
            attempts = ob.get('attempts') or []
            first = (ob.get('upstream_first_visible') or {}).get('unix_ns')
            end = (ob.get('handler_finalize') or {}).get('unix_ns')
            dispatch = (attempts[0].get('adapter_dispatch') or {}).get('unix_ns') if len(attempts)==1 else None
            if not all(type(x) is int for x in (dispatch,first,end)) or not dispatch<first<end:
                counts['missing_or_nonsingle_clock']+=1
                continue
            assert sid not in report
            report[sid] = (log['backend_id'],dispatch,first,end,rows[sid]['queue_wait_ms'] or 0,
                           log.get('queue_redispatch_attempts',0),rows[sid]['ttft_ms'])
    counts['expected_origins'],counts['matched_origins']=len(rows),len(report)
    return report,dict(counts)


def availability(report, routing):
    events = defaultdict(list)
    states = {}
    limits = {}
    for node,dispatch,first,end,*_ in report.values():
        states[node] = [0,0]
        budget = routing['admission']['default'] | routing['admission'].get('overrides',{}).get(node,{})
        limits[node] = (min(routing['max_concurrency_per_instance'],
                            budget.get('max_inflight_requests',routing['max_concurrency_per_instance'])),
                        budget['max_waiting_requests'])
        events[dispatch].append((node,1,1,'dispatch'))
        events[first].append((node,0,-1,'first_content'))
        events[end].append((node,-1,0,'completed'))
    periods, opened, reason = [], None, None
    for at, event in sorted(events.items()):
        for node,live,pending,kind in event:
            state = states[node]
            state[0]+=live
            state[1]+=pending
        eligible = {node for node,(live,pending) in states.items()
                    if live<limits[node][0] and pending<limits[node][1]}
        if eligible and opened is None:
            opened = at
            reason = '+'.join(sorted({kind for node,live,pending,kind in event if node in eligible}))
        elif not eligible and opened is not None:
            if at-opened >= 3*MS:
                periods.append((opened,at,reason))
            opened = None
    if opened is not None:
        periods.append((opened,2**63-1,reason))
    return periods,limits


def analyze(evidence,label):
    receipt = json.loads((evidence/'execution.safe.json').read_bytes())
    assert receipt['status']=='finished' and receipt['engine_identity_preserved']
    job = next(j for j in receipt['arms'] if j['name']==label)
    assert job['phase']=='finished' and job['seconds']==600 and job['concurrency']==64
    folder = evidence/'work'/job['folder']
    routing = json.loads((folder.parent/'gateway.json').read_bytes())['routing']
    report,coverage = load(folder,evidence,label)
    periods,limits = availability(report,routing)
    ends = [end for _,end,_ in periods]
    immediate = sorted(dispatch for _,dispatch,_,_,wait,_,_ in report.values() if wait==0)
    long = []
    for _,dispatch,_,_,wait,attempts,_ in report.values():
        if wait<=50:
            continue
        start = dispatch-(wait-2)*MS
        stop = dispatch-2*MS
        first_gap, available_ms, why = None, 0, None
        for l,r,cause in periods[bisect_right(ends,start):]:
            if l>=stop:
                break
            left,right = max(start,l),min(stop,r)
            if right-left>=3*MS:
                available_ms += (right-left)/MS
                if first_gap is None:
                    first_gap,why = (dispatch-left)/MS, 'already_open' if l<start else cause
        long.append({'wait':wait,'available_ms':available_ms,'reason':why,'gap':first_gap,
                     'other_unqueued_dispatches':bisect_left(immediate,stop)-bisect_right(immediate,start),
                     'redispatch_attempts':attempts})
    return {'coverage':coverage,'limits':limits,'queued_over_50':len(long),
        'with_apparent_open_slot':sum(r['available_ms']>0 for r in long),
        'first_open_reason':dict(Counter(r['reason'] for r in long if r['reason'])),
        'with_other_unqueued_dispatch':sum(r['other_unqueued_dispatches']>0 for r in long),
        'sum_apparent_open_intervals_ms':stats(r['available_ms'] for r in long),
        'redispatch_attempts':stats(r['redispatch_attempts'] for r in long),
        'scope':'estimated from recorded upstream dispatch/visible/finalize; reservations are not observable'}


if __name__=='__main__':
    result = analyze(Path(sys.argv[1]),sys.argv[2])
    with Path(sys.argv[3]).open('x',encoding='utf-8') as output:
        json.dump(result,output,indent=2)
    print(json.dumps(result,separators=(',',':')))
