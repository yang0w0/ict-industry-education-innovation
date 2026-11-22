"""Join real Mock terminal work and gateway cancellation by the same request ID."""
import argparse
import collections
import csv
import json
from pathlib import Path
from recompute import lines, stats

ROOT=Path(__file__).resolve().parents[1]
HIST=ROOT.parent/'l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03'


def audit(folder):
    records=json.loads((folder/'requests-audited.json').read_text('utf-8-sig'))
    work=json.loads((folder/'backend-work-audited.json').read_text('utf-8-sig'))['records']
    stage={r['request_id']:r for r in work};assert len(stage)==len(work)
    logs={r['request_id']:r for r in lines(folder/'instance/gateway.log') if r.get('msg')=='request'}
    result=[]
    for r in records:
        gid=r['gateway_request_id'];s=stage.get(gid,{});g=logs[gid]
        cancel=g.get('semantic_overlap_cancel_requested_elapsed_ns')
        released=g.get('semantic_overlap_work_released_elapsed_ns')
        result.append(dict(gateway_id=gid,client_id=r['client_request_id'],cohort=r['cohort'],
            cache_status=r['cache_status'],correct_l3_hit=r['correct_l3_hit'],
            selected=g.get('semantic_overlap_attempt_backend_id',g.get('backend_id')),
            do_calls=g.get('semantic_overlap_do_calls'),
            pre_adapter_entered=g.get('request_execution_pre_adapter_callback_entered',False),
            backend_terminal_record=bool(s),backend_status=s.get('status'),
            output_work_units=s.get('output_work_units'),queue_wall_ms=s.get('queue_wall_ms'),
            prefill_wall_ms=s.get('prefill_wall_ms'),
            decode_wall_ms=s.get('decode_wall_ms') if s.get('decode_start_elapsed_ms',0)>0 else None,
            raw_decode_wall_ms=s.get('decode_wall_ms'),
            decode_start_recorded=s.get('decode_start_elapsed_ms',0)>0,
            decode_sleep_sum_ms=s.get('decode_sleep_sum_ms'),
            mock_terminal_elapsed_ms=s.get('generation_done_elapsed_ms'),
            first_mock_content_elapsed_ms=s.get('first_content_elapsed_ms'),
            cancel_requested_elapsed_ns=cancel,work_released_elapsed_ns=released,
            local_cancel_to_release_ms=(released-cancel)/1e6 if cancel is not None and released is not None else None,
            native_first_body_ms=r['native_ttft_ms'],
            lookup_finished_elapsed_ms=(g['request_execution_lookup_finished_elapsed_ns']/1e6
                                        if 'request_execution_lookup_finished_elapsed_ns' in g else None),
            stage1_verdict=g.get('request_execution_stage1_verdict'),
            cleanup_joined=g.get('request_execution_lookup_joined'),
            http_success=r['success']))
    summary={}
    for name,pred in [('ALL',lambda r:True),('correct_L3_HIT',lambda r:r['correct_l3_hit']),
                      ('MISS',lambda r:r['cache_status']=='MISS'),('NEW',lambda r:r['cohort']=='NEW')]:
        rr=[r for r in result if pred(r)]
        summary[name]=dict(n=len(rr),do_calls=sum(r['do_calls'] or 0 for r in rr),
            do_calls_missing=sum(r['do_calls'] is None for r in rr),
            observed_backend_requests=sum(r['backend_terminal_record'] for r in rr),
            do_entered_but_no_backend_record=sum((r['do_calls'] or 0)>0 and not r['backend_terminal_record'] for r in rr),
            no_do=sum(r['do_calls']==0 for r in rr),
            status_counts=dict(collections.Counter(r['backend_status'] for r in rr)),
            observed_output_work_units=sum(r['output_work_units'] or 0 for r in rr),
            observed_decode_wall_ms=sum(r['decode_wall_ms'] or 0 for r in rr),
            decode_start_recorded=sum(r['decode_start_recorded'] for r in rr),
            observed_decode_sleep_sum_ms=sum(r['decode_sleep_sum_ms'] or 0 for r in rr),
            raw_decode_wall_invalid_without_decode_start=sum(not r['decode_start_recorded'] and r['raw_decode_wall_ms'] is not None for r in rr),
            observed_prefill_wall_ms=sum(r['prefill_wall_ms'] or 0 for r in rr),
            queue_wall_ms=stats([r['queue_wall_ms'] for r in rr]),
            native_first_body_ms=stats([r['native_first_body_ms'] for r in rr]),
            local_cancel_to_release_ms=stats([r['local_cancel_to_release_ms'] for r in rr]),
            lookup_finished_timestamp_missing=sum(r['lookup_finished_elapsed_ms'] is None for r in rr),
            hypothetical_no_launch_before_lookup_count={str(delay):sum(r['correct_l3_hit'] and r['lookup_finished_elapsed_ms'] is not None and r['lookup_finished_elapsed_ms']<=delay for r in rr) for delay in (50,100)},
            hypothetical_note='Only offline screening. Actual changed dispatch, queueing and throughput require paired live arms.')
    summary['boundary']=('Mock output work units and stage wall time are simulation proxies. A terminal cancellation record proves Mock handler termination; '
                         'absolute remote stop latency after gateway cancel is UNKNOWN because the common request ID has no cross-process monotonic origin. '
                         'Local cancel-to-release uses one request gateway elapsed timestamps only; missing backend records are not zero work.')
    return result,summary


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--folder',type=Path);ap.add_argument('--out',type=Path,default=ROOT/'analysis/speculation-historical');args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True);total=[];sums={}
    folders={'arm':args.folder} if args.folder else {r:HIST/r/'gateway' for r in ['r1','r2']}
    for name,p in folders.items():
        rows,s=audit(p);sums[name]=s;total += [dict(round=name,**r) for r in rows]
    (args.out/'summary.json').write_text(json.dumps(sums,ensure_ascii=False,indent=2),encoding='utf-8')
    with (args.out/'requests.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=total[0]);w.writeheader();w.writerows(total)
    print(json.dumps({k:v['correct_L3_HIT'] for k,v in sums.items()},ensure_ascii=False))


if __name__=='__main__':main()
