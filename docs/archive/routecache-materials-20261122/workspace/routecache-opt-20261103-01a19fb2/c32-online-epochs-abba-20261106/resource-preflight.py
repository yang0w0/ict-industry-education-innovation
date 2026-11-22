"""Read-only unchanged-gate ABBA resource audit; no reservation or activation."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
import sys
import time
import msvcrt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def save(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    frozen = ROOT / 'c32-toolchain-fixed-20261106/runner-src/run.py'
    sys.path.insert(0, str(frozen.parent))
    spec = importlib.util.spec_from_file_location('_abba_frozen_resource_only', frozen)
    runner = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = runner
    spec.loader.exec_module(runner)
    retained = runner.retained()
    roots = retained.complete_inventory_roots()
    candidate = Path((ROOT / 'c32-online-epochs-candidate-20261106/WORKSPACE.txt').read_text(encoding='utf-8').strip())
    if candidate.resolve() not in [path.resolve() for path in roots]:
        roots.append(candidate)
    # This is the exact retained physical/logical inventory routine, including
    # its hard-link accounting and errors; roots are only added, never removed.
    stock = retained.run.inventory(roots)
    save('stock-current.json', stock)
    forecast_path = ROOT / 'c32-toolchain-fixed-20261106/reporting/forecast-audit.json'
    forecast = json.loads(forecast_path.read_text(encoding='utf-8-sig'))
    arm = next(a for a in forecast['arms'] if a['role'] == 'G')['active_conservative_bytes']
    projected = arm * 4 + forecast['report_and_metadata_reserve_bytes'] + forecast['archive_transient']['bytes']
    ledger = ROOT / 'load-ledger.jsonl'
    ledger_bytes = ledger.read_bytes()
    entries = [json.loads(line) for line in ledger_bytes.decode('utf-8-sig').splitlines() if line.strip()]
    charged = [entry['charged_total_seconds'] for entry in entries if 'charged_total_seconds' in entry][-1]
    available = retained.run.psutil.virtual_memory().available
    disk_free = retained.run.psutil.disk_usage(ROOT.anchor).free
    verdict = retained.run.check(logical_bytes=stock['logical_bytes'], allocated_bytes=stock['allocated_bytes'],
        projected_bytes=projected, available_memory_bytes=available, free_disk_bytes=disk_free,
        charged_seconds=charged, reserved_seconds=5200 + 14640 + 1000,
        candidate_slots_consumed=2, candidate_slot=3)
    if stock['errors']:
        verdict['failures'].append('inventory_errors')
    verdict['admitted'] = not verdict['failures']
    lock_available = False
    try:
        with (ROOT / 'dispatch.global.lock').open('r+b') as stream:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            lock_available = True
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    conflicts = [p.info for p in retained.run.psutil.process_iter(['pid', 'name', 'create_time'])
                 if (p.info['name'] or '').lower() in {'go.exe', 'compile.exe', 'link.exe', 'aiperf.exe'}]
    result = {'at_utc': datetime.now(timezone.utc).isoformat(), 'scope': 'preflight, no services or load',
        'verdict': verdict, 'original_roots_preserved': 13, 'counted_roots': len(stock['roots']),
        'candidate_worktree_added': str(candidate), 'gate_bytes': max(stock['logical_bytes'], stock['allocated_bytes']),
        'group_projected_bytes': projected, 'per_gateway_arm_bytes': arm,
        'projection_policy': '4 full G arms, no retained or future compression discount; B added logging is not a negative allowance',
        'report_reserve_bytes': forecast['report_and_metadata_reserve_bytes'],
        'archive_transient_bytes': forecast['archive_transient']['bytes'],
        'limit_bytes': retained.run.LIMITS['aggregate_early_bytes'],
        'headroom_bytes': retained.run.LIMITS['aggregate_early_bytes'] - max(stock['logical_bytes'], stock['allocated_bytes']),
        'shortfall_bytes': max(0, max(stock['logical_bytes'], stock['allocated_bytes']) + projected - retained.run.LIMITS['aggregate_early_bytes']),
        'available_memory_bytes': available, 'free_disk_bytes': disk_free,
        'dispatch_lock_available_at_probe': lock_available,
        'build_or_load_processes_at_probe': conflicts,
        'process_probe_note': 'Race work can be this chat own build; all must finish before any actual admission. No process stopped.',
        'ledger_before': {'path': str(ledger), 'bytes': len(ledger_bytes), 'sha256': hashlib.sha256(ledger_bytes).hexdigest()},
        'charged_total': charged, 'protected_seconds': 14640, 'C64_reserved_seconds': 1000,
        'unreserved_seconds': 86400 - charged - 14640 - 1000,
        'group_requested_seconds': 5200, 'group_reserved_seconds': 0, 'new_charge_seconds': 0,
        'performance': 'NOT_RUN', 'forecast_input': {'path': str(forecast_path), 'sha256': hashlib.sha256(forecast_path.read_bytes()).hexdigest()}}
    save('resource-preflight.json', result)
    print(json.dumps({k: result[k] for k in ('gate_bytes', 'group_projected_bytes', 'limit_bytes', 'headroom_bytes', 'shortfall_bytes', 'counted_roots', 'verdict', 'charged_total')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
