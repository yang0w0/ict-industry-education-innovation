"""Read-only initial ownership, budget and inventory snapshot; no load."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import shutil
import sys
import psutil

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
from storage_inventory import inventory, frozen_roots


def main():
    ledger = BASE/'load-ledger.jsonl'
    events = [json.loads(s) for s in ledger.read_text('utf-8').splitlines() if s.strip()]
    charged = [e['charged_total_seconds'] for e in events if 'charged_total_seconds' in e][-1]
    owner = json.loads((BASE/'dispatch-owner.json').read_text('utf-8'))
    processes = []
    for proc in psutil.process_iter(['pid', 'name', 'create_time']):
        name = (proc.info['name'] or '').lower()
        if any(s in name for s in ('gateway', 'mock-backend', 'qdrant', 'aiperf')):
            processes.append(proc.info)
    stock = inventory(frozen_roots(BASE/'constraints-audit.json'))
    value = {'schema': 'C30_cache_initial_resource_audit_v1',
        'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'load_started': False, 'ledger_sha256': hashlib.sha256(ledger.read_bytes()).hexdigest(),
        'charged_before': charged, 'limit_seconds': 86400, 'protected_seconds': 14640,
        'C64_separately_pending_seconds': 1000, 'new_primary_reservation_seconds': 2000,
        'unreserved_before': 86400-charged-14640-1000,
        'unreserved_after_primary_reservation': 86400-charged-14640-1000-2000,
        'dispatch_owner': owner, 'current_benchmark_named_processes': processes,
        'available_memory_bytes': psutil.virtual_memory().available,
        'CPU_percent_1s': psutil.cpu_percent(1), 'disk_free_bytes': shutil.disk_usage(BASE.anchor).free,
        'inventory': stock, 'services_or_other_apps_mutated': False,
        'fresh_per_arm_30s_and_native_start_checks_still_required': True}
    out = HERE/'initial-resource-audit.json'
    if out.exists():
        raise FileExistsError(out)
    out.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    print(json.dumps({k:value[k] for k in ('charged_before','unreserved_before','unreserved_after_primary_reservation','available_memory_bytes','CPU_percent_1s','current_benchmark_named_processes')}))
    print(json.dumps({k:stock.get(k) for k in ('logical_bytes','allocated_bytes','errors')}))


if __name__ == '__main__':
    main()
