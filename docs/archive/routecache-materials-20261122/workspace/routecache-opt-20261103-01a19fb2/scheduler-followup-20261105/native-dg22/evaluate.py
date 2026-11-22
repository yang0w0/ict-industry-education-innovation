"""Apply exactly the retained numerical ABBA gate function to DG22 metrics."""
from pathlib import Path
import ast
import csv
import json
import math

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def main():
    source = BASE/'scheduler-c64-20261105-infra2/analyze.py'
    tree = ast.parse(source.read_text('utf-8'))
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('numeric','evaluate')]
    assert len(functions) == 2
    context = {'math':math}
    exec(compile(ast.Module(body=functions,type_ignores=[]), str(source)+'::unchanged-quantitative-gates','exec'), context)
    summary = read(HERE/'SUMMARY.json')
    reg = read(HERE/'preregistration.json')
    source_seal = read(HERE/'source-candidate.json')
    admission = read(HERE/'native-admission.json')
    valid = (admission.get('online_tests_passed') is True and
             source_seal['validation'].get('build_all_exit_code') == 0 and
             source_seal['validation'].get('go_test_all_exit_code') == 0)
    verdict = context['evaluate'](summary, reg, valid)
    # These are existing task correctness requirements, not new performance
    # cutoffs. A configured limit alone is not proof of observed concurrency.
    for arm in summary['arms']:
        if arm.get('observed_read_marker_concurrency', {}).get('peak') != 64:
            verdict['failed_gates'].append(f"arm_{arm['index']}:actual_concurrency_64_unproven")
        init = Path(arm['batch'])/'native/prime/strict-initialization.json'
        if not init.exists() or read(init).get('passed') is not True:
            verdict['failed_gates'].append(f"arm_{arm['index']}:four_initial_requests_no_retry_unproven")
    verdict['main_quantitative_gate_passed'] = not verdict['failed_gates']
    for row in verdict['comparisons']:
        row['DG22_arm'] = row.pop('S1_arm')
        row['DG22'] = row.pop('S1')
    verdict['candidate'] = 'S1-DG22'
    verdict['recommendation'] = ('proceed_to_predeclared_independent_confirmation' if verdict['main_quantitative_gate_passed']
                                 else 'reject_DG22_keep_B24_no_parameter_sweep')
    verdict['retention_note'] = 'Main comparison alone cannot retain DG22; unused-input ABBA confirmation and required integration checks remain.'
    verdict['metric_denominators'] = {'native_RPS':'unchanged AIPerf observation_duration',
                                      'work_throughput':'Mock units/native benchmark_duration',
                                      'TPOT':'arithmetic mean of every native request, no truncation'}
    verdict['noise_limit_failure_not_win'] = 'baseline_P99_noise_exceeds_preregistered_limit' in verdict['failed_gates']
    (HERE/'verdict.json').write_text(json.dumps(verdict,ensure_ascii=False,indent=2)+'\n','utf-8')
    with (HERE/'comparisons.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(verdict['comparisons'][0]) if verdict['comparisons'] else ['no_pairs'])
        writer.writeheader()
        writer.writerows(verdict['comparisons'])
    print(json.dumps({'main_pass':verdict['main_quantitative_gate_passed'],
                      'failed_gates':verdict['failed_gates'], 'baseline':'B24', 'candidate_retained':False}))


if __name__ == '__main__':
    main()
