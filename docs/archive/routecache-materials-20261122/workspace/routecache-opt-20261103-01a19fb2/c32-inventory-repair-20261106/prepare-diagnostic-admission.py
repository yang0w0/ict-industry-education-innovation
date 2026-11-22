"""Single read-only resource/budget admission for the charged Qdrant-only procedure."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, sys, time
import psutil

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
import admission, bench, storage_inventory_v3 as scanner
from inventory_binding_v3 import identity, verify_binding

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def save(p, value):
    with p.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())

def main():
    plan = read(HERE/'diagnostic-plan.json')
    initial = read(HERE/'initial-state.json')
    artifacts = [HERE/n for n in ('AUTHORIZATION.json','binding.json','initial-state.json',
        'scanner-tests-01.json','retry-tests-final.json','binding-tests-01.json',
        'diagnostic-offline-validation03.json','audit-diagnostic-readiness.json',
        'audit-binding-design.json','full-inventory-timing.json','prepare_diagnostic_admission.py')]
    for name in ('scanner-tests-01.json','retry-tests-final.json','binding-tests-01.json',
                 'diagnostic-offline-validation03.json','audit-diagnostic-readiness.json',
                 'audit-binding-design.json','full-inventory-timing.json'):
        assert read(HERE/name)['passed'] is True, name
    for row in initial['preserved_files']:
        assert identity(row['path']) == row, row['path']
    verify_binding(HERE/'binding.json', identity(HERE/'binding.json')['sha256'])
    for row in plan['dependencies']:
        assert identity(row['path']) == row, row['path']
    readiness = dict(passed=True, plan_sha256=identity(HERE/'diagnostic-plan.json')['sha256'],
                     artifacts=[identity(p) for p in artifacts],
                     scope=plan['scope'], no_service_started=True, no_charge_seconds=0)
    save(HERE/'diagnostic-readiness.json',readiness)
    roots = [Path(p) for p in plan['roots']]
    assert len(roots) == 16 and len(set(roots)) == 14
    with bench.dispatch_guard(plan['scope']+'::admission'):
        assert bench.charged() == 64412
        assert identity(BASE/'load-ledger.jsonl') == initial['initial_ledger']
        before = identity(BASE/'load-ledger.jsonl')
        stock = scanner.inventory(roots,deadline=time.monotonic()+45)
        save(HERE/'pre-diagnostic-stock.json',stock)
        conflicts = []
        for process in psutil.process_iter(['pid','name','create_time','cmdline']):
            try:
                if (process.info['name'] or '').lower() in {'go.exe','compile.exe','link.exe','aiperf.exe',
                    'qdrant.exe','gateway-p.exe','gateway.exe','gateway-online-epochs.exe','mock-backend.exe'}:
                    conflicts.append(process.info)
            except (psutil.NoSuchProcess,psutil.AccessDenied):
                pass
        if stock['errors']:
            verdict = dict(admitted=False, failures=['inventory_errors'])
        else:
            verdict = admission.check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],
                projected_bytes=268435456,available_memory_bytes=psutil.virtual_memory().available,
                free_disk_bytes=psutil.disk_usage(BASE.anchor).free,charged_seconds=64412,
                reserved_seconds=250+5200+14640+1000,candidate_slots_consumed=2,candidate_slot=3)
        if conflicts:
            verdict['failures'].append('ownership_conflicts')
        if before != identity(BASE/'load-ledger.jsonl'):
            verdict['failures'].append('ledger_changed')
        verdict['admitted'] = not verdict['failures']
        result = dict(admitted=verdict['admitted'],verdict=verdict,scope=plan['scope'],
            plan_sha256=identity(HERE/'diagnostic-plan.json')['sha256'],
            readiness_sha256=identity(HERE/'diagnostic-readiness.json')['sha256'],
            charged_before=64412,projected_bytes=268435456,
            stock=identity(HERE/'pre-diagnostic-stock.json'),gate_bytes=stock['gate_bytes'],
            scan_is_atomic=False,conflicting_processes=conflicts,initial_ledger=before,
            future_ABBA_forecast_bytes=2924431086,
            future_ABBA_margin_bytes=None if stock['errors'] else 25769803776-stock['gate_bytes']-2924431086,
            future_ABBA_financial_hold_seconds=5200,
            note='This is Qdrant-only storage admission, not permission or storage GO for any ABBA.',
            at_utc=datetime.now(timezone.utc).isoformat())
        save(HERE/'diagnostic-admission.json',result)
    print(json.dumps({k:result[k] for k in ('admitted','gate_bytes','future_ABBA_margin_bytes','charged_before')}))
    if not result['admitted']:
        raise SystemExit(2)

if __name__ == '__main__':
    main()
