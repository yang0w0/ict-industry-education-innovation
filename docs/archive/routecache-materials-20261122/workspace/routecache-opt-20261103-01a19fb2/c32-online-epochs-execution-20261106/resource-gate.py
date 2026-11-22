"""Unchanged full-root admission after archive/runner/reporter readiness only."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GIB = 1024**3


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(name, data):
    path = HERE / name
    with path.open('w', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=sha)


def main():
    readiness = read(HERE / 'preparation-readiness.json')
    assert readiness['passed'] and readiness['archives_verified_and_originals_removed'] == 16
    assert readiness['runner_offline_passed'] and readiness['bounded_reporter_passed']
    assert readiness['forecast_group_bytes'] == 2924431086
    for row in readiness['frozen_artifacts']:
        actual = identity(row['path'])
        assert actual['bytes'] == row['bytes'] and actual['sha256'] == row['sha256'], row['path']
    # Existing independent inventory/check implementation and original roots.
    old = ROOT / 'c32-toolchain-fixed-20261106/runner-src/run.py'
    sys.path.insert(0, str(old.parent))
    spec = importlib.util.spec_from_file_location('_execution_retained_resources', old)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    retained = module.retained()
    roots = retained.complete_inventory_roots()
    candidate = Path(read(ROOT / 'c32-online-epochs-candidate-20261106/source-identity.json')['worktree'])
    if candidate.resolve() not in [r.resolve() for r in roots]:
        roots.append(candidate)
    bench = retained.graph('P').bench
    with bench.dispatch_guard('online_epochs_ABBA_root_admission'):
        stock = retained.run.inventory(roots)
        save('post-preparation-stock.json', stock)
        charged = bench.charged()
        ledger_before = identity(ROOT / 'load-ledger.jsonl')
        projected = readiness['forecast_group_bytes']
        ps = retained.run.psutil
        conflicts = [p.info for p in ps.process_iter(['pid','name','create_time'])
                     if (p.info['name'] or '').lower() in {'go.exe','compile.exe','link.exe','aiperf.exe'}]
        verdict = retained.run.check(logical_bytes=stock['logical_bytes'], allocated_bytes=stock['allocated_bytes'],
            projected_bytes=projected, available_memory_bytes=ps.virtual_memory().available,
            free_disk_bytes=ps.disk_usage(ROOT.anchor).free, charged_seconds=charged,
            reserved_seconds=5200+14640+1000, candidate_slots_consumed=2, candidate_slot=3)
        if stock['errors']:
            verdict['failures'].append('inventory_errors')
        if conflicts:
            verdict['failures'].append('concurrent_owner_or_build')
        if any(n >= retained.run.LIMITS['arm_early_bytes'] for n in (602694885,734273849)):
            verdict['failures'].append('arm_forecast_exceeds_unchanged_early_gate')
        stable = []
        # A storage or other resource failure stops before stable-memory work.
        if not verdict['failures']:
            start = time.monotonic()
            for index in range(7):
                available = ps.virtual_memory().available
                stable.append(dict(at_utc=datetime.now(timezone.utc).isoformat(), available_bytes=available))
                if available < int(13.5*GIB):
                    verdict['failures'].append('prearm_stable_memory')
                    break
                if index < 6:
                    time.sleep(5)
            stable_seconds = time.monotonic()-start
        else:
            stable_seconds = None
        if identity(ROOT / 'load-ledger.jsonl') != ledger_before:
            verdict['failures'].append('ledger_changed_during_admission')
        verdict['admitted'] = not verdict['failures']
        gate = max(stock['logical_bytes'], stock['allocated_bytes'])
        result = dict(at_utc=datetime.now(timezone.utc).isoformat(), verdict=verdict,
            root_admitted=verdict['admitted'], scope=read(HERE/'runner/plan.json')['scope'],
            plan_sha256=identity(HERE/'runner/plan.json')['sha256'], group_projected_bytes=projected,
            readiness_sha256=identity(HERE/'preparation-readiness.json')['sha256'],
            stock=identity(HERE/'post-preparation-stock.json'), stock_is_atomic=False,
            gate_bytes=gate, full_group_forecast_bytes=projected,
            aggregate_early_limit_bytes=retained.run.LIMITS['aggregate_early_bytes'],
            projected_margin_bytes=retained.run.LIMITS['aggregate_early_bytes']-gate-projected,
            charged_before=charged, ledger_before=ledger_before, protected_seconds=14640,
            C64_reserved_seconds=1000, requested_group_reservation_seconds=5200,
            actual_group_reserved_seconds=0, new_charge_seconds=0,
            unreserved_before_seconds=86400-charged-14640-1000,
            stable_memory_samples=stable, stable_seconds=stable_seconds,
            stable_required_bytes=int(13.5*GIB), conflicting_processes=conflicts,
            dispatch_lock_held_during_admission=True,
            projection_note='Current stock includes actual archives, cache, tools and receipts; future four-arm growth includes192MiB reporter,64MiB uncertainty,49,167,026 archive transient. No future compression discount.',
            performance='NOT_RUN')
        save('resource-admission.json', result)
    print(json.dumps({k:result[k] for k in ['gate_bytes','full_group_forecast_bytes','projected_margin_bytes','charged_before','verdict']}))
    if not verdict['admitted']:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
