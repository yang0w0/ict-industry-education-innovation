"""Independent frozen infra2 contract/binding review; no services or load."""
from pathlib import Path
import hashlib
import importlib.util
import json
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
TASK=HERE.parent
BASE=TASK.parent


def read(path):return json.loads(Path(path).read_text('utf-8'))
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    spec=importlib.util.spec_from_file_location('review_frozen_infra2',TASK/'runner/run.py')
    r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
    planpath=TASK/'runner/plan.json';plan=read(planpath)
    fixture=read(TASK/'runner/start-arm-validation.json')
    binding=read(TASK/'runner/normalized-config-bindings.json')
    checks={
        'scope_and_order':plan['scope']==r.SCOPE and plan['order']==['A','B','C','D','D','C','B','A'],
        'new_ledger51012_and_separate2000':plan['initial_charge_seconds']==51012 and plan['total_precharge_seconds']==2000,
        'all_immutable_file_hashes':all(sha(path)==digest for path,digest in plan['files'].items()),
        'no_stale_metadata':not {'concurrency_change','prospective_total_after_additional_ABBA'} & set(plan),
        'off_compatibility_binding_required':plan['normalized_config_sha256']==binding['normalized_config_sha256_by_configuration']['A'],
        'four_mode_binding_frozen':plan['normalized_config_sha256_by_configuration']==binding['normalized_config_sha256_by_configuration'],
        'fixture_runs_actual_four_start_arm':fixture['passed'] is True and set(fixture['branches'])=={'A','B','C','D'},
        'sixteen_wrong_missing_threshold_negatives':len(fixture['negative_cases'])==16 and all(v['rejected'] for v in fixture['negative_cases']),
        'no_fixture_services_network_or_requests':fixture['services_started']==fixture['network_calls_dispatched']==fixture['new_business_requests']==0,
        'protected_budget_unchanged':plan['protected_seconds']==14640 and plan['C64_separately_pending_seconds']==1000,
        'unchanged634MiB_forecast':plan['initial_eight_arm_forecast_bytes']==664797184,
    }
    for config,branch in fixture['branches'].items():
        v=branch['validation']
        expected=plan['normalized_config_sha256_by_configuration'][config]
        checks[config+'_actual_existing_plan_pass']=v['passed'] and v['plan_existed'] and v['new_binding_passed'] and v['original_normalized_sha256']==expected
        checks[config+'_actual_four_map_read']='plan.normalized_config_sha256_by_configuration.'+config in v['plan_keys_read']
        if config in ('A','C'):checks[config+'_original_compatibility_read']='plan.normalized_config_sha256' in v['plan_keys_read']
        for proc in v['spawns']:
            if proc['role'] not in ('mock','mock-slow'):continue
            argv=proc['argv'];node='mock-a' if proc['role']=='mock' else 'mock-b'
            checks[config+'_'+proc['role']+'_frozen_launch_parameters']=(argv.count('-deterministic-request-seed=true')==1
                and sum(s.startswith('-deterministic-request-seed') for s in argv)==1
                and argv[argv.index('-node-id')+1]==node and argv[argv.index('-rng-seed')+1]=='2026110101'
                and argv[argv.index('-base-latency-ms')+1]==('120' if node=='mock-a' else '240')
                and argv[argv.index('-tpot-ms')+1]==('8' if node=='mock-a' else '16'))
    for i,config in enumerate(plan['order'],1):
        p=read(Path(plan['campaign_root'])/f'a{i:02d}/protocol.json')
        checks[f'arm{i}_whole_protocol']=(p['scope']==r.SCOPE and p['arm_kind']==config and p['routing']=='dynamic'
            and p['plan_sha256']==sha(planpath) and p['new_native_arms']==['gateway'] and p['expected_windows']==1
            and p['labels_sha256']==plan['labels_sha256'] and p['workload_sha256']==plan['input_sha256']
            and p['native_cli_resolved']=={'passed':True,'concurrency':30,'workers':4,'record_processors':2,'duration':60,'offline_only':True})
    r.core.verify_frozen()
    result={'schema':'C30_cache_factorial_infra2_independent_contract_review_v1','passed':all(checks.values()),'checks':checks,
            'plan_sha256':sha(planpath),'fixtures_sha256':sha(TASK/'runner/start-arm-validation.json'),
            'normalized_binding_sha256':sha(TASK/'runner/normalized-config-bindings.json'),
            'runtime_consumers':{
                'actual_off_start_arm':['normalized_config_sha256'],
                'actual_all_start_arm':['normalized_config_sha256_by_configuration.<A|B|C|D>'],
                'frozen_admission':['scope','order','files'],
                'preflight_and_storage':['active_prediction_bytes','closed_arm_bound_bytes','report_reserve_bytes'],
                'whole_native_protocol':['labels_sha256','workload_sha256','prime_requests_each'],
                'full_inventory_factory':['protocol.cache_enabled','protocol.arm_kind'],
                'report':['scope','campaign_root','order','concurrency','workers','record_processors','issue_seconds']},
            'source_changes':'Only new launcher metadata/argument-copy and extra config binding; old frozen files and all business binaries/parser untouched.',
            'failed_prior_scope':'followup first activation failed before native on missing normalized_config_sha256;250s retained, no metric reuse.',
            'limits':'Actual no-process start_arm fixtures are not live readiness/initialization/AIPerf evidence; root must still pass every fresh resource/whole-native gate.',
            'services_started':0,'new_business_requests':0,'ledger_mutated':False}
    output=HERE/'infra2-independent-review.json'
    if output.exists():raise FileExistsError('Preserve earlier independent review')
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'passed':result['passed'],'failed_checks':[k for k,v in checks.items() if not v],'plan_sha256':result['plan_sha256']}))


if __name__=='__main__':main()
