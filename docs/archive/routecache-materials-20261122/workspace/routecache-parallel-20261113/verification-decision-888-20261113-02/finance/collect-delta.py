"""One named-source supplement, not a rescan or new machine activity."""
from pathlib import Path
import json
from catalog import Catalog, ROOT, PARALLEL, CACHE, ROUTING, OWNER, stamp, write_json

def main():
    if (ROOT / 'SOURCE-INDEX-delta.json').exists():
        raise RuntimeError('Delta already frozen; retain its cutoff')
    c = Catalog()
    for n in ['build-minimal-v12/RECEIPT.json', 'tools/mock_stream_native_probe.py', 'tools/local_compare.sealed.py', 'handoff/qualified-final-v12-01/QUALIFIED.json']:
        c.add(ROUTING / n, 'final888_exact_metadata_or_runtime_source')
    for batch in (ROUTING / 'runs').iterdir():
        if not batch.is_dir():
            continue
        for arm in batch.iterdir():
            if arm.is_dir() and len(arm.name) > 3 and arm.name[:2].isdigit() and arm.name[2] == '-':
                for p in arm.glob('*-closed.json'):
                    c.add(p, 'arm_extra_dependency_closed')
    # cap16-06 progressed while the first snapshot was being reviewed.
    batch = ROUTING / 'runs/routing-v12-cap16-screen-02'
    for n in ['COMPLETE.json', 'FAILED.json', 'PROTOCOL.json']:
        c.add(batch / n, 'cap16_06_final_or_inflight_metadata')
    for arm in sorted(batch.iterdir()):
        if arm.is_dir() and arm.name[:2].isdigit():
            folder = arm / 'gateway'
            for n in ['receipt.json', 'aiperf/profile_export_aiperf.json']:
                c.add(folder / n, 'cap16_06_arm_updated_metadata')
            for p in folder.glob('*-closed.json'):
                c.add(p, 'cap16_06_arm_closed')
    for p in (ROUTING / 'analysis').glob('window-return-*cap16*'):
        c.add(p, 'cap16_actual_return')
    c.add(ROUTING / 'performance-window.json', 'current_routing_lease_at_final_cut', True)
    # Correct exact paths found in original receipts, not guessed substitutes.
    for rel in ['memo/checks-01/RECEIPT.json', 'memo/checks-02/RECEIPT.json', 'replicas/runs/native-supplement-v8-01/RESULT.json', 'replicas/runs/native-supplement-v8-01/CLOSED.json', 'replicas/runs/native-supplement-v8-01/CLEANUP-VERIFIED.json', 'answer/replay-guard-v12-01/window-01/RUN-RESULT.json', 'answer/replay-guard-v12-01/window-01/WINDOW-RETURN.json', 'answer/replay-guard-v12-01/window-01/PROCESS-AUDIT-CORRECTION.json']:
        c.add(PARALLEL / rel, 'other_local_exact_actual_metadata', True)
    for version in ['final-drain-mock-v12-06', 'final-minimal-v11-05']:
        p = PARALLEL / 'e2e/versions' / version / 'runs/public-run-all-01/RESULT.json'
        d = c.json(p, 'E2E_actual_aggregate', required=p.is_file())
        if d:
            for ref in d.get('signal_fixture_receipts', []):
                if ref.get('path'):
                    c.add(Path(ref['path']), 'E2E_nested_actual_signal_receipt', True)
    drain = CACHE / 'development-drain-v12'
    for folder in drain.iterdir():
        if not folder.is_dir() or folder.name in ['candidate-01', 'legacy-baseline-input']:
            continue
        artifacts = folder / 'artifacts'
        if artifacts.is_dir():
            for group in artifacts.iterdir():
                if group.is_dir():
                    c.add(group / 'receipt.json', 'root01_child_signal_receipt')
                    for p in group.glob('*/receipt.json'):
                        c.add(p, 'root01_child_signal_receipt')
    for peer, names in {
        'memo/delivery-functional-01': ['evidence/ordinary/RECEIPT.json', 'evidence/real-race/RECEIPT.json'],
        'speculation/cancellation-observability-01': ['evidence/native-01/SUMMARY.json', 'evidence/native-02/PREFLIGHT-FAILED.json', 'evidence/native-03/SUMMARY.json'],
    }.items():
        for n in names:
            c.add(PARALLEL / peer / n, 'other_actual_detail')
    c.add(OWNER / 'load-ledger.jsonl', 'canonical_ledger_at_final_cut', True)
    c.add(PARALLEL / 'holdout/public/DELIVERY.json', 'prior_holdout_delivery_integrity_only', True)
    for row in c.rows:
        row['source_id'] = 'delta-' + row['source_id']
    write_json(ROOT / 'SOURCE-INDEX-delta.json', {'snapshot_started_asia_shanghai': c.started, 'snapshot_finished_asia_shanghai': stamp(), 'sources': c.rows, 'missing': c.missing, 'scope': 'Named missing exact receipts and cap16-06 increment only; no private rows, VHD scan, runner, services or ledger writes'})
    print(json.dumps({'delta_sources': len(c.rows), 'missing_optional_paths': len(c.missing), 'cutoff': stamp()}, ensure_ascii=True))

if __name__ == '__main__':
    main()
