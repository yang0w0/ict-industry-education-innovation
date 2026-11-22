import gzip,hashlib,json,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];P=B.parent/'pdu14/run';summary=json.loads((P/'summary.json').read_bytes());cap=summary['stack_close']['native_capture'];path=Path(cap['events_path'])
assert path.stat().st_size==cap['event_file_bytes']==6016920 and hashlib.sha256(path.read_bytes()).hexdigest()==cap['event_file_sha256']=='ec517161ac2a1c0be222d37ad3587d883196f83014b1a402f2fe3b6cd39e58e1'
counts={};ops={};decoded=0;rawsha=hashlib.sha256();last=0;failures=[]
with gzip.open(path,'rb') as stream:
 while True:
  raw=stream.readline(16777217)
  if not raw:break
  assert len(raw)<=16777216;decoded+=len(raw);assert decoded<=33554432;rawsha.update(raw)
  e=json.loads(raw);assert e['clock_id']==cap['clock_id'] and e['sequence_id']==last+1;last+=1;k=e['kind'];counts[k]=counts.get(k,0)+1;o=ops.setdefault(e['operation_id'],{})
  if k=='native_request':o['request']={x:e.get(x) for x in ['event_id','event_monotonic_ns','method','target_path','body_bytes','body_sha256','timing']}
  elif k=='native_response':o['response']={x:e.get(x) for x in ['event_id','event_monotonic_ns','status','body_bytes','body_sha256','timing','upstream_attempt']}
  elif k=='native_transport_closed':
   o['closed']={x:e.get(x) for x in ['event_id','event_monotonic_ns','error','timing','upstream_attempt','response_event_id']}
   if e.get('error'):failures.append(dict(operation_id=e['operation_id'],**o['closed']))
  else:raise AssertionError('unexpected original event type')
assert decoded==cap['raw_canonical_bytes']==12676357 and last==cap['events']==cap['written']==1511
for f in failures:
 f['request']=ops[f['operation_id']].get('request');t=f['timing'];start=t.get('upstream_connect_start_monotonic_ns',t['upstream_start_monotonic_ns']);end=t.get('upstream_connect_error_monotonic_ns',f['event_monotonic_ns']);f['observed_connect_error_duration_ms']=(end-start)/1000000;f['other_successfully_closed_RPCS_during_interval']=sum(1 for op,o in ops.items() if op!=f['operation_id'] and o.get('closed',{}).get('error') is None and start<=o.get('closed',{}).get('event_monotonic_ns',0)<=end)
r=dict(status='complete',source_failure_not_revalidated=True,partial_performance=None,encoded_bytes=path.stat().st_size,encoded_sha256=cap['event_file_sha256'],decoded_bytes=decoded,decoded_sha256=rawsha.hexdigest(),event_counts=counts,operations=len(ops),failure_operations=failures,actual_business=774,undispatched=4094,timeout=10,native_retry=0,all_original_instances_exited=summary['stack_close']['all_original_instances_exited'],no_system_change=True,observed_unix_ns=time.time_ns())
with (B/'main/pdu14-failed-transport-metadata-attempt-1.json').open('x',encoding='utf8') as f:json.dump(r,f,ensure_ascii=False,indent=2)
print(json.dumps(r,ensure_ascii=False))
