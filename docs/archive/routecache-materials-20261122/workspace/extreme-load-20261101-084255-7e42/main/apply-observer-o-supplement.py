"""Bind measured O observation growth after all current windows closed."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'ict-industry-education-innovation-develop/tests/l3-acceptance'))
import extreme_load as E
import json
import shutil

root=Path(__file__).resolve().parents[1]
E.check_frozen(root)
active=set()
for line in (root/'main/execution-ledger.jsonl').read_bytes().splitlines():
    row=json.loads(line)
    if row['event']=='CELL_ACTIVATED': active.add(row['name'])
    if row['event']=='CELL_CLOSED': active.discard(row['name'])
if active:
    raise ValueError('active window; source/resource changes forbidden')
review_path=root/'c/observer-O-formal-supplement-review.json'
review=E.read(review_path)
if E.sha(review_path)!='5f32eec2648541735205b1c2de713b304eabbc7cd5ee3197d14b1cf8e6ec672e':
    raise ValueError('independent measured-growth supplement changed')
archive=root/'main/before-observer-O-supplement'
archive.mkdir(exist_ok=False)
names=['source-manifest.json','protocol.json','workload-manifest.json','acceptance-matrix.json',
    'budget-plan.json','frozen-input-bindings.json','main/finite-policy.json',
    'main/finite-observer-budget.json','main/observer-budget.json',
    'c/protocol-review.json','c/observer-budget-review.json','c/finite-admission.json']
for name in names:
    target=archive/name
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(root/name,target)
def replace(name,value):
    (root/name).unlink()
    E.save(root/name,value)
old_protocol_sha=E.sha(root/'protocol.json')
observer=E.read(root/'main/finite-observer-budget.json')
observer.update(schema='finite_DO_observer_budget_v2',
    caps_by_seconds={'60':20*E.MIB,'180':39*E.MIB,'600':105*E.MIB},
    observed_peak_bytes_per_second=109366,
    formula='ceil_MiB(ceil_actual_peak_bytes_per_second*(formal_seconds+60)*1.5+1MiB)',
    basis=dict(path=str(review_path),sha256=E.sha(review_path)),
    previous=dict(path=str(archive/'main/finite-observer-budget.json'),
        sha256=E.sha(archive/'main/finite-observer-budget.json')),
    measured_behavior_unchanged='same1s sampling/endpoints/full records; only unused storage-stop threshold changes; prior runs never reached18MiB',
    scope='future exact C-approved D/O windows; no wholesale candidate budget approval')
replace('main/finite-observer-budget.json',observer)
replace('main/observer-budget.json',observer)
policy=E.read(root/'main/finite-policy.json')
policy['observer_budget']=dict(path=str(root/'main/finite-observer-budget.json'),
    sha256=E.sha(root/'main/finite-observer-budget.json'))
policy['resource_supplement']=dict(path=str(review_path),sha256=E.sha(review_path),
    runtime_strategy_changed=False,candidate_fingerprint_unchanged=True)
replace('main/finite-policy.json',policy)
manifest=E.read(root/'source-manifest.json')
for row in manifest['sources']:
    if row['path'] in (str(root/'main/finite-policy.json'),str(root/'main/finite-observer-budget.json')):
        row['sha256']=E.sha(row['path'])
manifest['observer_resource_supplement']=dict(review_sha256=E.sha(review_path),
    previous_source_manifest_sha256=E.sha(archive/'source-manifest.json'),
    no_runtime_source_binary_or_optimization_strategy_changes=True)
replace('source-manifest.json',manifest)
protocol=E.read(root/'protocol.json')
protocol['source_manifest_sha256']=E.sha(root/'source-manifest.json')
protocol['finite']['policy_sha256']=E.sha(root/'main/finite-policy.json')
protocol['finite']['observer_budget_sha256']=E.sha(root/'main/observer-budget.json')
protocol['diagnostics']['budget']=dict(path=str(root/'main/observer-budget.json'),
    sha256=E.sha(root/'main/observer-budget.json'))
protocol['resource_revision']=dict(previous_protocol_sha256=old_protocol_sha,
    review_sha256=E.sha(review_path),window_mutation=False,candidate_changed=False,
    scope='only future individually approved windows; historical source identities retained')
replace('protocol.json',protocol)
for name in ('workload-manifest.json','acceptance-matrix.json'):
    data=E.read(root/name);data['protocol_sha256']=E.sha(root/'protocol.json');replace(name,data)
budget=E.read(root/'budget-plan.json')
budget['observer_growth_review']=dict(path=str(review_path),sha256=E.sha(review_path),
    all_hard_early_audit_finish_memory_volume_limits_unchanged=True)
replace('budget-plan.json',budget)
bindings=E.read(root/'frozen-input-bindings.json')
bindings['files']={name:E.sha(root/name) for name in bindings['files']}
replace('frozen-input-bindings.json',bindings)
E.check_frozen(root)
receipt=dict(schema='observer_resource_binding_v2',services_active_during_update=0,
    source_files=426,candidate_id=policy['candidate_id'],
    candidate_fingerprint=policy['candidate_fingerprint'],
    protocol_sha256=E.sha(root/'protocol.json'),policy_sha256=E.sha(root/'main/finite-policy.json'),
    observer_sha256=E.sha(root/'main/observer-budget.json'),
    frozen_bindings_sha256=E.sha(root/'frozen-input-bindings.json'),
    old_C_approvals_do_not_authorize_new_version=True,formal_entry_pending_exact_C=True)
E.save(archive/'receipt.json',receipt)
print(json.dumps(receipt))
