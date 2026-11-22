"""Bind extra guarded/queue receipts to the original immutable face."""
import hashlib,json
from pathlib import Path

def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def ref_found(rows,paths,digest):
 allowed={Path(p).resolve() for p in paths}
 return any(Path(x['path']).resolve() in allowed and x.get('sha256')==digest for x in rows)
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

def verify_independent(series,face,runtime,independent):
 assert sha(face['plan_path'])==face['plan_sha256']==runtime['plan_sha256']
 plan=read(face['plan_path']);summary=Path(runtime['summary_path']);assert sha(summary)==runtime['summary_sha256']
 assert runtime['runtime_valid'] and independent['passed'] and independent['source_unchanged']
 assert independent['run_id']==face['run_id']==plan['run_id'] and independent['arm']==face['name'][0]==plan['arm']
 before=independent['source_before'];after=independent['source_after'];assert before==after
 identity=verify_runtime_plan_identity(series,face)
 assert ref_found(before,[face['plan_path']],face['plan_sha256']) or ref_found(before,[identity['runtime_plan_path']],identity['expected_runtime_plan_sha256'])
 assert ref_found(before,[summary],runtime['summary_sha256'])
 policy=series['observer_policy_entry'];assert sha(policy['path'])==policy['sha256']
 expected=read(policy['path'])['frozen_judges'];assert expected==series['independent_judges'] and len(expected)==4
 for judge in expected:assert sha(judge['path'])==judge['sha256'] and ref_found(before,[judge['path']],judge['sha256'])
 return dict(passed=True,run_id=face['run_id'],arm=plan['arm'],plan_sha256=face['plan_sha256'],summary_sha256=runtime['summary_sha256'],source_before_equals_after=True,runtime_plan_sha256=identity['expected_runtime_plan_sha256'],runtime_plan_bytes=identity['expected_runtime_plan_bytes'],writer_sha256=identity['writer_sha256'],serialization_supplement_sha256=series['serialization_supplement_entry']['sha256'],original_judges_sha256={x['path']:x['sha256'] for x in expected})

def verify_runtime_plan_identity(series,face):
 ref=series['serialization_supplement_entry'];assert sha(ref['path'])==ref['sha256']
 expected=next(x for x in read(ref['path'])['faces'] if x['name']==face['name']);assert expected==series['runtime_plan_identities'][face['name']]
 assert expected['registered_plan_sha256']==face['plan_sha256'] and Path(expected['registered_plan_path']).resolve()==Path(face['plan_path']).resolve()
 assert expected['run_id']==face['run_id'] and sha(face['plan_path'])==expected['registered_plan_sha256']
 path=Path(expected['runtime_plan_path']);assert path.stat().st_size==expected['expected_runtime_plan_bytes'] and sha(path)==expected['expected_runtime_plan_sha256']
 assert sha(expected['writer_path'])==expected['writer_sha256']
 return expected
