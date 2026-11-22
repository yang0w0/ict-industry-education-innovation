"""Build a review manifest from measured counters. Does not archive or reclaim."""
from pathlib import Path
from datetime import datetime, timezone
import csv
import json
import hashlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MIB = 1024 * 1024


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(name, data):
    (HERE / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    source = HERE / 'historical/gzip-candidates.json'
    counters = read(source)
    capacity = read(HERE / 'capacity/capacity.json')
    stock = read(ROOT / 'c32-online-epochs-abba-20261106/final-resource/stock-current.json')
    rows = sorted([r for r in counters['files'] if r['eligible'] and r['streaming_roundtrip_passed']], key=lambda r: -r['net_safe_bytes'])
    assert not counters['errors']
    assert all(r['hardlink_count'] == 1 and r['source_identity_unchanged'] for r in rows)
    assert len({(r['volume_serial'], r['file_index']) for r in rows}) == len(rows)
    gate = stock['gate_bytes']
    limit = 24 * 1024**3
    # This overcounts the entire prior ABBA deliverable, already largely included
    # in the old stock, instead of silently assuming all post-scan writes are 0.
    audit_allowance = 32 * MIB
    mapping_allowance = MIB
    base_need = gate + capacity['proposed_group_forecast_bytes'] + audit_allowance + mapping_allowance - limit
    selected = []
    for row in rows:
        selected.append(row)
        transient = max(r['compressed_allocated_upper_bytes'] for r in selected)
        if sum(r['net_safe_bytes'] for r in selected) >= base_need:
            break
    else:
        raise RuntimeError('Measured file pool insufficient; no cleanup performed')
    # Historical archiving finishes BEFORE the ABBA. Its temporary bytes belong
    # to a separate preparation peak, not concurrent ABBA growth. The inherited
    #49,167,026-byte ABBA archive reserve remains included in the group forecast.
    previous_net = sum(r['net_safe_bytes'] for r in rows[:len(selected)-1])
    assert previous_net < base_need, 'Cannot claim minimality without a stronger combination proof'
    archive_root = ROOT / 'evidence-archives/online-epochs-space-v1'
    files = []
    for index, row in enumerate(selected, 1):
        label = 'baseline' if 'aiperf-baseline-' in row['path'] else 'openloop'
        archive = archive_root / f'{index:02}-{label}-{row["source_sha256"][:12]}-{Path(row["path"]).name}.gz'
        assert not archive.exists()
        files.append(dict(rank=index, source=row['path'], source_bytes=row['size'], source_sha256=row['source_sha256'],
            original_allocated_bytes=row['allocated_bytes'], hardlink_count=row['hardlink_count'],
            volume_serial=row['volume_serial'], file_index=row['file_index'], mtime_ns=row['mtime_ns'],
            archive=str(archive), archive_bytes=row['compressed_bytes'], archive_sha256=row['compressed_sha256'],
            archive_allocated_upper_bytes=row['compressed_allocated_upper_bytes'], net_logical_bytes=row['net_logical_bytes'],
            net_allocated_bytes=row['net_allocated_bytes'], net_safe_bytes=row['net_safe_bytes'],
            referenced_by=row['reference_ids'], historical_window=row['window'], manifest_identity=row['existing_manifest_identity'],
            current_use='Point-in-time process open-files snapshot and before/after exclusive share0 read probes found no open owner; recheck at execution',
            suggestion='PROPOSED_ONLY: sequential exact-byte gzip archive + full verification + separately approved original replacement',
            restore='Offline exclusive create at exact source path; stream-decompress archive; check full original length/SHA; never overwrite existing path',
            risk='Legacy plain-path readers/old manifest verification require exact-path restore; failed attempts stay failed; no runtime dependency substitution',
            streaming_roundtrip_passed=True))
    # Schedule the smallest output first. After its replacement, later compressed
    # outputs are covered by cumulative savings; retain both exact peak and a
    # simpler max-single-archive figure as an offline preparation bound.
    execution = sorted(files, key=lambda r: r['archive_allocated_upper_bytes'])
    logical_delta = allocated_delta = 0
    peak_logical = peak_allocated = 0
    steps = []
    for order, row in enumerate(execution, 1):
        peak_logical = max(peak_logical, logical_delta + row['archive_bytes'])
        peak_allocated = max(peak_allocated, allocated_delta + row['archive_allocated_upper_bytes'])
        steps.append(dict(order=order, rank=row['rank'], source=row['source'], archive=row['archive'],
                          above_start_logical_before_original_replacement=logical_delta+row['archive_bytes'],
                          above_start_allocated_before_original_replacement=allocated_delta+row['archive_allocated_upper_bytes']))
        logical_delta -= row['net_logical_bytes']
        allocated_delta -= row['net_allocated_bytes']
    net = sum(r['net_safe_bytes'] for r in files)
    projection = dict(schema='reference_stock_conditional_capacity_projection_v1',
        reference_stock_bytes=gate, reference_stock_sha256=sha(ROOT / 'c32-online-epochs-abba-20261106/final-resource/stock-current.json'),
        reference_is_current_reinventory=False, limit_bytes=limit, original_gap_bytes=2469958467,
        four_arm_growth_and_current_archive_transient_bytes=capacity['proposed_group_forecast_bytes'],
        added_vs_previous_group_forecast_bytes=capacity['proposed_group_forecast_bytes']-2418003526,
        known_post_snapshot_audit_allowance_bytes=audit_allowance, new_archive_mapping_and_receipt_allowance_bytes=mapping_allowance,
        max_historical_archive_transient_reserve_bytes=transient,
        historical_transient_is_concurrent_with_ABBA=False,
        required_safe_savings_bytes=base_need,
        selected_files=len(files), selected_source_bytes=sum(r['source_bytes'] for r in files),
        measured_archive_bytes=sum(r['archive_bytes'] for r in files),
        measured_archive_allocated_upper_bytes=sum(r['archive_allocated_upper_bytes'] for r in files),
        conservative_safe_net_file_savings_bytes=net, net_after_mapping_allowance_bytes=net-mapping_allowance,
        projected_gate_with_all_reserves_bytes=gate+capacity['proposed_group_forecast_bytes']+audit_allowance+mapping_allowance-net,
        projected_margin_bytes=net-base_need,
        minimality=dict(within='inspected eligible single-link plain JSONL/log pool in three priority roots; cache not selected',
                        previous_file_count=len(files)-1, largest_possible_previous_net_bytes=previous_net,
                        base_requirement_bytes=base_need,
                        previous_count_insufficient=True,
                        no_claim_global_optimality_across_other_roots=True),
        exact_sequential_archive_peak_above_start_logical_bytes=peak_logical,
        exact_sequential_archive_peak_above_start_allocated_bytes=peak_allocated,
        conservative_preparation_gate_peak_bytes=gate+audit_allowance+mapping_allowance+max(peak_logical,peak_allocated),
        existing_aggregate_hard_limit_bytes=32*1024**3,
        archive_preparation_gate_note='Offline preparation is not a load admission; original24GiB early gate is unchanged and remains failed until actual verified reclaim/reinventory.',
        unknowns=['other chats/external writes since reference stock are not bounded by this plan; fresh full retained inventory required AFTER approved processing',
                  'existing whole-arm585917669-byte forecast and64MiB uncertainty reserve are planning estimates, not hard bounds',
                  'planned bounded reporter and4G runner bindings must be implemented/checked before admission; changed serialization requires reforecast'],
        actual_reclaimed_bytes=0, performance='NOT_RUN', new_reservation_seconds=0, new_charge_seconds=0)
    assert projection['projected_margin_bytes'] >= 0
    save('file-plan.json', dict(schema='exact_file_proposal_not_authorization_v1', created_at_utc=datetime.now(timezone.utc).isoformat(),
         counter_input_sha256=sha(source), recipe=counters['recipe'], files=files, execution_order=steps,
         total_safe_net_bytes=net, current_authorized_reclaim_bytes=0, cache_deletion_selected=False,
         gzip_targets_inside_existing_inventory_root=True))
    save('restore-map.json', dict(schema='proposed_exact_byte_restore_mapping_v1', status='NOT_EXECUTED_NOT_AUTHORIZED',
        policy='Retain gzip permanently inside scanned root and mapping/checksums. Restore only offline, exclusive original-path create, verified SHA/length, no overwrite.',
        entries=[dict(source=r['source'], source_bytes=r['source_bytes'], source_sha256=r['source_sha256'], archive=r['archive'],
                      archive_bytes=r['archive_bytes'], archive_sha256=r['archive_sha256'], original_mtime_ns=r['mtime_ns']) for r in files]))
    save('capacity-projection.json', projection)
    with (HERE / 'file-plan.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        keys=['rank','source','source_bytes','source_sha256','original_allocated_bytes','hardlink_count','archive','archive_bytes','archive_sha256',
              'archive_allocated_upper_bytes','net_safe_bytes','current_use','suggestion','restore','risk']
        writer=csv.DictWriter(stream,fieldnames=keys,extrasaction='ignore');writer.writeheader();writer.writerows(files)
    print(json.dumps({k:projection[k] for k in ['selected_files','required_safe_savings_bytes','conservative_safe_net_file_savings_bytes','projected_margin_bytes']}))


if __name__ == '__main__':
    main()
