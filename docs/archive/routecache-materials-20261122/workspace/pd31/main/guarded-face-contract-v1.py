"""Bind extra guarded/queue receipts to the original immutable face."""
import hashlib,json
from pathlib import Path

def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def ref_found(rows,paths,digest):
 allowed={str(Path(p).resolve()) for p in paths}
 return any(str(Path(x['path']).resolve()) in allowed and x.get('sha256')==digest for x in rows)
def verify(series,face,runtime,guard_path,queue_path,require_formal=True):
 plan=read(face['plan_path']);assert sha(face['plan_path'])==face['plan_sha256']==runtime['plan_sha256']
 assert plan['capture_limits']['upstream_pool_policy']=='guarded_idle' and plan['capture_limits']['upstream_pool_max_idle_ms']==250
 summary=Path(runtime['summary_path']);assert sha(summary)==runtime['summary_sha256'];s=read(summary);cap=s['stack_close']['native_capture']
 assert runtime['runtime_valid'] and s['complete'] and cap['capture_valid'] and s['stack_close']['all_original_instances_exited']
 if require_formal:assert runtime['actual_business_requests']==runtime['planned']==14468
 g,q=read(guard_path),read(queue_path)
 assert g['status']==q['status']=='complete' and not g['errors'] and not q['errors']
 for key,receipt,field in [('guarded_policy_entry',g,'helper_sha256'),('queue_policy_entry',q,'script_sha256')]:
  spec=series[key];assert sha(spec['path'])==spec['sha256']==receipt[field]
 plan_paths=[face['plan_path'],Path(plan['out'])/'frozen-plan.json']
 for report in (g,q):
  assert ref_found(report['inputs'],[summary],runtime['summary_sha256'])
  assert ref_found(report['inputs'],plan_paths,face['plan_sha256'])
 assert g['native']['encoded_sha256']==cap['event_file_sha256'] and g['operations']==cap['upstream_rpc_attempts']
 assert g['actual_reuse_observed'] and g['response_close_metadata_equal'] and g['retired_connection_never_reused'] and g['observed_connection_leases_do_not_overlap']
 assert q['analysis']['counts']['request_events']==runtime['actual_business_requests']
 return dict(passed=True,guarded=dict(path=str(guard_path),sha256=sha(guard_path)),queue=dict(path=str(queue_path),sha256=sha(queue_path)),operations=g['operations'],queue_path_covered=q['analysis']['queue_path_covered'],positive_wait_covered=q['analysis']['positive_wait_covered'],source_summary_sha256=runtime['summary_sha256'],plan_sha256=face['plan_sha256'])
