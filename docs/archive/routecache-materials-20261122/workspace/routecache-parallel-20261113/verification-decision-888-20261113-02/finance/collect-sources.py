"""Curated metadata-only intake. Never invoke owning controllers or runners."""
from pathlib import Path
import re
import json
from catalog import Catalog, ROOT, PROJECTS, PARALLEL, OWNER, CACHE, ROUTING, BUNDLE, write_json

def collect():
    if (ROOT / 'SOURCE-INDEX.json').exists():
        raise RuntimeError('Snapshot already frozen; use existing sources, not a silent refresh')
    c = Catalog()
    for n in ['HANDOFF.md', 'BUNDLE.json', 'PLAN.json', 'WORK-AND-GATE-REGISTER.json', 'NEW-WORK-DELTA-CAP16-05.json', 'SOURCE-INDEX.json', 'OWNER-READONLY-PROOF.json', 'CONTROLLER-SIMULATION.json', 'CONTROLLER-FIRST-FAILURE-SIMULATION.json', 'OWNER-INTEGRATION-REQUEST.json']:
        c.add(BUNDLE / n, 'review_proposal_or_simulation' if 'SIMULATION' in n or n in ['PLAN.json', 'OWNER-INTEGRATION-REQUEST.json'] else 'review_source_index')
    c.add(BUNDLE.parent / 'HANDOFF.md', 'review_handoff', True)
    ledger = c.add(OWNER / 'load-ledger.jsonl', 'canonical_owner_ledger', True)
    for n in ['budget-inheritance.json', 'constraints-audit.json', 'budget-reservations-audit.json', 'candidate-budget-interpretation-v2.json', 'c32-final-restart-seal-r13/plans/budget.json', 'c32-final-restart-seal-r13/INPUT-IDENTITY.json', 'c32-final-restart-seal-r13/executor/financial_provider.py', 'c32-final-restart-seal-r13/executor/restart_authorization.py', 'c32-final-restart-seal-r13/executor/core.py', 'c32-final-restart-seal-r13/executor/prepare.py', 'c32-final-restart-seal-r14-20261108/runs/PENDING-APPROVAL-GRANT.json']:
        c.add(OWNER / n, 'rule_or_historical_or_pending_authority', True)
    c.add(PROJECTS / 'extreme-load-20261101-084255-7e42/main/user-time-scale-revision.txt', 'historical_user_rule_source', True)
    rows = [json.loads(line) for line in (ROOT / ledger['snapshot']).read_text(encoding='utf-8').splitlines()]
    for e in rows:
        ref = e.get('authorization')
        if isinstance(ref, dict) and ref.get('path'):
            row = c.add(Path(ref['path']), 'historical_financial_authorization', True)
            assert row['sha256'] == ref['sha256']
    # Signed machine tickets describe execution scope, not finance approval.
    for p in sorted((CACHE / 'analysis').glob('window-*.json')):
        c.add(p, 'machine_ticket_or_return')
    for p in sorted((ROUTING / 'analysis').glob('window-return-*.json')):
        c.add(p, 'actual_return')
    for n in ['analysis/local-arm-ledger.json', 'analysis/local-arm-ledger-v2.json', 'performance-window.json', 'HANDOFF.md', 'WINDOW-REQUEST-routing-cap16-05.json', 'WINDOW-REQUEST-routing-cap16-06.json', 'tools/bench.py', 'tools/local_compare.py']:
        c.add(ROUTING / n, 'routing_metadata_or_scope')
    # Fixed shallow metadata levels only: no walking databases or request traces.
    routing_receipts = []
    for batch in sorted((ROUTING / 'runs').iterdir()):
        if not batch.is_dir():
            continue
        for n in ['COMPLETE.json', 'FAILED.json', 'PROTOCOL.json', 'WINDOW-GRANT.json']:
            c.add(batch / n, 'routing_batch_metadata')
        for p in sorted(batch.glob('*-started.json')):
            c.add(p, 'shared_dependency_started')
        for p in sorted(batch.glob('*-closed.json')):
            c.add(p, 'shared_dependency_closed')
        for arm in sorted(batch.iterdir()):
            if not arm.is_dir() or not re.match(r'^\d{2}-', arm.name):
                continue
            for face in ['gateway', 'baseline', 'direct']:
                folder = arm / face
                p = folder / 'receipt.json'
                if p.is_file():
                    c.add(p, 'routing_actual_arm_receipt')
                    routing_receipts.append(str(p))
                    for n in ['aiperf/profile_export_aiperf.json', 'warm.json', 'warmup.json', 'WARM.json', 'CLOSED.json']:
                        c.add(folder / n, 'routing_aggregate_or_warm')
                    for child in sorted(folder.glob('*-started.json')):
                        c.add(child, 'arm_dependency_started')
                    for child in sorted(folder.glob('*-closed.json')):
                        c.add(child, 'arm_dependency_closed')
    # Named root01 signal/race evidence, including failed and repaired attempts.
    c.add(CACHE / 'handoff/v12-drain/EXPORT.json', 'root01_export', True)
    c.add(CACHE / 'development-drain-v12/NATIVE-SIGNAL-AUDIT.json', 'root01_signal_aggregate', True)
    for name in ['candidate-check-01', 'candidate-check-02', 'candidate-check-03', 'final-race-signal-01', 'fixture-reset-race-02', 'legacy-signal-baseline-01', 'native-signal-candidate-01', 'race-check-01']:
        folder = CACHE / 'development-drain-v12' / name
        for n in ['STARTED.json', 'RESULT.json', 'FROZEN.json']:
            c.add(folder / n, 'root01_actual_invocation')
        # Four public signal case receipts are children of their Go invocation.
        artifacts = folder / 'artifacts'
        if artifacts.is_dir():
            for group in artifacts.iterdir():
                if group.is_dir():
                    for p in group.glob('*/receipt.json'):
                        c.add(p, 'root01_child_signal_receipt')
    for pat in ['checks-*', 'answer-guard-checks-*', 'v9-integer-guard-gate-*', 'v11-integer-reuse-gate-*']:
        for folder in sorted(CACHE.glob(pat)):
            if folder.is_dir():
                for n in ['results.json', 'STARTED.json', 'COMPLETE.json', 'FAILED.json']:
                    c.add(folder / n, 'root_local_Go_build_receipt')
    for p in sorted(CACHE.glob('race-lifecycle-*.json')):
        c.add(p, 'root_race_receipt')
    # Current final888 build and Mock03 controls, never the per-request bodies.
    for n in ['analysis/build-final-v12-01/RECEIPT.json', 'analysis/mock-stream-go-01/RECEIPT.json', 'service/mock-stream-native-v12-01/RESULT.json', 'service/mock-stream-native-v12-01/PROTOCOL.json']:
        c.add(ROUTING / n, 'final888_build_mock03_metadata')
    mockroot = ROUTING / 'service/mock-stream-native-v12-01'
    for p in sorted(mockroot.glob('*-started.json')):
        c.add(p, 'mock03_shared_dependency_started')
    for p in sorted(mockroot.glob('*-closed.json')):
        c.add(p, 'mock03_shared_dependency_closed')
    for case in mockroot.iterdir():
        if case.is_dir() and case.name in ['old-stream', 'new-stream', 'old-nonstream']:
            for p in sorted(case.glob('*.json')):
                if p.name.endswith(('-started.json', '-closed.json')) or p.name in ['receipt.json', 'RESULT.json']:
                    c.add(p, 'mock03_case_metadata')
    # E2E authoritative aggregate and actual return; nested signal is not extra run.
    for version in ['final-drain-mock-v12-06', 'final-minimal-v11-05', 'native-integer-reuse-v11-04']:
        folder = PARALLEL / 'e2e/versions' / version
        for n in ['WINDOW-RETURN.json', 'FINAL-RECEIPT.json', 'runs/public-run-all-01/RESULT.json', 'runs/public-run-all-01/STARTED.json']:
            c.add(folder / n, 'E2E_actual_aggregate')
    holdout = PARALLEL / 'holdout'
    for run in ['native-v7-01', 'native-v7-yaml-02']:
        c.add(holdout / ('WINDOW-RETURN-' + run + '.json'), 'holdout_actual_return', True)
        for suffix in ['.json', '-METHOD.json', '-CLOSURE.json', '-INTEGRITY.json', '-FAILURE.json']:
            c.add(holdout / ('public/NATIVE-' + run + suffix), 'holdout_public_aggregate')
        folder = holdout / 'native/runs' / run
        for n in ['BATCH.json', 'POST-PROCESS-AUDIT.json', 'DEPENDENCIES-RUNTIME.json']:
            c.add(folder / n, 'holdout_safe_runtime_metadata')
        for p in folder.glob('*-started.json'):
            c.add(p, 'holdout_shared_dependency_started')
        for arm in ['native-v7-G0-v1', 'native-v7-guard-v1']:
            for n in ['RUN.json', 'CLOSED.json', 'seed-final-stats.json', 'query-final-stats.json', 'origin-final-status.json']:
                c.add(folder / arm / n, 'holdout_safe_arm_metadata')
            for p in (folder / arm).glob('*-started.json'):
                c.add(p, 'holdout_dependency_started')
    c.add(holdout / 'public/SOURCE-RESULT-SUMMARY.json', 'holdout_public_source_functional_summary', True)
    # Other explicitly handed-off local work, not all historical runtime trees.
    peers = {
        'memo': ['WINDOW-RETURN-functional-01.json', 'FUNCTIONAL-TERMINAL-AUDIT-01.json', 'delivery-functional-01/EXPORT.json', 'checks-01/results.json', 'checks-02/results.json'],
        'replicas': ['WINDOW-RETURN-01.md', 'WINDOW-RETURN-02.md', 'runs/native-supplement-v8-yaml-02/RESULT.json', 'runs/native-supplement-v8-yaml-02/CLOSED.json', 'runs/native-supplement-v8-yaml-02/FINAL-VERIFIED.json', 'runs/native-supplement-v8-original-01/FAILED.json', 'RECEIPT.json'],
        'answer/followup': ['RESULT.json', 'WINDOW-CONSUMED-01.json', 'WINDOW-RETURN-01.md', 'runs/20261113-174915/RESULT.json'],
        'speculation/cancellation-observability-01': ['CONSUMED-GRANTS.json', 'NATIVE-GOAL-COMPLETION.json', 'evidence/native-01/RESULT.json', 'evidence/native-01/WINDOW-RETURN.json', 'evidence/native-02/RESULT.json', 'evidence/native-02/WINDOW-RETURN.json', 'evidence/native-03/RESULT.json', 'evidence/native-03/WINDOW-RETURN.json', 'evidence/native-03/SUMMARY.json'],
        'answer/replay-guard-v12-01': ['RESULT.json', 'RUN-RECEIPT.json', 'WINDOW-RETURN-01.json']
    }
    for peer, names in peers.items():
        for n in names:
            c.add(PARALLEL / peer / n, 'other_local_actual_metadata')
    # Existing root service receipts are a separately named coverage increment.
    service = CACHE / 'service'
    for batch in sorted(service.iterdir()):
        if not batch.is_dir():
            continue
        for n in ['COMPLETE.json', 'FAILED.json']:
            c.add(batch / n, 'cache_root_native_batch')
        for p in batch.glob('*-started.json'):
            c.add(p, 'cache_root_shared_dependency_started')
        for arm in batch.iterdir():
            if arm.is_dir() and re.match(r'^\d{2}-', arm.name):
                for face in ['gateway', 'baseline', 'direct']:
                    folder = arm / face
                    if (folder / 'receipt.json').is_file():
                        c.add(folder / 'receipt.json', 'cache_root_actual_arm_receipt')
                        c.add(folder / 'aiperf/profile_export_aiperf.json', 'cache_root_native_aggregate')
    write_json(ROOT / 'INTAKE.json', {'routing_receipt_paths': routing_receipts, 'source_boundary': 'Only curated sources in collect_sources.py; in-progress cap16-06 is snapshot-only, not followed or restarted', 'pending_financial_decision_owner': 'Canonical ledger/controller owner through verification group lead', 'no_source_mutation': True})
    return c.finish()

if __name__ == '__main__':
    d = collect()
    print(json.dumps({'snapshot_sources': len(d['sources']), 'missing_named_sources': len(d['missing']), 'drifted_sources': len(d['source_drift_after_read']), 'snapshot_end': d['snapshot_finished_asia_shanghai']}, ensure_ascii=True))
