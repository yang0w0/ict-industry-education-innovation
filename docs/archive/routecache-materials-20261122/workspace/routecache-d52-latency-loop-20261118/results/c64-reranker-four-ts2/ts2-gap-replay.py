"""Replay the closed TS2 ledgers and measure CPU gaps between runtime stream syncs."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import re
import sys

root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root))
import four_timestamp_report as f
import ts1_canary

def read(path):
    return json.loads(path.read_bytes())

def interval_union(rows,start,end,start_key,end_key):
    return f.span_union((max(start,row[start_key]),min(end,row[end_key])) for row in rows
                        if row[end_key]>start and row[start_key]<end)

def read_verified(case):
    saved=read(root/'ts1-timestamps.safe.json')
    replay=f.report(case,root/'ts1-server.jsonl',root/'ts1-cupti.jsonl',case/'scope.json')
    if saved!=json.loads(json.dumps(replay,allow_nan=False)):
        raise ValueError("Closed report differs from replay")
    return replay

def proven_gaps(replay,case):
    if not all(replay["checks"].values()):
        return {"status":"trace_chain_not_bound"}
    scope=read(case/'scope.json')
    sv,se,_,sb=f.read_ledger(root/'ts1-server.jsonl',f.SERVER_EVENTS,f.CAP_SERVER)
    cu,ce,_,cb=f.read_ledger(root/'ts1-cupti.jsonl',f.CUPTI_EVENTS,f.CAP_CUPTI)
    assert f.server_trace_integrity(sv,se,sb,scope,require_diagnostics=True)
    assert f.cupti_trace_integrity(cu,ce,cb,scope,require_diagnostics=True)
    _,_,batches,_,unpaired=f.server_index(sv,scope,se)
    assert not unpaired and not any(se.values())
    assert f.cuda_structure(cu,batches,ce)
    pe=Counter()
    phase_ok,phases=f.host_phase_index(cu,batches,scope,pe)
    assert phase_ok
    splits,_=f.cuda_index(cu,batches,scope,host_phases=phases)
    wrappers=f.group(cu['ts1_batch'],lambda row:row['batch_id'])
    apis=f.group(cu['ts1_api'],lambda row:row['batch_id'])
    blocking=defaultdict(list)
    for request in replay['requests']:
        for task in request.get('tasks',[]):
            if "blocking_batch" not in task:
                continue
            b=task['blocking_batch']
            blocking[b['batch_id']].append({'lane':request['lane'],'ordinal':request['ordinal'],'task':task['task'],
              'doc':task['doc'],'http_elapsed_ns':request['http_elapsed_ns'],'enqueue_ns':task['enqueue_ns'],
              'next_batch_id':task['first_batch_id'],'lower_bound_ns':b['lower_bound_ns']})
    ranges=[]
    sync_pattern=re.compile(r'^cudaStreamSynchronize(?:_ptsz)?(?:_v\d+)?(?:_ptsz)?$')
    for bid,b in batches.items():
        if not (b['in_scope'] and b['membership_complete'] and b['result']==0 and bid in splits):
            continue
        w=f.one(wrappers[bid])
        if not f.wrapper_contains_batch(w,b) or len(apis[bid])!=w['api_count']:
            continue
        rows=apis[bid]
        assert all(f.api_inside_batch(r,b) for r in rows)
        def valid(r):
            return f.valid_cpu_interval(r) and w['cpu_start_ns']<=r['cpu_start_ns']<=r['cpu_end_ns']<=w['cpu_end_ns']
        syncs=sorted((r for r in rows if r['kind']=='runtime' and r['class']=='sync' and sync_pattern.fullmatch(r['api'])),
                     key=lambda r:(r['start_ns'],r['end_ns'],r['correlation']))
        for ix,(first,last) in enumerate(zip(syncs,syncs[1:]),1):
            left,right=first['end_ns'],last['start_ns']
            cpu_left,cpu_right=first['cpu_end_ns'],last['cpu_start_ns']
            if not (first['result']==last['result']==0 and valid(first) and valid(last)
                    and 0<=cpu_right-cpu_left<=right-left):
                continue

            def selected(records):
                return [r for r in records if r['end_ns']>left and r['start_ns']<right]

            def summarize(records):
                cpu=[r for r in records if r.get('cpu_usable')]
                return {'calls':len(records),'wall_union_ns':interval_union(records,left,right,'start_ns','end_ns'),
                   'thread_cpu_known_union_ns':interval_union(cpu,cpu_left,cpu_right,'cpu_start_ns','cpu_end_ns'),
                   'cpu_unusable_calls':len(records)-len(cpu)}

            hp=selected(phases.get(bid,[]))
            cuda=[r | {'cpu_usable':valid(r)} for r in selected(rows)]
            hands=summarize(hp)
            api=summarize(cuda)
            union=summarize(hp+cuda)
            missing=union['cpu_unusable_calls']
            wall_overlap=hands['wall_union_ns']+api['wall_union_ns']-union['wall_union_ns']
            cpu_overlap=(None if missing else hands['thread_cpu_known_union_ns']+api['thread_cpu_known_union_ns']
                         -union['thread_cpu_known_union_ns'])
            sp=splits[bid]
            ranges.append({'batch':bid,'sync_pair_index':ix,'tokens':b['tokens'],'thread':b['tid'],
               'gap_wall_ns':right-left,'gap_cpu_ns':cpu_right-cpu_left,'start_ns':left,'end_ns':right,
               'predecessor_requests':blocking[bid],
               'gap_phases':{k:summarize([r for r in hp if r['phase']==k]) for k in f.HOST_PHASES},
               'gap_cuda_apis':{k:summarize([r for r in cuda if r['class']==k]) for k in ('launch','graph_prepare','sync')},
               'gap_phase_union':hands,'gap_cuda_union':api,'gap_combined_union':union,
               'gap_overlap':{'wall_ns':wall_overlap,'thread_cpu_ns':cpu_overlap},
               'gap_unattributed_wall_ns':right-left-union['wall_union_ns'],
               'gap_unattributed_cpu_ns':None if missing else cpu_right-cpu_left-union['thread_cpu_known_union_ns'],
               'batch_wall_ns':b['wall_ns'],'batch_cpu_ns':b['cpu_ns'],
               'first_kernel_own_submission_delay_ns':sp.get('first_kernel_submitted_to_start_ns'),
               'batch_earliest_verified_submission_ns':sp.get('first_submitted_ns'),
               'observed_kernel_witness':sp.get('submitted_kernel_example')})
    ranges.sort(key=lambda r:(-r['gap_cpu_ns'],r['batch'],r['sync_pair_index']))
    comparable=[r for r in ranges if 248_000_000<=r['gap_cpu_ns']<=267_999_999]
    first_pairs=[r for r in ranges if r['sync_pair_index']==1]
    linked=[r for r in ranges if r['predecessor_requests']]
    return {'status':'structurally_bound','scope_batch_count':len(splits),'sync_gap_count':len(ranges),
      'at_least_200ms_count':sum(r['gap_cpu_ns']>=200_000_000 for r in ranges),
      'range_248_to_267ms_count':len(comparable),'range_248_to_267ms_examples':comparable[:4],
      'top_gaps':ranges[:5],'largest_first_pair':first_pairs[0] if first_pairs else None,
      'largest_verified_predecessor_gap':linked[0] if linked else None,
      'total_known_kernel_rows':sum(s.get('correlated_kernel_rows',0) for s in splits.values()),
      'total_rows_with_bound_submission':sum(s.get('submitted_rows',0) for s in splits.values())}

mode=sys.argv[2]
if mode in ('canaries','all'):
    for d in (root/'initial-stop'/'canary',root/'canary'):
        if not d.is_dir():
            continue
        claimed=read(d/'canary.safe.json')
        fresh=ts1_canary.assess(d,read(d/'scope.safe.json'),read(d/'stress-attempts.safe.json'))
        assert all(fresh[k]==claimed[k] for k in fresh)
        print(d.name,'canary',fresh['passed'],'kernels',fresh['scoped_kernels'],flush=True)
if mode in ('closed','all'):
    case=root/'latency-loop-ts2-capture'
    replay=read_verified(case)
    analysis=proven_gaps(replay,case)
    output=root/'ts2-gap-analysis.safe.json'
    data=json.dumps(analysis,indent=2,allow_nan=False)+'\n'
    if output.is_file():
        assert output.read_text()==data
    else:
        with output.open('x',encoding='utf8',newline='\n') as fobj: fobj.write(data)
    print('closed report matches; gap status:',analysis['status'],flush=True)
