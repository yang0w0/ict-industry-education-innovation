"""Read closed a02 evidence; write only an independent diagnostic receipt."""
from pathlib import Path
from collections import Counter
import gzip
import hashlib
import json

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
ROOT=BASE/'l32ab/a02'
BATCH=ROOT/'batches/c032-gateway'
ART=BATCH/'artifacts'

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def op(p):
    with Path(p).open('rb') as f:compressed=f.read(2)==b'\x1f\x8b'
    return gzip.open(p,'rt',encoding='utf-8-sig') if compressed else Path(p).open(encoding='utf-8-sig')
def read(p):
    with op(p) as f:return json.load(f)
def rows(p):
    with op(p) as f:
        for line in f:yield json.loads(line)
def peak(intervals):
    ev=[]
    for a,b in intervals:ev.extend(((a,1),(b,-1)))
    value=maximum=0
    for _,delta in sorted(ev):value+=delta;maximum=max(maximum,value)
    assert value==0
    return maximum
def ranges(v):return {'count':len(v),'min_ns':min(v),'max_ns':max(v),'nonzero':sum(n!=0 for n in v)}

protected=[ROOT/'result.json',BATCH/'window.json',BASE/'load-ledger.jsonl']
before={str(p):sha(p) for p in protected}
markers={};statuses=[];inputs={};raw={};processed={};bad=Counter()
for p in (ART/'native-record-end-v1').glob('*.status.json'):statuses.append(read(p))
for p in (ART/'native-record-end-v1').glob('*.jsonl'):
    for row in rows(p):
        uid=row['client_uuid']
        if uid in markers:bad['duplicate_marker']+=1
        markers[uid]=row
for row in rows(ART/'profile_export_raw.jsonl'):
    md=row['metadata'];uid=md['x_request_id']
    if uid in raw:bad['duplicate_raw']+=1
    if row.get('status')!=200 or row.get('error') or md.get('was_cancelled'):bad['raw_failed']+=1
    done=any(p.get('value')=='[DONE]' for z in row['responses'] for p in z.get('packets',[]))
    if not done:bad['no_DONE']+=1
    raw[uid]={'start':row['start_perf_ns'],'last':row['responses'][-1]['perf_ns'],'has_raw_end': 'end_perf_ns' in row,'metadata':md}
for row in rows(ART/'profile_export.jsonl'):
    md=row['metadata'];uid=md['x_request_id']
    if uid in processed:bad['duplicate_processed']+=1
    if row['trace_data'].get('response_status_code')!=200:bad['processed_failed']+=1
    processed[uid]=row
assert not bad and set(processed)==set(raw) and set(markers)<=set(raw)
missing=set(raw)-set(markers)
last_deltas=[];metadata_deltas=[];mismatch=Counter()
for uid,z in markers.items():
    rr=raw[uid];md=rr['metadata']
    if z['session_id']!=md['conversation_id'] or z['start_perf_ns']!=rr['start'] or z['last_message_perf_ns']!=rr['last'] or not z['complete_native_SSE_marker']:mismatch['marker_native_identity_or_start_or_last']+=1
    last_deltas.append(z['consumer_sse_loop_finished_perf_ns']-rr['last'])
    metadata_deltas.append(z['consumer_sse_loop_finished_perf_ns']-(rr['start']+md['request_end_ns']-md['request_start_ns']))
assert not mismatch
metrics=read(ART/'profile_export_aiperf.json')
assert int(metrics['request_count']['avg'])==len(raw)==sum(s['records_seen'] for s in statuses)
quiet=read(BATCH/'dual-backend-quiescence.json');assert quiet['passed'] and quiet['before_stop']
nodes=quiet['polls'][-1]['nodes'];assert all(all(v[k]==0 for k in ('inflight','waiting','decoding_tokens')) for v in nodes.values())
report={
 'scope':'offline observer loss and timing boundary diagnosis; not formal recovery',
 'formal_arm_state':'failed, unchanged', 'native_successful_raw_count':len(raw),'native_processed_count':len(processed),
 'sidecar_rows':len(markers),'missing_sidecar_rows':len(missing),'missing_percent':100*len(missing)/len(raw),
 'sidecar_statuses':statuses,'missing_by_record_processor':dict(Counter(raw[u]['metadata']['record_processor_id'] for u in missing)),
 'whole_raw_contains_exact_end_perf_ns':sum(z['has_raw_end'] for z in raw.values()),
 'all_raw_have_DONE':True,'whole_raw_processed_UUID_match':True,'all_recorded_sidecar_identity_start_and_last_match_raw':True,
 'SSE_loop_end_minus_last_message':ranges(last_deltas),'SSE_loop_end_minus_metadata_duration_projection':ranges(metadata_deltas),
 'actual_intervals_recorded_subset_peak_lower_bound':peak((z['start_perf_ns'],z['consumer_sse_loop_finished_perf_ns']) for z in markers.values()),
 'whole_raw_start_to_last_message_peak_lower_bound':peak((z['start'],z['last']) for z in raw.values()),
 'exact_whole_native_SSE_loop_peak':'UNKNOWN: missing 3713 exact ends; last message/chunk/metadata end are not equivalent',
 'native_effective_concurrency':metrics.get('effective_concurrency'),
 'dual_backend_actual_quiescence':{'passed':True,'before_stop':True,'polls':len(quiet['polls']),'nodes':{k:{j:v[j] for j in ('completed','failed','rejected','inflight','waiting','decoding_tokens')} for k,v in nodes.items()}},
 'old_snapshot_quiescence':read(BATCH/'backend-quiescence.json'),
 'snapshot_failure_cause':'Inherited overlap_do_controller_v1.py QUIET.arm_outer_seconds=240 at line31; line201 remaining=min(10-elapsed,240-(now-_overlap_load_start)); after 600s native run remaining<=0 before first HTTP poll; independent new dual stop probe found both nodes empty before release',
 'source_pointers':{'cap':'native-record-end-observer-v2/rc_native_end_observer/observer.py:19,151','mandatory_status_gate':'native-record-end-observer-v2/rc_native_end_observer/observer.py:110','raw_omits_end':'aiperf/post_processors/raw_record_writer_processor.py:104-116','chunk_and_loop_end':'aiperf/transports/aiohttp_client.py:207,232','old_snapshot':'takeover-20261104-01a1a514/overlap-v19/overlap_do_controller_v1.py:31,138-141,194-226','new_dual_drain':'c32-long-20261106/runner-src/run.py:53-72'},
 'new_load_seconds':0,'original_receipts_and_ledger_sha256':before,
 'limitation':'Native response metrics may be reported diagnostically with full raw/processed validation; mandatory sidecar gate failed. Do not claim full-window exact concurrency, complete terminal cost snapshot, formal acceptance, or post-hoc cap enlargement.'}
assert before=={str(p):sha(p) for p in protected}
out=HERE/'a02-diagnosis/observer-cap.json';out.parent.mkdir(exist_ok=True)
with out.open('x',encoding='utf8') as f:json.dump(report,f,indent=2,ensure_ascii=False);f.write('\n')
print(json.dumps({k:report[k] for k in ['native_successful_raw_count','sidecar_rows','missing_sidecar_rows','missing_percent','whole_raw_contains_exact_end_perf_ns','SSE_loop_end_minus_last_message','SSE_loop_end_minus_metadata_duration_projection','actual_intervals_recorded_subset_peak_lower_bound','whole_raw_start_to_last_message_peak_lower_bound','exact_whole_native_SSE_loop_peak']},ensure_ascii=False))
