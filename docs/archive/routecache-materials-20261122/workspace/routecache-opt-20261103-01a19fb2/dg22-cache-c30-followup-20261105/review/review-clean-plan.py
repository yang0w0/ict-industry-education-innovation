"""Independent final frozen metadata/implementation check; no activation."""
from pathlib import Path
import hashlib
import importlib.util
import json
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TASK = HERE.parent
BASE = TASK.parent


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def main():
    module_path = TASK/'runner/run.py'
    spec = importlib.util.spec_from_file_location('independent_clean_runtime',module_path)
    r = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(r)
    plan_path = TASK/'runner/plan.json'
    plan = read(plan_path)
    checks = {'scope':plan['scope'] == r.SCOPE,
              'no_stale_C64_or_budget_fields':not {'concurrency_change','prospective_total_after_additional_ABBA'} & set(plan),
              'planned_geometry':tuple(plan[k] for k in ('concurrency','workers','record_processors','issue_seconds')) == (30,4,2,60),
              'order':plan['order'] == list(r.ORDER),
              'ledger_snapshot50762_reserved2000':plan['initial_charge_seconds'] == 50762 and plan['total_precharge_seconds'] == 2000,
              'protected_and_separate_C64':plan['protected_seconds'] == 14640 and plan['C64_separately_pending_seconds'] == 1000,
              'original_forecast634MiB':plan['initial_eight_arm_forecast_bytes'] == 664797184,
              'resource_gates_unchanged':tuple(plan[k] for k in ('prearm_stable_memory_bytes','native_start_memory_bytes','runtime_memory_bytes')) == (int(13.5*1024**3),12*1024**3,int(7.5*1024**3)),
              'all_frozen_files_match':all(sha(p) == digest for p,digest in plan['files'].items()),
              'new_verifier_frozen':str(TASK/'review/verify-hit-provenance.py') in plan['files'],
              'new_report_frozen':str(TASK/'reporting/report.py') in plan['files'],
              'effective_gates_scope':r.core.checks.SCOPE == r.SCOPE,
              'all_gateway_effective_supervisor':"role = 'gateway'" in r.core.SUPERVISOR_SOURCE and "arm='l3'" in r.core.SUPERVISOR_SOURCE and "base_name='nt'" in r.core.SUPERVISOR_SOURCE,
              'supervisor_no_direct_D_branch':"kind=='D'" not in r.core.SUPERVISOR_SOURCE and "kind == 'D'" not in r.core.SUPERVISOR_SOURCE,
              'effective_compiled_graph_binding':r.core.run.execute_one.__globals__['graph'] is r.core.graph and r.core.run.execute_one.__globals__['ORDER'] == r.ORDER,
              'native_no_activation_yet':not any((r.CAMPAIGN/f'a{i:02d}/dispatch.json').exists() for i in range(1,9)),
              'HIT_negative_tests_passed':read(TASK/'review/HIT-verifier-validation.json')['passed'] is True,
              'report_smoke_passed':read(TASK/'reporting/report-validation.json')['passed'] is True,
              'clean_metadata_fixture_passed':read(TASK/'runner/clean-prepare-validation.json')['passed'] is True}
    for i,config in enumerate(r.ORDER,1):
        protocol = read(r.CAMPAIGN/f'a{i:02d}/protocol.json')
        cli = protocol['native_cli_resolved']
        checks[f'arm{i}_protocol'] = (protocol['routing'] == 'dynamic' and protocol['arm_kind'] == config
            and protocol['runtime_variant'] == r.core.VARIANTS[config][0]
            and protocol['cache_enabled'] == r.core.VARIANTS[config][1]
            and protocol['new_native_arms'] == ['gateway'] and protocol['expected_windows'] == 1
            and protocol['plan_sha256'] == sha(plan_path) and cli['passed'] is True
            and tuple(cli[k] for k in ('concurrency','workers','record_processors','duration')) == (30,4,2,60))
    for key,info in read(r.core.runtime_path).items():
        checks['runtime_binary_'+key] = sha(info['path']) == info['sha256']
    # Runs original immutable-file verification and graph construction only.
    r.core.verify_frozen()
    result = {'schema':'C30_clean_followup_independent_review_v1','passed':all(checks.values()),'checks':checks,
              'plan_sha256':sha(plan_path),'new_business_requests':0,'services_started':0,'ledger_mutated':False,
              'limits':'Offline implementation/metadata review only. Root alone activates each250s arm after fresh original gates. HIT actual-use replay correctness separate from missing-opportunity prearrival proof; global accepted training counts remainUNKNOWN without a frozen public endpoint.'}
    output = HERE/'clean-plan-independent-review.json'
    if output.exists():
        raise FileExistsError('Preserve prior independent review')
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'passed':result['passed'],'failed_checks':[k for k,v in checks.items() if not v], 'plan_sha256':result['plan_sha256']}))


if __name__ == '__main__':
    main()
