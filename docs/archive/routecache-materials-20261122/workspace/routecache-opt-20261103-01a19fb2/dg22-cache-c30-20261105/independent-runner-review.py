"""Independent no-load inspection of the effective adapter and admission."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import inspect
import json
import marshal
import sys
import types

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
RUNNER = HERE/'runner'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    spec = importlib.util.spec_from_file_location('_independent_factorial_runner', RUNNER/'run.py')
    runner = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = runner
    spec.loader.exec_module(runner)
    checks = {}
    actual = runner.run.execute_one
    expected_module = compile(runner.SUPERVISOR_SOURCE, actual.__code__.co_filename, 'exec')
    expected = next(v for v in expected_module.co_consts if isinstance(v, types.CodeType) and v.co_name == 'execute_one')
    checks['actual_compiled_supervisor_matches_reviewed_source'] = marshal.dumps(actual.__code__) == marshal.dumps(expected)
    checks['effective_source_file_matches_compiled_text'] = (RUNNER/'effective-supervisor.py').read_text('utf-8').rstrip() == runner.SUPERVISOR_SOURCE.rstrip()
    tree = ast.parse(runner.SUPERVISOR_SOURCE)
    role = [n.value.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
            and any(isinstance(t, ast.Name) and t.id == 'role' for t in n.targets)]
    keywords = [(n.arg, n.value.value) for n in ast.walk(tree) if isinstance(n, ast.keyword) and isinstance(n.value, ast.Constant)]
    checks['all_variants_role_gateway'] = role == ['gateway']
    checks['all_variants_namespace_nt'] = ('base_name', 'nt') in keywords
    checks['all_variants_native_l3'] = ('arm', 'l3') in keywords
    checks['no_legacy_D_direct_branch'] = "kind=='D'" not in runner.SUPERVISOR_SOURCE and "kind == 'D'" not in runner.SUPERVISOR_SOURCE
    checks['actual_globals_are_factorial'] = actual.__globals__['ORDER'] == runner.ORDER and actual.__globals__['graph'] is runner.graph and actual.__globals__['PLAN'] == RUNNER/'plan.json'
    graphs = {}
    for name, (variant, enabled) in runner.VARIANTS.items():
        graph = runner.graph(name)
        expected_sha = '8aa1304ec46cfbe4899cd64700594838aa84dc7d41f3b8d42600e009db1a4001' if variant == 'B24' else '8337d4dfa68ab23ee6bac1430409fa35c4d10c7c7aa32743a36155496aae09e2'
        assets = graph.native.ASSETS
        graphs[name] = {'variant': variant, 'full_cache': enabled, 'assets': len(assets),
                        'gateway_sha256': assets['gateway'][1], 'dependency_assets': sorted(k for k in ('qdrant', 'llama', 'embedding_model', 'reranker_model') if k in assets)}
        checks['binary_and_dependencies_'+name] = assets['gateway'][1] == expected_sha and len(assets) == (9 if enabled else 5)
    execute_text = inspect.getsource(runner.execute)
    admission_text = inspect.getsource(runner.admission)
    checks['activation_requires_explicit_admission_true'] = 'admission(activation=True)' in execute_text and "activation and value.get('root_admitted') is not True" in admission_text
    checks['prepare_preflight_permitted_with_nonactivation_false'] = runner.admission.__defaults__ == (False,) and 'admission()' in inspect.getsource(runner.prepare)
    checks['plan_stop_blocks_activation'] = 'no_further_native_arms' in execute_text and 'raise RuntimeError' in execute_text
    checks['previous_recovery_requires_passed_true'] = "run.read(recovery).get('passed') is True" in execute_text
    preflight = inspect.getsource(runner.parent.preflight)
    checks['continuous30s_prearm13_5GiB'] = runner.parent.PREARM == int(13.5*1024**3) and 'range(7)' in preflight and 'time.sleep(5)' in preflight
    checks['native_start12GiB_runtime7_5GiB'] = runner.parent.NATIVE_START == 12*1024**3 and runner.parent.RUNTIME == int(7.5*1024**3)
    checks['full_dependency_roles_at_native_start'] = "expected |= {'qdrant','embedding','reranker'}" in inspect.getsource(runner.headroom)
    checks['fresh_inventory_and_budget'] = "run.inventory(run.frozen_roots(BASE/'constraints-audit.json'))" in preflight and 'reserved = remaining*250+14640+1000' in preflight
    checks['dispatch_lock_before_preflight_and_charge'] = runner.SUPERVISOR_SOURCE.index('dispatch_guard(SCOPE)') < runner.SUPERVISOR_SOURCE.index('preflight(root') < runner.SUPERVISOR_SOURCE.index("event='LOAD_CHARGED_BEFORE_ACTIVATION'")
    checks['global24GiB_not_lowered'] = runner.run.check.__globals__['LIMITS']['aggregate_early_bytes'] == 24*1024**3
    reg = json.loads((RUNNER/'preregistration.json').read_text('utf-8'))
    checks['preregistered_fourway_order'] = reg['order'] == list(runner.ORDER)
    checks['preregistered_forecast_preserves_inherited_values'] = reg['resource_forecast']['active_prediction_bytes'] == 450*1024**2 and reg['resource_forecast']['closed_arm_bound_bytes'] == 24*1024**2 and reg['resource_forecast']['report_reserve_bytes'] == 16*1024**2
    forecast = 450*1024**2 + 7*24*1024**2 + 16*1024**2
    snapshot = json.loads((HERE/'initial-resource-audit.json').read_text('utf-8'))
    stock = max(snapshot['inventory']['logical_bytes'], snapshot['inventory']['allocated_bytes'])
    projected = stock+forecast
    value = {'schema': 'C30_factorial_effective_runner_independent_review_v1', 'passed': all(checks.values()),
             'checks': checks, 'effective_graphs': graphs,
             'reviewed_sha256': {str(path): sha(path) for path in (RUNNER/'run.py', RUNNER/'verify.py', RUNNER/'effective-supervisor.py', RUNNER/'preregistration.json', HERE/'reporting/report.py')},
             'forecast': {'bytes': forecast, 'basis': reg['resource_forecast']['basis'],
                          'initial_snapshot_stock_bytes': stock, 'stock_plus_forecast_bytes': projected,
                          'limit_bytes': 24*1024**3, 'initial_snapshot_shortfall_bytes': max(0, projected-24*1024**3),
                          'initial_snapshot_admitted': projected < 24*1024**3,
                          'scope': 'Independent arithmetic on earlier snapshot; actual fresh gate remains mandatory, not an execution receipt'},
             'new_business_requests': 0, 'source_or_ledger_mutated': False,
             'limitations': ['Graph import inspects assembly without starting services.', 'Static review does not replace fresh inventory/CPU/disk/memory/MC ownership admission or runtime correctness.',
                             'HIT can select/reserve speculatively; Do=0 and no training must be observed rather than inferred from HIT label.',
                             'No measured DG22/full w4 storage upper bound justifies reducing inherited forecast. Current deficit is an admission failure; no deletion or cross-task intervention performed.']}
    path = HERE/'independent-runner-review.json'
    if path.exists():
        raise FileExistsError('Preserve the existing independent review')
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    print(json.dumps({'passed': value['passed'], 'failed_checks': [k for k, v in checks.items() if not v], 'forecast_bytes': forecast, 'snapshot_shortfall_bytes': value['forecast']['initial_snapshot_shortfall_bytes'], 'new_business_requests': 0}))


if __name__ == '__main__':
    main()
