"""Prospective timed plan after the real count8 native capture passes independent review."""
import hashlib
import json
from pathlib import Path
import matrix_timed_controller_v4 as c
import phase_log_functional_probe_v2 as probe


def freeze():
    common=probe.verify_common()
    root=c.BASE/'phase-log-functional-002'
    checkpoint=c.read(root/'checkpoint.json')
    if checkpoint.get('state')!='complete' or checkpoint.get('completed_windows')!=1:
        raise RuntimeError('Actual count8 probe has not completed')
    review_path=root/'independent-functional-review-v1.json'
    review=c.read(review_path)
    if review.get('accepted') is not True:
        raise RuntimeError('Actual native probe independent acceptance missing')
    batch=root/'batches/phase-log-gateway-8'
    evidence={name:c.read(batch/name) for name in ('native-phase-log-verification.json','independent-verification.json',
             'record-end-observation-verification.json','native-processor-ownership-verification.json')}
    if any(v.get('passed') is not True for v in evidence.values()):
        raise RuntimeError('Actual phase/HTTP/reader/owner probe gates must all pass')
    counter=evidence['native-phase-log-verification.json']['native_counters']
    if (counter['issued'],counter['completed_including_errors'],counter['cancelled'],counter['errors'])!=(8,8,0,0):
        raise RuntimeError('Actual native credit count8/0/0 evidence missing')
    # Independent receipt must bind the actual closed checkpoint, not only readiness.
    if review.get('checkpoint_sha256')!=c.sha(root/'checkpoint.json'):
        raise RuntimeError('Independent native probe receipt does not bind closed checkpoint')
    plan=c.read(c.BASE/'matrix-timed-v3-plan.json')
    plan.update(schema='matrix_timed_continuation_plan_v4',scope=c.SCOPE,
                state='prospective_native60_source_and_real_functional_probe_frozen',
                latest_user_instruction='Original mainline unchanged; native60seconds per arm. Additional parallel2/4/8/16 not admitted by resource gate.',
                all_tier_schema=[c.tier(n) for n in c.LEVELS], inherited_charge_floor_seconds=c.INHERITED,
                script_sha256=dict(common['script_sha256']),native_source_sha256=dict(common['native_source_sha256']),
                adapted_runner_sha256_by_C={str(n):hashlib.sha256(c.runner_source(n).encode()).hexdigest() for n in c.LEVELS},
                original_six_mainline=[1,4,8,16,32,64],supplemental_C2=True,
                new_checkpoint_namespace='checkpoint-cNNN-v4.json; consumed stack directories remain protected',
                terminal_rule='Exactly3 original native PhaseRunner LogRecord messages from a real closed native PID; issued==completed and native credit cancelled/errors0. No inferred counters.',
                capture_config={'PYTHONPATH_first':str(c.PHASE_SHIM),'ROUTECACHE_NATIVE_PHASE_LOG_V1':'1',
                                'original_native_end_observer_v2':True,'native_http_trace_and_metrics_unchanged':True},
                common_source_plan={'path':str(probe.COMMON),'sha256':c.sha(probe.COMMON)},
                real_functional_probe={'root':str(root),'checkpoint_sha256':c.sha(root/'checkpoint.json'),
                    'review_path':str(review_path),'review_sha256':c.sha(review_path),
                    'protocol_sha256':c.sha(root/'protocol.json'),'formal_pairs_added':0,
                    'evidence_sha256':{name:c.sha(batch/name) for name in evidence}},
                owner_tests={'tap':8,'parent_gate':6,'controller_v4':5,'whole_population_v4':8,
                             'probe_v2':11,'probe_v2_independent':8,'real_native_probe_requests':8},
                prior_failures_retained=['matrix-001/checkpoint-c008.json','phase-log-functional-001/checkpoint.json'],
                old_C8_not_promoted=True,formal_pairs_added=0)
    for relative in ('phase-log-common-source-plan-v2.json','freeze_matrix_v4_plan.py'):
        plan['script_sha256'][relative]=c.sha(c.BASE/relative)
    c.write_new(c.PLAN,plan)
    c.verify_plan()
    return {'plan_sha256':c.sha(c.PLAN),'real_probe_review_sha256':c.sha(review_path),'no_new_load':True}


if __name__=='__main__':
    print(json.dumps(freeze()))
