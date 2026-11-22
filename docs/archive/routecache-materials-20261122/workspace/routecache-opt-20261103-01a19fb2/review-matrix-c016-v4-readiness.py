"""Read-only C16 prospective readiness review. No preflight, service or native load."""
from pathlib import Path
import ast
import inspect
import json
import matrix_timed_controller_v4 as c
import matrix_timed_controller_v2 as old
import phase_log_functional_probe_v2 as probe


def node(module,name):
    tree=ast.parse(inspect.getsource(getattr(module,name)))
    for entry in ast.walk(tree):
        if isinstance(entry,ast.ImportFrom) and entry.module=='matrix_timed_verify_v4':entry.module='matrix_timed_verify_v2'
    return ast.dump(tree)


def main():
    C=16;root,data,protocol_path=c.paths(c.ROOT,C)
    ledger=c.sha(c.BASE/'load-ledger.jsonl')
    common=probe.verify_common();plan=c.verify_plan();protocol,g=c.verify_frozen(C,root)
    assert c.sha(c.PLAN)=='85b780b96f1540d5ed9481d88b65693ff330ecf1761e80f99ae2e59cf645083c'
    assert c.tier(C)=={'C':16,'workers':16,'record_processors':4,'cap':6000,'duration':60,'grace':120}
    assert protocol['new_native_arms']==['direct','gateway'] and protocol['capacity']==1024
    assert protocol['arm_prediction_bytes']==450*1024**2 and protocol['new_native_prediction_bytes']==900*1024**2
    assert protocol['arm_charge_seconds']==250 and protocol['formal_hold_seconds']==14640
    assert protocol['score_eligible'] is False and protocol['formal_acceptance'] is False
    assert protocol['prime_requests_each']==4
    assert protocol['performance_failure_stops_matrix'] is False and protocol['integrity_or_resource_failure_stops_matrix'] is True
    assert c.data_binding(data,C)['cohorts']=={'NEW':3000,'REPEAT':3000}
    cli=c.validate_cli(protocol['native_cli'],C)
    assert (cli['phase']['requests'],cli['phase']['concurrency'],cli['phase']['duration'],cli['phase']['grace_period'])==(6000,16,60,120)
    assert (cli['workers'],cli['record_processors'])==(16,4)
    assert node(c,'graph')==node(old,'graph')
    assert node(c,'execute')==node(old,'execute')
    assert node(c,'processor_links')==node(old,'processor_links')
    source=inspect.getsource(c.execute)
    assert 'preflight(c,root);protocol,g=verify_frozen(c,root)' in source
    assert 'stack=g.Stack(' in source
    runtime=probe.verify_runtime_graph(protocol,g)
    accepted=plan['real_functional_probe'];probe_root=Path(accepted['root'])
    review=c.read(accepted['review_path'])
    assert accepted['review_sha256']==c.sha(Path(accepted['review_path'])) and review['accepted'] is True
    assert accepted['checkpoint_sha256']==review['checkpoint_sha256']==c.sha(probe_root/'checkpoint.json')
    assert accepted['protocol_sha256']==review['protocol_sha256']==c.sha(probe_root/'protocol.json')
    counter=review['native_counters']
    assert (counter['issued'],counter['completed_including_errors'],counter['cancelled'],counter['errors'])==(8,8,0,0)
    for name,digest in accepted['evidence_sha256'].items():assert c.sha(probe_root/'batches/phase-log-gateway-8'/name)==digest
    for source_review in common['accepted_reviews_sha256']:
        assert c.read(source_review)['accepted'] is True
    assert c.LEVELS==(1,2,4,8,16,32,64) and plan['original_six_mainline']==[1,4,8,16,32,64]
    assert not (root/f'dispatch-{c.tag(C)}.json').exists()
    assert not (root/f'checkpoint-{c.tag(C)}.json').exists()
    assert not (root/'c016').exists()
    assert not any((root/'batches'/f'c016-{role}').exists() for role in ('direct','gateway'))
    assert c.sha(c.BASE/'load-ledger.jsonl')==ledger
    receipt={
        'accepted':True,'scope':'prospective_exact_C16_native60_v4_direct_then_gateway_only',
        'at_utc':c.utc(),'protocol_sha256':c.sha(protocol_path),'plan_sha256':c.sha(c.PLAN),
        'source_sha256':c.sha(Path(c.__file__)),'verifier_sha256':c.sha(c.BASE/'matrix_timed_verify_v4.py'),
        'review_script_sha256':c.sha(Path(__file__)),'common_source_plan_sha256':c.sha(probe.COMMON),
        'actual_functional_probe_review_sha256':c.sha(Path(accepted['review_path'])),
        'actual_functional_probe_checkpoint_sha256':accepted['checkpoint_sha256'],
        'verified_source_scripts':len(plan['script_sha256']),'verified_native_bindings':len(plan['native_source_sha256']),
        'runtime':runtime,'tier':c.tier(C),'native_CLI_resolved':cli,'data':protocol['data'],
        'controlflow_AST_equal_to_previously_reviewed_v2':{'graph':True,'execute_except_verifier_import':True,'processor_ownership':True},
        'runtime_graph_proof':'Actual verify_frozen returned graph selects canonicalc692; execute consumes that returned graph for Stack, charge and services.',
        'phase_capture':'New opt-in passive LogRecord factory plus exact original3phase messages; native issued/completed/cancel/error counters retained. Full raw/HTTP/SSE/marker/processor gates remain mandatory.',
        'budget':{'forecast_pair_bytes':900*1024**2,'charge_each':250,'planned_pair_charge':500,'formal_hold_unchanged':14640},
        'conditions':'Root must pass fresh resource/budget admission for both arms; per-arm gates after full drain, allPIDctime closure, original source hashes and all issued UUIDs required. Resource/integrity failure stops further dispatch.',
        'native_duration_is_exploratory_60_seconds':True,'formal_600_second_pairs_added':0,
        'performance_or_formal_qualification':False,'actual_native_load_or_preflight_run_by_reviewer':False,
        'ledger_sha256_before_after':ledger,'old_failures_unchanged':True,
    }
    output=root/'controller-review-c016-v4.json';c.write_new(output,receipt)
    print(json.dumps({'accepted':True,'review_sha256':c.sha(output),'protocol_sha256':c.sha(protocol_path),'plan_sha256':c.sha(c.PLAN)}))


if __name__=='__main__':main()
