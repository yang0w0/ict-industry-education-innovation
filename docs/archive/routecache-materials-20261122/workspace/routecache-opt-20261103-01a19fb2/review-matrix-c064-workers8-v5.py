"""Minimal offline prospective worker8/extra-headroom review; no resource scan or load."""
import ast
from contextlib import nullcontext
import hashlib
import inspect
import json
from pathlib import Path
import types
from unittest.mock import patch,Mock
import matrix_timed_controller_v5 as v
import matrix_timed_verify_v5 as verify
import phase_log_functional_probe_v2 as probe


def function_ast(source,name):
    node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name==name)
    for n in ast.walk(node):
        if isinstance(n,ast.ImportFrom) and n.module=='matrix_timed_verify_v5':n.module='matrix_timed_verify_v4'
    return ast.dump(node)


def main():
    c=v.c;ledger=v.parent.sha(v.BASE/'load-ledger.jsonl')
    plan=v.verify_plan();protocol,g=c.verify_frozen(64,v.ROOT)
    protocol_path=v.ROOT/'protocol-c064-workers8-v5.json'
    assert v.parent.sha(v.PLAN)=='86d7b32a27ef7188f203dcdeed7957a1a04e1c12e4241183dcf0b6757d85432f'
    assert v.parent.sha(protocol_path)=='7ae471dff3802b92bacbb65111524f2eff6cfaf930d54a5864551df3cb80965f'
    assert c.LEVELS==(64,) and c.roles(64)==('direct','gateway')
    assert c.ROOT==v.ROOT and c.ROOT!=v.parent.ROOT
    assert c.tier(64)=={'C':64,'workers':8,'record_processors':4,'cap':6000,'duration':60,'grace':120}
    assert protocol['new_native_arms']==['direct','gateway'] and protocol['capacity']==1024 and protocol['expected_windows']==2
    assert protocol['arm_prediction_bytes']==450*1024**2 and protocol['new_native_prediction_bytes']==900*1024**2
    assert protocol['arm_charge_seconds']==250 and protocol['formal_hold_seconds']==14640
    assert protocol['native_start_headroom_bytes']==v.HEADROOM==12*1024**3
    assert protocol['score_eligible'] is False and plan['failed_worker16_pair_reused'] is False
    runtime=probe.verify_runtime_graph(protocol,g)
    cli=c.validate_cli(protocol['native_cli'],64)
    assert (cli['workers'],cli['record_processors'],cli['phase']['requests'],cli['phase']['concurrency'],cli['phase']['duration'],cli['phase']['grace_period'])==(8,4,6000,64,60,120)
    bad=protocol['native_cli'].copy();bad[bad.index('--workers-max')+1]='16'
    try:c.validate_cli(bad,64)
    except RuntimeError:pass
    else:raise AssertionError('Old worker16 command accepted')
    for name in ('requests.jsonl','labels.jsonl','workload-audit.json'):
        assert (v.ROOT/'data/c064'/name).read_bytes()==(v.parent.ROOT/'data/c064'/name).read_bytes()
    assert c.data_binding(v.ROOT/'data/c064',64)['cohorts']=={'NEW':3000,'REPEAT':3000}
    old=(v.BASE/'matrix_timed_controller_v4.py').read_text('utf-8');adapted=v.adapted_source()
    for name in ('graph','execute','preflight','processor_links','validate_cli'):
        assert function_ast(old,name)==function_ast(adapted,name),name
    runner=v.runner_source(64);insertion='            _NATIVE_START_HEADROOM(root, out / "native-start-headroom.json")\n'
    assert runner.count(insertion)==1 and runner.replace(insertion,'')==v._runner_source(64)
    assert insertion+'            proc = subprocess.Popen(' in runner
    assert "sample['available_memory_bytes'] < LIMITS['memory_floor_bytes'] + LIMITS['next_action_memory_reserve_bytes']" in runner
    assert c.local_runner.__globals__['require_headroom'] is v.require_headroom
    worker_before=inspect.getsource(verify.prior.verify)
    assert verify.worker_source().replace("('--workers-max','8')","('--workers-max',str(min(concurrency,16)))")==worker_before
    assert v.headroom_value(v.HEADROOM)['admitted'] is True and v.headroom_value(v.HEADROOM-1)['admitted'] is False
    assert v.headroom_value(True)['admitted'] is False
    # No fixture tree: force a preflight headroom rejection through the real inherited execute.
    # All potentially mutating writer/admission functions below are intercepted in memory.
    events=Mock();writes=[]
    fake=types.SimpleNamespace(bench=types.SimpleNamespace(dispatch_guard=lambda *_:nullcontext(),event=events))
    with patch.object(c,'graph',return_value=fake),patch.object(v,'_preflight',return_value={'remaining_arms':2}), \
         patch.object(c.psutil,'virtual_memory',return_value=types.SimpleNamespace(available=v.HEADROOM-1)), \
         patch.object(v.parent,'write_new',side_effect=lambda path,value:writes.append((str(path),value))), \
         patch.object(c,'write_new',side_effect=AssertionError('Dispatch must not be written before admitted headroom')):
        try:c.execute(64,v.ROOT)
        except RuntimeError as error:assert str(error)=='Prospective12GiB native startup headroom denied'
        else:raise AssertionError('Low headroom dispatched')
    assert len(writes)==1 and writes[0][1]['admitted'] is False;events.assert_not_called()
    assert not (v.ROOT/'c064').exists() and not (v.ROOT/'dispatch-c064-workers8-v5.json').exists()
    assert v.parent.sha(v.BASE/'load-ledger.jsonl')==ledger
    result={'accepted':True,'scope':'prospective_new_both_arm_C64_worker_max8_v5_only',
        'protocol_sha256':v.parent.sha(protocol_path),'plan_sha256':v.parent.sha(v.PLAN),
        'source_sha256':v.parent.sha(Path(v.__file__)),'verifier_sha256':v.parent.sha(Path(verify.__file__)),
        'test_sha256':v.parent.sha(v.BASE/'test_matrix_timed_controller_v5.py'),'review_script_sha256':v.parent.sha(Path(__file__)),
        'parent_source_sha256':v.PARENT_SHA,'parent_plan_sha256':v.PARENT_PLAN_SHA,
        'verified_original_and_new_script_bindings':len(plan['script_sha256']),'verified_native_source_bindings':len(plan['native_source_sha256']),
        'real_cli_resolved':cli,'runtime':runtime,'frozen_data':protocol['data'],
        'unchanged_inherited_function_AST':['graph','execute_except_verifier_import','preflight_body','processor_links','validate_cli'],
        'headroom_checks':{'preflight_before_charge_live_low_rejection_test':True,'immediately_before_native_Popen_exact_single_insertion':True,'required_bytes':v.HEADROOM,'original_live_7_5GiB_guard_unchanged':True},
        'verifier_change':'Pinned v4/phase/native/raw/trace/SSE gates; only C64 scope and required workers-max8 launch flag expectation changed. Original metrics/export/timing/native package unchanged.',
        'failure_and_charge_preservation':plan['retained_failed_C64_sha256'],
        'original_failed_D_not_reused':True,'new_roles':['direct','gateway'],'planned_charge_seconds':500,'protected_formal_hold_seconds':14640,
        'resource_hypothesis':'Worker-max8 may reduce client memory; previous failure cause is unassigned and D/O initial memory differed.12GiB is an additional prospective headroom rule, not a relaxed original safeguard or performance guarantee.',
        'no_global_inventory_fixture_service_preflight_or_load':True,'ledger_sha256_unchanged':ledger,
        'formal_acceptance':False,'remaining':'Root fresh resource/budget admission and both new full60s arms with all original whole-population phase/HTTP/SSE/marker/processor/PID/source/resource gates.'}
    target=v.ROOT/'controller-review-c064-workers8-v5.json';v.parent.write_new(target,result)
    print(json.dumps({'accepted':True,'review_sha256':v.parent.sha(target),'protocol_sha256':v.parent.sha(protocol_path)}))


if __name__=='__main__':main()
