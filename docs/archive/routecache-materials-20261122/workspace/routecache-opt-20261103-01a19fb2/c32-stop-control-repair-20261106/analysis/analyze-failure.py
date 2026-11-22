"""Read-only audit of preserved poll8 evidence; does not import/run a collector."""
from pathlib import Path
import hashlib
import json
import os

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
OLD = BASE / 'c32-online-execution-v5-20261106'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def identity(path):
    raw = path.read_bytes()
    return dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def write(name, value):
    with (HERE / name).open('x', encoding='utf-8') as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())


def main():
    report = read(OLD / 'final/own-retry-exhaustion.json')
    history_path = OLD / 'qdrant-check/own-inventory.jsonl'
    assert identity(history_path) == report['source']
    rows = [json.loads(line) for line in history_path.read_text(encoding='utf8').splitlines()]
    raw = [(index, row) for index, row in enumerate(rows, 1)
           if row.get('poll') == 8 and row.get('event') == 'scan']
    assert len(raw) == 3
    assert [row for _, row in raw] == report['attempts']
    assert report['actual_failure'] == "LiveInventoryFailure('live_inventory_attempt_budget')"
    policy = rows[0]
    assert (policy['max_attempts'], policy['max_elapsed_seconds'], policy['max_history_bytes']) == (3, 45, 8388608)
    binding = read(OLD / 'inventory-binding.json')
    for item in binding['artifacts']:
        assert identity(Path(item['path'])) == item
    cap = 256 * 1024**2
    attempts = []
    for (line, entry), expected in zip(raw, [254537608, 278765616, 269529416]):
        snapshot = entry['original_inventory']
        assert snapshot['complete'] is False
        assert all(snapshot[field] is None for field in ('logical_bytes', 'allocated_bytes', 'gate_bytes'))
        assert snapshot['partial_allocated_bytes'] == expected
        event_records = []
        for error in snapshot['errors']:
            assert error['anchors_stable'] is True and error['anchor_errors'] == []
            assert error['current_parents_errors'] == []
            target = Path(error['path'])
            assert target.is_relative_to(Path(error['active_scope_root']))
            assert error['os_error'] is None
            witnesses = [error.get(key) for key in ('old_witness', 'new_witness')]
            for witness in filter(None, witnesses):
                assert witness['reparse'] is False
                assert witness['metadata_source'] == 'same_bulk_directory_record'
                assert witness['same_handle_verified'] is False
                assert witness['directory_handle_verified'] is True
            event_records.append(dict(path=error['path'], cause=error['cause'],
                old_identity=error['old_witness']['identity'] if error['old_witness'] else None,
                new_identity=error['new_witness']['identity'] if error['new_witness'] else None,
                stable_anchors=True, stable_parent_evidence=True,
                scanner_default_classification=error['classification'],
                collector_qualified='INFERRED_FROM_BOUND_CODE_AND_ATTEMPT_BUDGET_TERMINAL_REASON'))
        attempts.append(dict(attempt=entry['attempt'], raw_history_line=line,
            elapsed_seconds_at_scan_record=entry['elapsed_seconds'], scan_seconds=snapshot['scan_seconds'],
            finished_at_utc=snapshot['finished_at_utc'], complete=False,
            full_fields=dict(logical_bytes=None, allocated_bytes=None, gate_bytes=None),
            partial_allocated_bytes=expected, numerical_delta_from_256MiB=expected-cap,
            simultaneous_complete_capacity='UNKNOWN', events=event_records))
    assert [event['cause'] for event in attempts[0]['events']] == ['entry_added']
    assert [event['cause'] for event in attempts[1]['events']] == ['entry_disappeared', 'entry_added']
    rotation = attempts[2]['events']
    assert [event['cause'] for event in rotation] == ['directory_disappeared', 'directory_added']
    assert rotation[0]['old_identity'] == rotation[1]['new_identity']
    assert rotation[1]['path'] == rotation[0]['path'] + '.deleted'
    budget_path = OLD / 'final/budget-final.json'
    budget = read(budget_path)
    ledger = BASE / 'load-ledger.jsonl'
    assert identity(ledger) == budget['final_ledger']
    assert (budget['charged_after_seconds'], budget['unreserved_seconds'],
            budget['protected_seconds'], budget['C64_reserved_seconds']) == (64912, 5848, 14640, 1000)
    ledger_rows = [json.loads(line) for line in ledger.read_text(encoding='utf8').splitlines() if line.strip()]
    assert ledger_rows[-1]['charged_total_seconds'] == 64912
    source_paths = [OLD / 'RESULT.md', OLD / 'diagnostic.py', OLD / 'final/own-retry-exhaustion.json',
        history_path, budget_path, ledger, BASE / 'live_inventory_retry_v3.py',
        BASE / 'live_inventory_retry_v5.py', OLD / 'inventory-binding.json']
    result = dict(schema='readonly_poll8_feasibility_audit_v1',
        evidence_verification='PASS', decision='NO_GO', attempts=attempts,
        retry_reason=dict(recorded=report['actual_failure'], category='ATTEMPT_EXHAUSTION',
            time_exhaustion=False, latest_scan_record_elapsed_seconds=1.125,
            actual_raise_timestamp=report['actual_raise_timestamp'],
            qualification_scope='Bound v3 collect calls v5 _retryable for every invalid attempt before terminal attempt_budget; no live path revalidation is claimed.'),
        capacity=dict(cap_bytes=cap, terminal_reserve_bytes=1024**2,
            all_three_failed_full_fields_null=True, numerical_exceeding_attempts=[2, 3],
            active_run_complete_capacity='UNKNOWN', actual_simultaneous_exceedance='UNKNOWN',
            complete_file_manifest_at_failed_instant='UNAVAILABLE_NOT_RECONSTRUCTED',
            directory_rotation_proves_file_double_count=False,
            earlier_or_cleanup_complete_samples_repair_failure=False,
            sampled_high_water_is_current_or_continuous_peak_upper_bound=False),
        bounded_interval_candidate=dict(status='UNVERIFIED_NOT_IMPLEMENTED',
            selected_interval_seconds=None, independent_benefit_evidence='NONE',
            independent_capacity_evidence='NONE', reason='A delay changes sampling phase but guarantees neither a coherent full scan under continuous changes nor <=256MiB active capacity. No interval is selected from this failed trajectory.',
            immutable_limits=dict(max_attempts=3, common_seconds=45, history_cap_bytes=8388608),
            proposed_real_run=False),
        blockers=[dict(id='ACTIVE_SAMPLING', status='UNRESOLVED', evidence='Three qualified lifecycle invalidations, no complete poll8 snapshot.',
                required='Independent evidence of a full fresh errors=[] inventory while the frozen workload remains active, within unchanged 3/45/8MiB limits.'),
            dict(id='CAPACITY', status='UNKNOWN_UNRESOLVED', evidence='Partial contributions numerically exceed256MiB twice; no simultaneous complete sample.',
                required='A valid active-run complete data/report capacity acceptance including reserve and all retained evidence; no substitution by quiet/closed samples.'),
            dict(id='CONTROL_PATCH_SCOPE', status='CONTROL_ONLY', evidence='Stop control does not change scanner consistency, retry count or byte accounting.',
                required='Do not treat targeted fake-runtime tests as real sampling or capacity acceptance.')],
        next_real_diagnostic_conditions='NOT_PROPOSED_NO_JOINT_VERIFIED_ROUTE',
        recommendation='Close out using already validated versions; leave online_epochs performance and the real collector acceptance unverified. No additional collector expansion or real experiment.',
        budget=dict(charged_seconds=64912, unreserved_seconds=5848, protected_seconds=14640,
            C64_reserved_seconds=1000, new_charge_seconds=0, new_reservation_seconds=0,
            ledger_identity_unchanged=True, ledger=identity(ledger)),
        source_identities=[identity(path) for path in source_paths],
        verified_bound_production_artifacts=len(binding['artifacts']),
        no_service_or_inventory_run=True)
    write('retry-capacity-audit.json', json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    write('RETRY-CAPACITY.md', '''# NO_GO: bounded offline feasibility audit

The three poll8 scans are preserved exactly at raw own-inventory.jsonl lines19/20/21. All five errors are inside the single owned Qdrant scope with positive coherent directory records, stable root/ancestor facts and no recorded parent/permission/reparse error. Scanner facts remain default-deny; acceptance by the existing collector is inferred from the bound v3 control flow and the final `live_inventory_attempt_budget` reason, rather than from a retrospective live-filesystem revalidation.

| Attempt | Managed change | Scan seconds | Recorded cumulative seconds | Partial allocated bytes | Full logical/allocated/gate |
|---|---|---:|---:|---:|---|
| 1 | OPTIONS temporary file added | 0.187 | 0.203 | 254537608 | null/null/null |
| 2 | OPTIONS old file disappears, new file appears | 0.297 | 0.594 | 278765616 | null/null/null |
| 3 | UUID directory disappears and same physical ID appears at UUID.deleted | 0.328 | 1.125 | 269529416 | null/null/null |

This was three-attempt exhaustion, not45-second exhaustion. The last recorded cumulative elapsed time is1.125 seconds; the exact exception-raise timestamp was not separately recorded and remains unknown. All original snapshots and timeline records remain unchanged.

The256MiB cap is268435456 bytes. Attempts2/3 numerically exceed it by10330160/1093960 bytes, respectively. The non-atomic partial sums do not establish a simultaneous complete stock, a current complete total, or a continuous peak upper bound. Actual simultaneous exceedance and full active-run capacity compliance are both UNKNOWN. No per-file allocation manifest at those instants can be reconstructed. Same-ID directory rotation establishes a directory lifecycle event; it does not establish duplicate counting of contained files. Earlier complete samples and post-stop inventories cannot offset the failed observations.

The bound inherited retry loop records each entire error snapshot and null full counters, qualifies every mixed error, checks clock/anchors, and fails after attempt3. A pre-fixed bounded delay could alter sampling phase under the same3-attempt/45-second/8MiB limits. This trace supplies no independent benefit evidence, and waiting supplies no capacity proof. No numeric delay is selected, implemented or tuned from this failed trajectory. Such a scheduling candidate remains UNVERIFIED and is not a reason to request another real diagnostic.

There is no jointly verified route for active continuous-change full sampling and the256MiB capacity acceptance under the unchanged contract. Current decision: NO_GO. Stop-control tests only address cancellation sequencing and error preservation. Keep the candidate unverified and close out using already validated versions; do not automatically expand the collector or start an experiment.

Read-only ledger verification matches the preserved final SHA/length:64912 charged,5848 unreserved,14640 protected,1000 C64 reserve; this task adds zero charge and zero reservation. Source identities, precise error events, per-attempt evidence pointers and blocker requirements are in retry-capacity-audit.json. All12 bound production collector artifacts were hash-verified; no collector was imported or run by this audit.
''')
    print(json.dumps(dict(decision='NO_GO', evidence_verification='PASS', attempts=3,
        events=5, charged=64912, unreserved=5848, source_binding_count=len(binding['artifacts'])), ensure_ascii=False))


if __name__ == '__main__':
    main()
