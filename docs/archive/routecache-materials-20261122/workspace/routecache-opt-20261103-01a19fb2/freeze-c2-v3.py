"""Freeze only the additional C2 protocol; no preflight, native activation or ledger writes."""
import hashlib
import json
from pathlib import Path
import matrix_timed_controller_v3 as c


def freeze():
    plan = c.read(c.BASE / 'matrix-timed-v2-plan.json')
    plan.update(schema='matrix_timed_continuation_plan_v3', scope=c.SCOPE,
                state='offline_source_frozen_no_execution_admission',
                latest_user_instruction='同时测2,4,8,16；原任务不变；每臂60秒。并行实际资源未准入。',
                all_tier_schema=[c.tier(n) for n in c.LEVELS], inherited_charge_floor_seconds=c.INHERITED,
                adapted_runner_sha256_by_C={str(n): hashlib.sha256(c.runner_source(n).encode()).hexdigest() for n in c.LEVELS},
                new_checkpoint_namespace='checkpoint-cNNN-v3.json; stack paths retain consumed-tier protection',
                intended_new_native_tier=2, parallel_runner_added=False,
                old_mainline_unchanged=[1,4,8,16,32,64],
                additional_source_validation={'old_three_checks_log':'matrix-controller-v3-owner-fixtures-v1.log',
                    'gap':'Old three checks missed verifier_v2 range exclusion ofC2. Original WIP/controller/tests retained in prefreeze-range-gap copies; no nativeC2 was activated.',
                    'new_checks':4, 'passed':4, 'new_log':'matrix-controller-v3-root-fixtures-v2.log',
                    'new_log_sha256':c.sha(c.BASE/'matrix-controller-v3-root-fixtures-v2.log'),
                    'change':'New isolated verifier_v3 adds C2 only; prior verifier_v2 bytes/namespace unchanged. Native source/stat/trace/timing unchanged.'})
    for name in ('matrix_timed_controller_v3.py','test_matrix_timed_controller_v3.py',
                 'matrix_timed_verify_v3.py','matrix_workload_v2.py','freeze_c2_v3.py'):
        plan['script_sha256'][name] = c.sha(c.BASE / name)
    c.write_new(c.PLAN, plan)
    protocol = c.prepare(2)
    return {'plan_sha256':c.sha(c.PLAN), 'protocol_sha256':c.sha(c.paths(c.ROOT,2)[2]),
            'tier':protocol['tier'], 'no_new_load_or_charge':True}


if __name__ == '__main__':
    print(json.dumps(freeze(), ensure_ascii=False))
