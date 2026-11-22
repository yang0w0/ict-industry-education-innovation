"""Final protocol-adapter review; old review and experiments remain intact."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import marshal
import sys
import types

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
RUNNER = HERE/'runner'
BASE = HERE.parent


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def child(code, name):
    return next(c for c in code.co_consts if isinstance(c, types.CodeType) and c.co_name == name)


def main():
    spec = importlib.util.spec_from_file_location('_final_factorial_review', RUNNER/'run.py')
    runner = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = runner
    spec.loader.exec_module(runner)
    current = runner.run.execute_one.__code__
    compiled = child(compile(runner.SUPERVISOR_SOURCE, current.co_filename, 'exec'), 'execute_one')
    checks = {'effective_supervisor_still_exact': marshal.dumps(current) == marshal.dumps(compiled),
              'all_configurations_gateway': "role = 'gateway'" in runner.SUPERVISOR_SOURCE and "arm='l3'" in runner.SUPERVISOR_SOURCE and "base_name='nt'" in runner.SUPERVISOR_SOURCE,
              'D_collision_absent': "kind=='D'" not in runner.SUPERVISOR_SOURCE and "kind == 'D'" not in runner.SUPERVISOR_SOURCE}
    source = (RUNNER/'verify.py').read_text('utf-8')
    config = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == 'configure')
    replacement = next(n.value.value for n in ast.walk(config) if isinstance(n, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == 'after' for t in n.targets)
                       and isinstance(n.value, ast.Constant))
    original = runner.parent.retained.v3.source.replace("armroot/'c064/nt'", "armroot/'c030/nt'")
    old_population = "    if any(set(x)!=names for x in (exits,processes,starts,prepared)):raise ValueError('Owned process population differs')"
    assert original.count(old_population) == 1
    expected = original.replace(old_population, replacement).replace(
        "first_prepare=min(x['unix_ns'] for x in prepared.values())",
        "first_prepare=min(prepared[name]['unix_ns'] for name in names)")
    cost = runner.checks.FULL_COST.__globals__['cost']
    actual_dual = cost._ACTUAL_DUAL.__code__
    expected_dual = child(compile(expected, actual_dual.co_filename, 'exec'), 'validate_evidence')
    checks['full_lifecycle_exact_delta_only'] = actual_dual == expected_dual and actual_dual.co_filename == expected_dual.co_filename
    for name, snippet in {
        'exact_three_arm_exit_and_six_lifecycle_population': "set(exits)!=names or any(set(x)!=all_names for x in (processes,starts,prepared))",
        'every_dependency_stop_required': 'if set(stops)!=all_names:',
        'dependency_exact_PID_creation': "len({(x['pid'],x['create_time']) for x in (a,b,c)})!=1",
        'dependency_no_forced_or_surviving': "a.get('forced') or a.get('surviving_owned_pids') or a.get('unknown_owned_pids') or not b.get('stopped')",
        'dependency_start_before_stop': "not c['unix_ns']<a['unix_ns']",
        'dependency_not_still_running': 'Exact cache dependency still running',
    }.items():
        checks[name] = snippet in replacement
    for name, snippet in {
        'deterministic_request_mode_unchanged': "argv.count('-deterministic-request-seed=true')!=1",
        'node_port_parameter_identity_unchanged': 'Actual launch does not match observed node/port',
        'actual_status_model_identity_unchanged': 'Actual status/launch deterministic model identity mismatch',
        'original_clock_uncertainty_unchanged': "_UNCERTAINTY_NS(final['arm_elapsed_seconds'])",
        'snapshot_and_stop_order_gate_unchanged': 'Window, launch, snapshots or stop ordering inconsistent',
        'actual_two_node_quiescence_unchanged': 'Final/after/prerun completion population mismatch',
    }.items():
        checks[name] = snippet in original and snippet in expected
    regression = json.loads((RUNNER/'cost-adapter-regression.json').read_text('utf-8'))
    checks['accounting_regression_passed'] = regression.get('passed') is True and regression.get('zero_load') is True
    checks['full_old_population1922_HIT496_Do0'] = regression['full_accounting']['requests_including_primes'] == 1922 and regression['full_accounting']['HIT_Do0_count'] == 496 and regression['full_accounting']['Do_calls'] == 1426
    checks['negative_HIT_Do_rejected'] = regression.get('negative_HIT_with_backend_Do_rejected') is True
    checks['old_nondeterministic_full_still_rejected'] = regression['full_accounting']['historical_reference_new_plan_boundary'] == 'Deterministic workload mode missing'
    checks['off_population1545_Do_preserved'] = regression['off_accounting']['Do_calls'] == 1545
    old = json.loads((HERE/'independent-runner-review.json').read_text('utf-8'))
    review = {'schema': 'C30_factorial_final_cost_protocol_independent_review_v3', 'passed': all(checks.values()),
              'checks': checks, 'parent_review': str(HERE/'independent-runner-review.json'), 'parent_review_sha256': sha(HERE/'independent-runner-review.json'),
              'current_sha256': {str(p): sha(p) for p in (RUNNER/'run.py', RUNNER/'verify.py', RUNNER/'effective-supervisor.py', RUNNER/'preregistration.json', RUNNER/'runner-validation.json', RUNNER/'test-cost-adapters.py', RUNNER/'cost-adapter-regression.json', HERE/'reporting/report.py')},
              'protocol_delta': 'closed.json contains3 arm producers, role/lifecycle contains these3 plusQdrant/embedding/reranker. Require all6 exact identities/stops/no surviving dependencies; apply arm elapsed cross-clock bracket to arm producers, retaining original resolution-derived tolerance.',
              'performance_evidence': 'NONE: old full accounting regression is not a new DG22/full startup/native qualification. Old full still fails new deterministic-request mode gate.',
              'reporting_validation_clarification': str(HERE/'reporting/validation-clarification.md'),
              'forecast_from_previous_review': old['forecast'],
              'new_business_requests': 0, 'ledger_mutated': False,
              'checker_recovery': 'v2 JSON retained: marshal byte inequality was caused by serialization interning/reference topology, while actual code objects compared equal and all flags/names/locations/line tables matched. v3 checks code-object equality plus filename; no runner/cost implementation changed.',
              'limits': 'Static/code-identity review plus existing-data regression; fresh preflight required, no resource gate or correctness threshold relaxed.'}
    output = HERE/'independent-runner-review-v3.json'
    if output.exists():
        raise FileExistsError('Preserve earlier final review')
    output.write_text(json.dumps(review, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    print(json.dumps({'passed': review['passed'], 'failed_checks': [k for k,v in checks.items() if not v], 'new_business_requests': 0}))


if __name__ == '__main__':
    main()
