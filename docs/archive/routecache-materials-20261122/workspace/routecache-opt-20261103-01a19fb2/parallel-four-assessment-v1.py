"""Read-only parallel-load resource assessment; never activates load or charges."""
from pathlib import Path
import json
import psutil
from admission import check
from helpers import utc, sha
from storage_inventory import inventory, frozen_roots
import bench

BASE = Path(__file__).resolve().parent


def assess():
    with bench.dispatch_guard('offline_parallel_four_resource_assessment'):
        stock = inventory(frozen_roots(BASE / 'constraints-audit.json'))
        charged = bench.charged()
        projected = 8 * 450 * 1024**2
        result = {'admitted': False, 'failures': ['Incomplete global inventory']} if stock['errors'] else check(logical_bytes=stock['logical_bytes'], allocated_bytes=stock['allocated_bytes'],
                       projected_bytes=projected, available_memory_bytes=psutil.virtual_memory().available,
                       free_disk_bytes=psutil.disk_usage(BASE.anchor).free,
                       charged_seconds=charged, reserved_seconds=8 * 250 + 14640,
                       candidate_slots_consumed=3, candidate_slot=3)
        result.update(at_utc=utc(), kind='feasibility_only_no_execution_admission',
                      requested_simultaneous_client_C=[2,4,8,16],
                      original_mainline_C=[1,4,8,16,32,64], mainline_unchanged=True,
                      D_then_O_each_independent_backend=True,
                      predicted_full_evidence_bytes=projected, inventory=stock,
                      charged_seconds=charged, proposed_new_charge_seconds=2000,
                      protected_hold_seconds=14640, no_new_load_or_charge=True,
                      actual_parallel_RAM_CPU_interference_validation=None,
                      fair_isolated_backend_and_client_assignments_frozen=False,
                      can_dispatch=False, assessor_sha256=sha(Path(__file__)))
        if stock['errors']:
            result['admitted'] = False
        target = BASE / 'parallel-four-resource-assessment-v1.json'
        with target.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        return {k:result.get(k) for k in ('admitted','can_dispatch','failures','charged_seconds','predicted_full_evidence_bytes')}


if __name__ == '__main__':
    print(json.dumps(assess(), ensure_ascii=False))
