"""Seal reviewed drain changes and exact partial evidence; never adopt a profile."""
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
import psutil
import benchlib as b

r=b.ROOT
read=b.a.read;sha=b.a.sha
b.require_no_parallel_jobs()
assert read(r/'performance-window.json')['state']=='RELEASED'
source=r/'development-drain-v12/fixture-reset-race-02/source'
fixed=read(source.parent/'RESULT.json')
native_root=r/'development-drain-v12/native-signal-candidate-01'
native=read(native_root/'RESULT.json')
race_root=r/'development-drain-v12/final-race-signal-01'
race=read(race_root/'RESULT.json')
old_root=r/'development-drain-v12/legacy-signal-baseline-01'
old=read(old_root/'RESULT.json')
assert fixed['exit_code']==native['exit_code']==0 and old['exit_code']==race['exit_code']==1
failed=[e['Test'] for e in race['events'] if e.get('Test') and e['Action']=='fail']
assert failed==['TestSemanticProfileIdentityResetAndCancellation']
assert any(e.get('Test')==failed[0] and e['Action']=='pass' for e in fixed['events'])
assert 'WARNING: DATA RACE' not in (race_root/'native.jsonl').read_text(encoding='utf-8')
mapping=fixed['source_sha256'];original_native=native['source_sha256']
assert race['source_sha256']==original_native
assert set(mapping)==set(original_native)
assert {n for n,h in mapping.items() if original_native[n]!=h}=={'internal/cache/semantic_profile_identity_v2_test.go'}
assert all(sha(source/n)==h for n,h in mapping.items())
parent=read(r/'qualified/v11-combined-functional/QUALIFIED.json')['source_sha256']
allowed={'internal/cache/orchestrator.go','internal/cache/semantic.go','internal/cache/semantic_profile_priority.go','internal/cache/semantic_profile_identity_v2_test.go','internal/cache/semantic_drain_test.go','cmd/gateway/main.go','cmd/gateway/semantic_shutdown_drain.go','cmd/gateway/semantic_shutdown_drain_test.go','cmd/gateway/semantic_shutdown_drain_e2e_test.go','cmd/gateway/semantic_shutdown_drain_e2e_unix_test.go','cmd/gateway/semantic_shutdown_drain_e2e_windows_test.go','docs/interfaces/cache.md','docs/interfaces/gateway.md'}
changed={n for n,h in mapping.items() if parent.get(n)!=h}
assert changed==allowed and set(parent)<=set(mapping)
cases=[];binary=None;binary_hash=None
for path in native_root.glob('artifacts/*/receipt.json'):
    case=read(path);identity=case['gateway_identity']
    assert case['passed'] and case['helper_reaped'] and not case['forced_cleanup']
    assert case['dependency_active_after_reap']==0 and not psutil.pid_exists(case['pid'])
    assert identity['same_source_build'] and identity['provided_production_equals_current']
    assert not identity['child_gateway_race']
    if binary is None:binary=Path(identity['path']);binary_hash=identity['sha256']
    assert identity['sha256']==binary_hash and sha(Path(identity['path']))==binary_hash
    cases.append(dict(case=case['case'],pid=case['pid'],exit_code=case['exit_code'],unique_puts=case['unique_puts'],put_points=case['put_points'],receipt_sha256=sha(path)))
assert {c['case'] for c in cases}=={'success','embedding503','put503','total_budget_timeout'}
assert next(c for c in cases if c['case']=='success')['unique_puts']==12
assert binary_hash=='d05564b1e59aecfb18ee092b2a735d7c5897767816e6ca5d6efeb563a885e996'
baseline_binary=old_root/'artifacts/TestGatewaySemanticShutdownDrainsBacklogOnSignal/gateway.exe'
assert sha(baseline_binary)=='0f3556c2c24f1bcafff311b8a7f4971e8dd419fa230cde2e4acde09fa49ebeaa'
out=r/'handoff/v12-drain';out.mkdir(exist_ok=False)
with zipfile.ZipFile(out/'source.zip','x',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
    for n in sorted(mapping):z.write(source/n,n)
b.save(out/'FILES-SHA256.json',mapping)
with zipfile.ZipFile(out/'source-delta.zip','x',zipfile.ZIP_DEFLATED) as z:
    for n in sorted(changed):z.write(source/n,n)
patch=[]
with zipfile.ZipFile(r/'qualified/v11-combined-functional/tested-source.zip') as z:
    for n in sorted(changed):
        before=z.read(n).decode('utf-8').splitlines(keepends=True) if n in parent else []
        after=(source/n).read_bytes().decode('utf-8').splitlines(keepends=True)
        patch.extend(difflib.unified_diff(before,after,fromfile='a/'+n if n in parent else '/dev/null',tofile='b/'+n))
(out/'changes-exact.patch').write_bytes(''.join(patch).encode('utf-8'))
shutil.copy2(binary,out/'gateway.exe')
receipt=dict(status='PRIVATE_DRAIN_TARGETED_NATIVE4_AND_SPLIT_RACE_PASS_FINAL_FULL_GO_INTEGRATION_PENDING',
    source_files=len(mapping),source_zip_sha256=sha(out/'source.zip'),source_map_sha256=sha(out/'FILES-SHA256.json'),source_delta_zip_sha256=sha(out/'source-delta.zip'),patch_sha256=sha(out/'changes-exact.patch'),binary_sha256=binary_hash,
    parent_source_zip_sha256='19aa363e39ae6f3fe3fc8e27f64799022147b7590a0979b9d2974776810680b4',
    changes={n:dict(before=parent.get(n),after=mapping[n]) for n in sorted(changed)},
    native_source_equals_final_production=True,native_test_only_delta=['internal/cache/semantic_profile_identity_v2_test.go'],
    baseline=dict(binary_sha256=sha(baseline_binary),exit_code=old['exit_code'],actual_pending_after_join=9,receipt_sha256=sha(old_root/'RESULT.json')),
    native=dict(receipt_sha256=sha(native_root/'RESULT.json'),cases=cases,child_gateway_race=False,dependencies='Controlled HTTP embeddings/vector store; real gateway/Windows signal, not real Qdrant durability/model performance'),
    race=dict(original_exit_code=1,original_receipt_sha256=sha(race_root/'RESULT.json'),only_failed_test=failed[0],fixture_only_fix_receipt_sha256=sha(source.parent/'RESULT.json'),fixture_only_fix_exit_code=0,redis='SKIP:127.0.0.1:6379 unavailable; optional Redis not validated',production_identical_between_runs=True),
    limits=['Active v11 remains unchanged. No default/eviction/memo profile adoption.','Full Go/vet/structure and final composed integration remain pending; preserve original race failure and Redis skip.','Role syntax Mock03 belongs to routing owner, not included here. No generic heldout or performance/40-30 acceptance claim.'])
b.save(out/'EXPORT.json',receipt)
q=r/'qualified/v12-drain-private';q.mkdir(exist_ok=False)
shutil.copy2(out/'source.zip',q/'tested-source.zip');shutil.copy2(binary,q/'gateway.exe')
b.save(q/'QUALIFIED.json',dict(source_sha256=mapping,source_zip_sha256=receipt['source_zip_sha256'],binary_sha256=binary_hash,status=receipt['status'],component_export=str(out/'EXPORT.json'),component_export_sha256=sha(out/'EXPORT.json')))
print(json.dumps({k:v for k,v in receipt.items() if k in {'status','source_files','source_zip_sha256','source_map_sha256','binary_sha256'}},ensure_ascii=True))
