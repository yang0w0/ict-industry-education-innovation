"""Offline accounting of measured timer/queue spans; never a counterfactual score."""
import bisect,collections,hashlib,json,statistics
from pathlib import Path
R=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def metrics(values):
 v=sorted(values)
 def q(p):
  z=(len(v)-1)*p;i=int(z);return v[i]+(v[min(i+1,len(v)-1)]-v[i])*(z-i)
 return dict(n=len(v),mean=statistics.mean(v),p50=q(.5),p95=q(.95),p99=q(.99),max=max(v)) if v else dict(n=0)
def overlap(a,b,c,d):return max(0,min(b,d)-max(a,c))

result=read(R/'result.json');assert result['status']=='PASS_C256_TIMING_DIAGNOSIS_RAW_COMPLETE' and result['all_ports_free']
out=dict(status='PASS_OFFLINE_TRACE_AND_RAW_AUDIT',source_result_sha256=sha(R/'result.json'),arms={},limits=['All durations are measured same-process simulator spans, not physicalGPU execution.', 'Planned-versus-overrun partition is measured accounting, not a prediction of a faster redispatched workload.', 'No OS thread-ready-time evidence: timer-return delay cannot alone identify Windows timer, CPU contention or scheduling cause.', 'D0 then D1 is one-order overhead comparison only, not paired reverse-order performance qualification.'])
for arm in result['arms']:
 name=arm['name'];d=R/'runs'/name/name[0];summary=arm['summary'];cap=arm['capacity']
 assert summary['quality']=='PASS' and summary['errors']==summary['wrong_reuse']==summary['NEW_reuse']==0 and cap['client_peak_inflight']==256
 assert read(d/'cleanup.json')['all_ports_free']
 cl=read(d/'shared-closure.json');assert not cl['forced'] and cl['exit_code']==0 and cl['job_after']['active_processes']==0
 job=cl['job_before'];cpu=job['cpu_user_seconds']+job['cpu_kernel_seconds']
 stages=read(d/'stages.json');primes=read(d/'raw/primes.json');primeids={next(v for k,v in z['headers'].items() if k.lower()=='x-request-id') for z in primes}
 business=[s for s in stages if s['request_id'] not in primeids]
 rec=dict(n=summary['n'],TTFT_ms=summary['TTFT_ms'],TPOT_ms=summary['all_request_TPOT_ms']['mean'],origin_TPOT_ms=summary['origin_TPOT_ms']['mean'],RPS=summary['RPS'],correct_replays=summary['replay_n'],client_peak=cap['client_peak_inflight'],simulator_job_CPU_seconds=cpu,raw_sha256=sha(d/'raw/requests.jsonl'),preempted_by_replica={s['replica_id']:s['preemptions'] for s in read(d/'backend-final.json')})
 if name=='D0':out['arms'][name]=rec;continue
 path=d/'iterations.jsonl';by=collections.defaultdict(list);header=footer=None
 with path.open(encoding='utf-8') as f:
  for line in f:
   row=json.loads(line)
   if row['type']=='header':assert header is None;header=row
   elif row['type']=='footer':assert footer is None;footer=row
   else:
    assert row['type']=='iteration' and footer is None
    assert row['sequence']==len(by[row['gpu']]);by[row['gpu']].append(row)
 assert header['contract']=='private_iteration_wait_v1' and footer and not any(footer['dropped'].values())
 assert {k:len(v) for k,v in by.items()}==footer['records']
 start=min(s['diag_submitted_ns'] for s in business);end=max(s['diag_finished_ns'] for s in business)
 queues=collections.defaultdict(list);gpu_results={}
 for gpu,rows in by.items():
  for row in rows:
   assert 0<=row['begin_ns']<=row['wait_begin_ns']<=row['wait_end_ns']<=row['end_ns']
   assert row['actual_wait_ns']==row['wait_end_ns']-row['wait_begin_ns'] and row['planned_ns']>0
  chosen=[z for z in rows if start<=z['begin_ns'] and z['end_ns']<=end and not z['canceled']]
  assert chosen and all(z['actual_wait_ns']>=z['planned_ns'] for z in chosen)
  planned=sum(z['planned_ns'] for z in chosen);actual=sum(z['actual_wait_ns'] for z in chosen)
  totals={k:sum(z[k] for z in chosen)/1e9 for k in ['planned_ns','actual_wait_ns','initial_lock_ns','plan_ns','relock_ns','commit_ns']}
  shapes=collections.Counter((z['planned_ns'],z['prefill_units'],z['decode_sequences']) for z in chosen)
  gpu_results[gpu]=dict(iterations=len(chosen),totals_seconds=totals,wait_overrun_seconds=(actual-planned)/1e9,planned_fraction_of_wait=planned/actual,overrun_fraction_of_wait=(actual-planned)/actual,planned_ms=metrics(z['planned_ns']/1e6 for z in chosen),actual_wait_ms=metrics(z['actual_wait_ns']/1e6 for z in chosen),wait_overrun_ms=metrics((z['actual_wait_ns']-z['planned_ns'])/1e6 for z in chosen),initial_lock_ms=metrics(z['initial_lock_ns']/1e6 for z in chosen),relock_ms=metrics(z['relock_ns']/1e6 for z in chosen),top_work_shapes=[dict(planned_ms=k[0]/1e6,prefill_units=k[1],decode_sequences=k[2],n=n) for k,n in shapes.most_common(6)])
  begins=[z['wait_begin_ns'] for z in rows]
  for s in business:
   if s['gpu_id']!=gpu or s['status']!='completed' or s['diag_admitted_ns']<0:continue
   left,right=s['diag_submitted_ns'],s['diag_admitted_ns'];planned_queue=overrun_queue=0
   i=max(0,bisect.bisect_right(begins,left)-1)
   while i<len(rows) and rows[i]['wait_begin_ns']<right:
    z=rows[i];boundary=min(z['wait_end_ns'],z['wait_begin_ns']+z['planned_ns'])
    planned_queue+=overlap(left,right,z['wait_begin_ns'],boundary)
    overrun_queue+=overlap(left,right,boundary,z['wait_end_ns']);i+=1
   other=right-left-planned_queue-overrun_queue;assert other>=0
   queues[gpu].append(dict(request_id=s['request_id'],queue_ns=right-left,planned_wait_overlap_ns=planned_queue,wait_overrun_overlap_ns=overrun_queue,other_ns=other,first_content_elapsed_ms=s['first_content_elapsed_ms']))
 qsummary={}
 for gpu,items in queues.items():
  q=sum(z['queue_ns'] for z in items);p=sum(z['planned_wait_overlap_ns'] for z in items);o=sum(z['wait_overrun_overlap_ns'] for z in items)
  qsummary[gpu]=dict(n=len(items),mean_queue_ms=q/len(items)/1e6,mean_planned_overlap_ms=p/len(items)/1e6,mean_overrun_overlap_ms=o/len(items)/1e6,mean_other_ms=(q-p-o)/len(items)/1e6,planned_fraction_of_queue=p/q if q else None,wait_overrun_fraction_of_queue=o/q if q else None,other_fraction_of_queue=(q-p-o)/q if q else None)
 (R/f'{name}-queue-accounting.json').write_text(json.dumps(queues,indent=2)+'\n',encoding='utf-8')
 rec.update(trace_sha256=sha(path),trace_dropped=footer['dropped'],business_span_seconds=(end-start)/1e9,simulator_average_CPU_core_equivalents=cpu/((end-start)/1e9),per_GPU=gpu_results,completed_origin_queue_accounting=qsummary)
 out['arms'][name]=rec
control,observed=out['arms']['D0'],out['arms']['D1']
out['observer_one_order_comparison']=dict(P99_change_pct=(observed['TTFT_ms']['p99']/control['TTFT_ms']['p99']-1)*100,origin_TPOT_change_pct=(observed['origin_TPOT_ms']/control['origin_TPOT_ms']-1)*100,RPS_change_pct=(observed['RPS']/control['RPS']-1)*100)
(R/'analysis.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(out,ensure_ascii=False))
