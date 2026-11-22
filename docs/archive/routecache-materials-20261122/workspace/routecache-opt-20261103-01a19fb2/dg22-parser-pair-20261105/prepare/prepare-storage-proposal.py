"""Read-only exact-byte/ownership validation; write this proposal only."""
from pathlib import Path
import csv
import hashlib
import importlib.util
import io
import json
import sys
import psutil

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
OLD = BASE/'dg22-cache-c30-followup-20261105/storage'
spec = importlib.util.spec_from_file_location('_pair_storage_inventory', BASE/'storage_inventory.py')
inv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inv)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(name, value):
    with (HERE/name).open('x', encoding='utf-8', newline='') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2)+'\n')


def row(path, root):
    path, root = Path(path), Path(root)
    before = path.stat(follow_symlinks=False)
    assert not getattr(before, 'st_file_attributes', 0)&0x400
    assert before.st_nlink == 1, str(path)
    batch = path
    assert path.is_relative_to(root)
    while batch.parent.name != 'batches':
        assert batch != batch.parent, str(path)
        batch = batch.parent
    window_path, close_path = batch/'window.json', batch/'native/closed.json'
    window = json.loads(window_path.read_text('utf-8'))
    closed = json.loads(close_path.read_text('utf-8'))
    assert window.get('state') == 'complete' and window.get('exit_code') == 0
    assert not window.get('failure') and not window.get('owned_children_still_alive')
    assert closed['process_exits']
    identities = []
    for owner in closed['process_exits']:
        assert not owner.get('surviving_owned_pids') and not owner.get('unknown_owned_pids')
        identity = {key: owner[key] for key in ('name', 'pid', 'create_time')}
        try:
            process = psutil.Process(identity['pid'])
            creation = process.create_time()
            assert abs(creation-identity['create_time']) >= .001 or not process.is_running(), identity
            state = {'state': 'pid_reused_original_exited' if abs(creation-identity['create_time']) >= .001 else 'original_exited',
                     'observed_create_time': creation}
        except psutil.NoSuchProcess:
            state = {'state': 'pid_absent_original_exited'}
        identities.append(dict(identity, readonly_process_observation=state))
    allocation, links = inv.allocated_file_bytes(path)
    digest = sha(path)
    after = path.stat(follow_symlinks=False)
    assert (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_nlink) == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_nlink)
    assert links == before.st_nlink == 1
    return {'path': str(path), 'root': str(root), 'logical_bytes': before.st_size,
            'physical_id': [before.st_dev, before.st_ino], 'links': before.st_nlink,
            'mtime_ns': before.st_mtime_ns, 'sha256': digest, 'allocated_bytes': allocation,
            'owner_batch': str(batch), 'owner_window': str(window_path), 'owner_window_sha256': sha(window_path),
            'owner_close': str(close_path), 'owner_close_sha256': sha(close_path),
            'historical_owned_identities': identities, 'atime_ns_before': before.st_atime_ns,
            'ctime_ns_before': before.st_ctime_ns, 'birthtime_ns_before': getattr(before, 'st_birthtime_ns', None)}


def group(name, items, canonical_path):
    assert len({item['sha256'] for item in items}) == 1
    assert len({item['logical_bytes'] for item in items}) == 1
    assert len({tuple(item['physical_id']) for item in items}) == len(items)
    assert len({item['physical_id'][0] for item in items}) == 1
    canonical = next(item for item in items if item['path'] == str(canonical_path))
    targets = [item for item in items if item is not canonical]
    replacements = []
    for item in targets:
        replacements.append({'target': item, 'canonical_path': canonical['path'], 'expected_sha256': canonical['sha256'],
          'original_path_preserved': True, 'content_preserved': True,
          'recovery': {'source': canonical['path'], 'destination_original_path': item['path'],
             'sha256': item['sha256'], 'logical_bytes': item['logical_bytes'], 'mtime_ns': item['mtime_ns'],
             'atime_ns': item['atime_ns_before'], 'birthtime_ns': item['birthtime_ns_before'],
             'operation': 'Verified independent copy at same-parent temp, then atomic exact-path replacement; restore recorded timestamps'}})
    return {'name': name, 'canonical': canonical, 'replacements': replacements,
      'unique_physical_accounting': {'physical_ids_before': len(items), 'physical_ids_after': 1,
       'logical_net_reduction_bytes': sum(item['logical_bytes'] for item in targets),
       'allocated_net_reduction_bytes': sum(item['allocated_bytes'] for item in targets)}}


def main():
    metadata = json.loads((OLD/'large-file-metadata.json').read_text('utf-8'))['rows']
    selected = [r for r in metadata if r['logical_bytes'] == 14552438 and Path(r['path']).name == 'dataset.dat']
    assert len(selected) == 7
    dataset = [row(r['path'], r['root']) for r in selected]
    previous = json.loads((OLD/'hashed-candidates.json').read_text('utf-8'))
    selected = [r for r in previous['rows'] if Path(r['path']).name == 'inputs.json']
    assert len(selected) == 24
    inputs = [row(r['path'], r['root']) for r in selected]
    groups = [group('closed_c1024_dataset_7_entities', dataset,
       BASE.parent/'aiperf-strict5050-c1024-20261103-120039/batches/c1024-l3/mmap/aiperf_mmap_4cb97ea184ac/dataset.dat'),
       group('closed_baseline_input_24_entities', inputs,
       BASE.parent/'aiperf-baseline-l3-c2-4096-20261103-100101/batches/c0002-baseline/artifacts/inputs.json')]
    stock = json.loads((HERE/'initial-resources.json').read_text('utf-8'))
    current = stock['inventory']
    logical = sum(g['unique_physical_accounting']['logical_net_reduction_bytes'] for g in groups)
    allocated = sum(g['unique_physical_accounting']['allocated_net_reduction_bytes'] for g in groups)
    future_binaries = 2*40*1024**2
    metadata_allowance = 4*1024**2
    forecast = (450+3*24+16)*1024**2
    projected = max(current['logical_bytes']-logical, current['allocated_bytes']-allocated)
    plan = {'schema': 'DG22_parser_pair_closed_exact_byte_hardlink_groups_v1',
       'state': 'PREPARED_READONLY_NOT_EXECUTED', 'at_utc': inv.utc(), 'groups': groups,
       'exact_target_count': sum(len(g['replacements']) for g in groups),
       'exact_targets': [r['target']['path'] for g in groups for r in g['replacements']],
       'inventory_snapshot': str(HERE/'initial-resources.json'), 'inventory_snapshot_sha256': sha(HERE/'initial-resources.json'),
       'unique_physical_accounting': {'physical_ids_before': 31, 'physical_ids_after': 2,
          'logical_net_reduction_bytes': logical, 'allocated_net_reduction_bytes': allocated,
          'current_gate_bytes': current['gate_bytes'], 'four_arm_forecast_bytes': forecast,
          'planned_two_gateway_exes_allowance_bytes': future_binaries,
          'review_artifact_growth_allowance_bytes': metadata_allowance,
          'projected_gate_after_dedup_bytes': projected,
          'projected_gate_plus_native_plus_binaries_metadata_bytes': projected+forecast+future_binaries+metadata_allowance,
          'strict_early_limit_bytes': 24*1024**3,
          'predicted_strict_headroom_after_native_binaries_metadata_bytes': 24*1024**3-projected-forecast-future_binaries-metadata_allowance-1,
          'build_temp_cache_growth_included': False,
          'build_growth_status': 'BLOCKED_PENDING_INDEPENDENT_MEASURED_OR_HARD_BOUNDED_BUILD_ADMISSION; no builds performed'},
       'temporary_cost': {'new_archive_payload_bytes': 0, 'hardlink_new_payload_allocation_bytes': 0,
           'metadata_allowance_bytes': metadata_allowance,
           'recovery_independent_copy_peak_bytes': max(g['canonical']['allocated_bytes'] for g in groups),
           'build_scratch_or_cache_forecast_not_yet_admitted': True},
       'ownership': {'all_owner_windows_complete': True, 'all_owner_native_close_receipts_hashed': True,
           'all_exact_historical_PID_creation_checks_not_alive': True,
           'no_live_service_actions': True, 'historical_content_or_identity_mutations_so_far': 0},
       'required_before_execution': ['User authorization for these exact29 NEW targets; prior exact21 authorization does not cover this list.',
          'Root dispatch lock; refresh closure/PID+creation, current SHA/size/fileID/linkcount and same-volume checks under canonical no-write and target exclusive precheck/no-write handles.',
          'Only same-parent temporary hardlink plus atomic exact-path replacement, verified per target and journaled; no recursive deletion/move and no source/source-code/service/ledger modifications.',
          'All original paths remain counted. All content/SHA stay identical. No new archive payload and no relocation outside inventory.',
          'Fresh complete same-roots storage_inventory after dedup; actual resource admission uses only fresh snapshot and all new build growth.',
          'No production builds until independent build TEMP/cache growth accounting/admission is resolved.'],
       'restore_semantics': 'Restore an independent byte-identical file at each original path from its canonical, via verified same-parent temp plus atomic replacement, restoring recorded timestamps. Previous NTFS fileID cannot be recreated. Before any future writer, restore independent copies; never write shared canonical or aliases.',
       'not_executed': True}
    assert plan['exact_target_count'] == 29
    save('storage-proposal.json', plan)
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(['group', 'target_exact_path', 'canonical_exact_path', 'sha256', 'logical_bytes', 'allocated_bytes', 'old_volume_id', 'old_file_id', 'old_link_count', 'original_mtime_ns', 'owner_window_exact_path', 'owner_window_sha256', 'owner_close_exact_path', 'owner_close_sha256'])
    for g in groups:
        for replacement in g['replacements']:
            item = replacement['target']
            writer.writerow([g['name'], item['path'], g['canonical']['path'], item['sha256'], item['logical_bytes'], item['allocated_bytes'], *item['physical_id'], item['links'], item['mtime_ns'], item['owner_window'], item['owner_window_sha256'], item['owner_close'], item['owner_close_sha256']])
    with (HERE/'storage-recovery-map.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        stream.write(output.getvalue())
    print(json.dumps({'proposal': str(HERE/'storage-proposal.json'), 'targets': plan['exact_target_count'],
         'groups': [{**g['unique_physical_accounting'], 'sha256': g['canonical']['sha256']} for g in groups],
         'aggregate': plan['unique_physical_accounting']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
