"""Arithmetic-only assessment of the single saved production inventory."""
from pathlib import Path
import hashlib
import json
import os
import sys
import psutil

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
GIB = 1024**3
MIB = 1024**2


def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def main():
    stock = read(HERE/'new-final-stock.json')
    if stock.get('complete') is not True or stock.get('integrity_passed') is not True or stock.get('errors') != []:
        raise RuntimeError('No complete saved inventory: arithmetic gate remains UNKNOWN')
    gate = max(stock['logical_bytes'], stock['allocated_bytes'])
    limit = 24*GIB
    # These are explicitly planning assumptions, not actual created disk values.
    # Each fixed VHD: proposed virtual size +512 footer rounded to4KiB host clusters.
    fixed = sum(((size*MIB+512+4095)//4096)*4096 for size in (255,31))
    reserve = (112+64)*MIB  # Original audit and finish reserves, not new exemptions.
    old = read(BASE/'c32-toolchain-fixed-20261106/runner-src/resource-admission.json')
    d_old, g_old = old['active_arm_bound_bytes']
    historical = 3*old['forecast_bytes_by_arm'][0]
    memory = psutil.virtual_memory().available
    disk = psutil.disk_usage(str(BASE.anchor)).free
    assessment = dict(schema='final_resource_one_stock_arithmetic_assessment_v1',
        decision='NO_GO_UNSEALED_FUTURE_GROWTH_AND_EXISTING_BLOCKERS',
        snapshot_kind='One complete non-atomic v5 scan; not current atomic stock or continuous upper bound',
        stock_sha256=hashlib.sha256((HERE/'new-final-stock.json').read_bytes()).hexdigest(),
        inventory_calls=1, inventory_retries=0, original_root_rows=16,
        original_unique_roots=14, final_root_rows=17, final_unique_roots=15,
        preserved_exclusions=stock['exclusions'], gate_bytes=gate,
        aggregate_early_bytes=limit, aggregate_hard_bytes=32*GIB,
        headroom_before_future_bytes=limit-gate,
        final_engineering_row=[row for row in stock['roots'] if Path(row['root']).name=='routecache-final-engineering-20261106'][0],
        clean_copy_and_review='Already inside original evidence root; included without adding duplicate aliases',
        proposed_fixed_disks=dict(data_virtual_MiB=255, report_virtual_MiB=31,
            assumed_footer_bytes_each=512, assumed_host_cluster_bytes=4096,
            estimated_backing_allocated_bytes=fixed,
            forecast_bytes_after_disks_only=gate+fixed,
            disks_only_numerical_gate=gate+fixed<limit,
            actual_created_disk_identity_and_allocation='NOT_RUN; estimate is not admission'),
        original_audit_finish_reserve_bytes=reserve,
        remaining_for_all_new_arms_and_other_growth_bytes=limit-gate-fixed-reserve,
        six_arm_layout=dict(order=[['D','G'],['G','D'],['D','G']],direct_arms=3,gateway_arms=3,
            frozen_future_growth_bytes=None, per_arm_gate_bytes=768*MIB,
            warning='768MiB is an early-stop gate, not a proven growth bound; no sixfold-bound claim'),
        historical_forecast_comparison=dict(
            old_order=['D','G'],old_D_active_forecast_bytes=d_old,
            old_G_active_forecast_bytes=g_old,old_pair_total_forecast_bytes=old['forecast_bytes_by_arm'][0],
            three_old_pairs_total_forecast_bytes=historical,
            fits_remaining_after_proposed_disks_and_original_reserves=historical<limit-gate-fixed-reserve,
            arithmetic_shortfall_bytes=max(0, gate+fixed+reserve+historical-limit),
            interpretation='Illustrative only: old D/G tool/storage forecasts include old data paths; new disk accounting may replace components. Cannot transfer as final bound, and cannot infer actual violation.'),
        observed_memory_bytes=memory, observed_memory_GiB=memory/GIB,
        original_memory_gates=dict(prearm_stable_bytes=int(13.5*GIB),stable_seconds=30,
                                  native_start_bytes=12*GIB,runtime_bytes=8*GIB),
        current_point_meets_prearm_threshold=memory>=13.5*GIB,
        stable_memory_proof='NOT_RUN; one current point does not prove 30-second stability',
        observed_disk_free_bytes=disk, disk_free_is_not_inventory_admission=True,
        disk_floor_bytes=32*GIB,
        disk_floor_plus_fixed_and_original_reserves_numerical_pass=disk>=32*GIB+fixed+reserve,
        required_unreserved_budget_lower_seconds=8050,unreserved_seconds=5848,
        budget_shortfall_lower_seconds=2202, charged_seconds=64912,
        protected_seconds=14640,C64_reserved_seconds=1000,
        C64_future_disk_growth='UNKNOWN; not removed from required validation',
        unmeasured_items=['Final 3D+3G native/export/log/DB storage growth and controller identity',
            'New disk provision/layout/escape confinement and continuous capacity proof',
            'Actual startup/runtime resource gates, functional/stop and C64 growth',
            'Post-scan self receipts and later writers; original reserves retained'],
        minimal_next_condition='Seal complete 3D+3G byte forecast that fits remaining headroom, or obtain an explicit separately reviewed resource/scope decision. No archive, cleanup or threshold increase is authorized here.',
        full_scan_will_not_be_retried=True, new_charge_seconds=0,new_reservation_seconds=0,
        services_started=0,MC_and_other_tasks='UNTOUCHED')
    target = HERE/'new-final-resource-assessment.json'
    with target.open('x',encoding='utf8') as stream:
        json.dump(assessment,stream,ensure_ascii=False,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    print(json.dumps({key:assessment[key] for key in ('decision','gate_bytes','headroom_before_future_bytes',
        'remaining_for_all_new_arms_and_other_growth_bytes','observed_memory_GiB','budget_shortfall_lower_seconds')}))


if __name__ == '__main__':main()
