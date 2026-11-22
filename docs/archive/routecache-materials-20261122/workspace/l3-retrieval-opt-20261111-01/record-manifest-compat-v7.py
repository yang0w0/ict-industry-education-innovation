"""Record a metadata-only validator adapter before any evaluation HTTP."""
import datetime as dt
import json
import harness as h

old_path=h.OUT/'fresh-v7-audit/audit-manifest-before-validator-adapter.json'
new_path=h.OUT/'fresh-v7/audit-manifest.json'
old=json.loads(old_path.read_text(encoding='utf-8'));new=json.loads(new_path.read_text(encoding='utf-8'))
assert h.sha(old_path)=='16a8f25c645c1c7eb61f118b6f94260fa9c20783304d3e2ee5468f28d5239101'
assert h.sha(new_path)=='d830da817740ae57022042d1db281916f05b8ee0651b2d2cf013798d2f2585a7'
assert {key:value for key,value in new.items() if key!='checks'}==old
assert new['checks']
for item in new['checks']:
    from pathlib import Path
    filename=Path(item['file']);assert h.sha(filename)==item['sha256']
    receipt=json.loads(filename.read_text(encoding='utf-8'))
    for dotted,wanted in item['expected'].items():
        actual=receipt
        for key in dotted.split('.'):actual=actual[key]
        assert type(actual) is type(wanted) and actual==wanted,dotted
for name,digest in new['reserved_author_files_sha256'].items():assert h.sha(h.OUT/'fresh-v7'/name)==digest
assert h.sha(h.OUT/'epoch-v7/SOURCE-FROZEN.json')==new['source_freeze_sha256']
assert h.sha(h.OUT/'epoch-v7/PARAMETERS-LOCK.json')==new['parameters_lock_sha256']
assert not (h.OUT/'epoch-v7/EVALUATION-INPUT-LOCK.json').exists()
assert not (h.OUT/'final-v7-settings-frozen.json').exists()
assert not (h.OUT/'epoch-v7/final-measurement-phases.json').exists()
failed_awake=h.OUT/'epoch-v7/awake-final-preflight-schema-failed.json'
awake=json.loads(failed_awake.read_text(encoding='utf-8'));assert awake['exit_code']==1 and awake['released']
value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),HTTP_requests_started=0,business_cases_started=0,
    original_manifest_file=str(old_path),original_manifest_sha256=h.sha(old_path),
    compatible_manifest_file=str(new_path),compatible_manifest_sha256=h.sha(new_path),
    failed_awake_file=str(failed_awake),failed_awake_sha256=h.sha(failed_awake),
    exact_change='Only append validator checks list referencing unchanged receipt and191 real typed expected fields; preserve all original fields.',
    source_parameters_author_data_receipts_unchanged=True,query_contents_parsed_by_optimizer=0,
    failure='Hash-only sealer required checks, producer provided expected_checks/flags. No EVAL/settings freeze or HTTP case existed; measure child failed on missing EVAL lock before any request.')
with (h.OUT/'epoch-v7/TOOLING-AUDIT-MANIFEST-COMPATIBILITY.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
print(json.dumps(dict(metadata_compatibility_verified=True,HTTP_requests_started=0,author_files_unchanged=True)))
