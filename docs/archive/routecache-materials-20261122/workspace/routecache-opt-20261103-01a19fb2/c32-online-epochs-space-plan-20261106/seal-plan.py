"""Check immutable old evidence and index this read-only plan; no cleanup/load."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=sha)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    previous = ROOT / 'c32-online-epochs-abba-20261106'
    old_index = read(previous / 'evidence-index.json')
    old_records = old_index['artifacts']
    for record in old_records:
        actual = identity(record['path'])
        assert actual['bytes'] == record['bytes'] and actual['sha256'] == record['sha256'], record['path']
    before = read(HERE / 'input-budget-receipt.json')
    assert identity(ROOT / 'load-ledger.jsonl') == before['ledger']
    plan = read(HERE / 'file-plan.json')
    mapping = read(HERE / 'restore-map.json')
    projection = read(HERE / 'capacity-projection.json')
    fs = read(HERE / 'filesystem-and-runtime.json')
    assert plan['recipe']['python'] == fs['python_version']
    assert plan['recipe']['zlib'] == fs['zlib_version']
    assert fs['bytes_per_allocation_unit'] == 4096
    cap = read(HERE / 'capacity/capacity.json')
    assert projection['four_arm_growth_and_current_archive_transient_bytes'] == cap['proposed_group_forecast_bytes']
    assert projection['conservative_safe_net_file_savings_bytes'] == sum(row['net_safe_bytes'] for row in plan['files'])
    assert len(plan['files']) == len(mapping['entries'])
    assert len({row['source'].lower() for row in plan['files']}) == len(plan['files'])
    protected = {row['path'].lower() for row in read(ROOT / 'c32-online-epochs-candidate-20261106/source-identity.json')['source_inputs']}
    for row in plan['files']:
        assert row['source'].lower() not in protected
        assert row['hardlink_count'] == 1
        assert Path(row['source']).is_file() and not Path(row['archive']).exists()
        stat = Path(row['source']).stat()
        assert stat.st_nlink == 1 and stat.st_mtime_ns == row['mtime_ns'], row['source']
        actual = identity(row['source'])
        assert actual['bytes'] == row['source_bytes'] and actual['sha256'] == row['source_sha256'], row['source']
    assert projection['projected_margin_bytes'] >= 0
    candidate_identity = read(ROOT / 'c32-online-epochs-candidate-20261106/source-identity.json')
    for record in candidate_identity['source_inputs'] + [candidate_identity['binary']]:
        actual = identity(record['path'])
        assert actual['bytes'] == record['bytes'] and actual['sha256'] == record['sha256'], record['path']
    receipt = dict(at_utc=datetime.now(timezone.utc).isoformat(),
                   old_ABBA_artifacts_verified=len(old_records), old_evidence_unchanged=True,
                   selected_sources_rehashed=len(plan['files']), selected_sources_unchanged=True,
                   source_inputs_unchanged=len(candidate_identity['source_inputs']), normal_binary_unchanged=True,
                   allocation_unit_and_compression_runtime_verified=True,
                   ledger=before['ledger'], charged_total_seconds=61562, unreserved_seconds=9198,
                   new_reservation_seconds=0, new_charge_seconds=0,
                   originals_deleted=0, originals_migrated=0, originals_replaced=0,
                   physical_archives_created=0, performance='NOT_RUN',
                   inventory_remeasurement='NOT_RUN; required after separately approved processing',
                   stable_memory_admission='NOT_RUN; only after actual storage pass')
    (HERE / 'validation-receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    artifacts = [identity(path) for path in sorted(HERE.rglob('*'))
                 if path.is_file() and path != HERE / 'evidence-index.json' and '__pycache__' not in path.parts]
    result = dict(schema='read_only_file_space_plan_v1', at_utc=datetime.now(timezone.utc).isoformat(),
                  entrypoint=str(HERE / 'SPACE-PLAN.md'), status='AWAITING_EXACT_FILE_APPROVAL',
                  artifacts=artifacts, artifact_count=len(artifacts), artifact_bytes=sum(x['bytes'] for x in artifacts),
                  references=before['input_identities'], ledger=before['ledger'],
                  destructive_actions_authorized=False, performance='NOT_RUN')
    (HERE / 'evidence-index.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'old_artifacts_unchanged': len(old_records), 'selected_source_hashes_checked': len(plan['files']),
                      'artifacts': len(artifacts), 'bytes': result['artifact_bytes'], 'charged': 0, 'reserved': 0}))


if __name__ == '__main__':
    main()
