"""Infra2 C30 report binding only; original formulas and populations frozen."""
import importlib.util
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
PRIOR=HERE.parent
BASE=PRIOR.parent
SCOPE='native_C30_w4_RP2_DG22_ABBA_infra2_v1'
CAMPAIGN=BASE/'dg30v2'


def load_bound_report():
    spec=importlib.util.spec_from_file_location('_c30_frozen_report_v1',PRIOR/'report.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.HERE=HERE
    # BASE stays at the common experiment root from the original module.
    original_augment=module.augment

    def augment(output,plan):
        validate_binding(plan)
        summary=original_augment(output,plan)
        stop_path=HERE/'plan-stop.json';stop=module.read(stop_path) if stop_path.exists() else {}
        aborted=(stop.get('state') in ('stopped','aborted') and stop.get('scope')==SCOPE and stop.get('no_further_native_arms') is True)
        budget=module.budget_display(summary['charged_seconds'],summary['round_charge_seconds'],aborted)
        prior=prior_attempt(module)
        budget.update(prior_C30_failed_activation_seconds=250,
                      prior_C30_unactivated_reservation_released_seconds=750,
                      old_C30_pending_seconds=0,new_C30_scope=SCOPE)
        reservation=HERE/'budget-reservation.json'
        budget['reservation_receipt']=module.read(reservation) if reservation.exists() else None
        summary.update(scope='Only C30/w4/RP2/60s B24/DG22 infra2 ABBA on frozen Mock; no C64 claim',
                       phase=SCOPE,budget=budget,unreserved_seconds=budget['unreserved_seconds'],
                       task_charge_seconds=summary['round_charge_seconds']+250,
                       retained_prior_C30_setup_failure=prior,
                       report_binding={'wrapper':str(Path(__file__)),'wrapper_sha256':module.sha(__file__),
                                       'frozen_report':str(PRIOR/'report.py'),'frozen_report_sha256':module.sha(PRIOR/'report.py'),
                                       'formula_or_gate_changes':False,'prior_native_populations_reused':False})
        module.save(output/'SUMMARY.json',summary)
        return summary

    module.augment=augment
    return module


def validate_binding(plan):
    if Path(plan.get('campaign_root','')).resolve()!=CAMPAIGN.resolve():
        raise ValueError('infra2 reporting must use new dg30v2 population only')
    if plan.get('scope')!=SCOPE:
        raise ValueError('infra2 reporting requires its separately registered scope')


def prior_attempt(module):
    root=BASE/'dg30n/a01';batch=root/'batches/c030-gateway'
    result=module.read(root/'result.json')
    if result.get('state')!='failed':raise ValueError('Retain the original failed setup state; never relabel complete')
    export=batch/'artifacts/profile_export_aiperf.json'
    if export.exists() or Path(str(export)+'.gz').exists():
        raise ValueError('Prior attempt contains native performance export; setup-only rebinding is not permitted')
    window_path=batch/'window.json';window=module.read(window_path) if window_path.exists() else {}
    not_started=(window_path.exists() and window.get('aiperf_pid') is None and window.get('benchmark_started_at_utc') is None)
    return {'root':str(root),'result':result,'result_sha256':module.sha(root/'result.json'),
            'charged_seconds':250,'native_AIPerf_started':False if not_started else None,
            'native_performance_metrics':None,'classification':'charged setup/initialization-evidence failure, not a client-concurrency result',
            'original_evidence_preserved':True,'included_in_new_four_arm_population':False}


if __name__=='__main__':load_bound_report().main()
