"""Read-only no-replay and current-D1 proof gate before any activation."""
import hashlib,importlib.util,json
from pathlib import Path
B=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def exists(p):return Path(p).exists()
def verify(view,correction,expected_unrun_names=None):
 for ref in correction['recovery_D1'].values():assert sha(ref['path'])==ref['sha256']
 ref=view['policy_contract_entry'];assert sha(ref['path'])==ref['sha256'];spec=importlib.util.spec_from_file_location('format_contract',ref['path']);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 face=next(x for x in view['faces'] if x['name']=='D1');rp=B/'main/formal-runtime-v9-D1.json';cp=B/'c/v9-D1-independent-v1-summary.json';runtime=read(rp);independent=read(cp)
 assert runtime['runtime_valid'] and runtime['all_original_instances_exited'] and runtime['unforced'] and runtime['source_hashes_stable'] and runtime['asset_hashes_stable']
 assert runtime['series_sha256']==correction['base_series']['sha256'] and runtime['series_id']=='v9'
 assert runtime['planned']==runtime['actual_business_requests']==independent['planned']==independent['actual_raw']==14468
 formal=independent['phases']['formal'];assert formal['planned']==formal['raw']==14400 and formal['complete_success'] and formal['preregistered_NEW_generation_window_ms_per_workunit']['n']==7200
 binding=m.verify_independent(view,face,runtime,independent)
 marker_path=B/'main/formal-extra-policy-v9-D1-format-v1.json';checkpoint_path=B/'main/final-series-v9-checkpoint-D1-format-v1.json';marker=read(marker_path);checkpoint=read(checkpoint_path)
 assert marker['passed'] and marker['reused_original_D1_evidence'] and marker['validation_correction']==view['validation_correction_entry'] and marker['independent_binding']==binding
 assert marker['summary_sha256']==runtime['summary_sha256'] and marker['plan_sha256']==face['plan_sha256']
 assert checkpoint['validation_correction']==view['validation_correction_entry'] and set(checkpoint['faces'])=={'D1'} and checkpoint['faces']['D1']['evidence_valid']
 current=checkpoint['faces']['D1'];assert current['independent_binding']==binding and current['runtime_sha256']==sha(rp) and current['independent_sha256']==sha(cp)
 assert checkpoint['valid_protocol_rounds']==checkpoint['target_qualified_rounds']==0 and not checkpoint['objective_achieved']
 assert read(B/'main/v9-serial-dispatch-result.json')['passed'] is False and read(B/'main/window199-close.json')['passed'] is False
 remaining=[f for f in view['faces'] if f['name']!='D1'];all_names=[f['name'] for f in remaining]
 names=all_names if expected_unrun_names is None else expected_unrun_names
 assert names in [all_names[i:] for i in range(len(all_names))] and names
 for face in remaining:
  if face['name'] not in names:continue
  name=face['name'];plan=read(face['plan_path'])
  for path in [B/'main'/f'formal-runtime-v9-{name}.json',Path(plan['out']),B/'main'/f'v9-{name}-launch.log',B/'c'/f'v9-{name}-independent-v1-summary.json',B/'main'/f'formal-extra-policy-v9-{name}-format-v1.json']:
   assert not exists(path),'remaining face/evidence already exists: '+str(path)
 return dict(passed=True,current_D1_binding=binding,runtime_sha256=sha(rp),independent_sha256=sha(cp),recovery_marker_sha256=sha(marker_path),recovery_checkpoint_sha256=sha(checkpoint_path),expected_unrun_faces=names,validation_correction=view['validation_correction_entry'])
