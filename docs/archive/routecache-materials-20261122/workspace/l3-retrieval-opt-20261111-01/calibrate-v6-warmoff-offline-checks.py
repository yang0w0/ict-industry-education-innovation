"""Warmoff candidate narrow offline checks; no Go, HTTP, future data or input mutation."""
import ast
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

OUT=Path(__file__).resolve().parent;EPOCH=OUT/'epoch-v6'
script=OUT/'calibrate_v6_warmoff.py';base_script=OUT/'calibrate_v6.py'
tree=ast.parse(script.read_text(encoding='utf-8'));base_tree=ast.parse(base_script.read_text(encoding='utf-8'))
compile(script.read_text(encoding='utf-8'),str(script),'exec')
spec=importlib.util.spec_from_file_location('warmoff_pure',script);candidate=importlib.util.module_from_spec(spec);spec.loader.exec_module(candidate)
checks=[]
def check(name,condition):
    if not condition:raise AssertionError(name)
    checks.append(dict(name=name,passed=True))

base=json.loads((EPOCH/'PROTOCOL.json').read_text(encoding='utf-8'))
child=json.loads((EPOCH/'PROTOCOL-WARMOFF.json').read_text(encoding='utf-8'))
amendment=json.loads((EPOCH/'AMENDMENT-WARMOFF.json').read_text(encoding='utf-8'))
frozen=json.loads((EPOCH/'SOURCE-FROZEN.json').read_text(encoding='utf-8'))
expected=copy.deepcopy(base);expected['fixed_runtime_options']['disable_vector_snapshot_warm']=True
check('child_changes_only_one_protocol_option',child==expected and base['fixed_runtime_options']['disable_vector_snapshot_warm'] is False)
check('base_protocol_bound_to_frozen_Go',candidate.sha(EPOCH/'PROTOCOL.json')==frozen['protocol_sha256']==amendment['base_protocol_sha256'])
check('child_protocol_SHA_bound',candidate.sha(EPOCH/'PROTOCOL-WARMOFF.json')==amendment['child_protocol_sha256'])
check('source_freeze_SHA_bound',candidate.sha(EPOCH/'SOURCE-FROZEN.json')==amendment['source_freeze_sha256'])
check('same_binary_and_source_inventory',amendment['binary_sha256']==frozen['binary_sha256'] and amendment['source_inventory_sha256']==frozen['source_inventory_sha256'])
check('original_qualification_unchanged',candidate.sha(base_script)==amendment['base_qualification_sha256'])
check('child_constant_is_only_warmoff_profile',candidate.fixed_options(child)==dict(base['fixed_runtime_options'],disable_vector_snapshot_warm=True))
original_functions={node.name:ast.dump(node,include_attributes=False) for node in base_tree.body if isinstance(node,ast.FunctionDef)}
child_functions={node.name:ast.dump(node,include_attributes=False) for node in tree.body if isinstance(node,ast.FunctionDef)}
for name in original_functions.keys()-{'main'}:
    check('unchanged_base_function_'+name,child_functions[name]==original_functions[name])
main=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='main')
check('original_live_stage_calls_not_expanded',sum(isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='execute_case' for node in ast.walk(main))==2)
check('strict_C1_checker_still_enabled',any(isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
    and node.func.attr=='quality_checks' and any(kw.arg=='serial' and isinstance(kw.value,ast.Constant) and kw.value.value is True for kw in node.keywords) for node in ast.walk(main)))
gate=next(node for node in ast.walk(main) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='dict'
    and {'quality_file','runtime_cases','evidence_files'}.issubset({kw.arg for kw in node.keywords}))
check('strict_C64_target_not_forged',any(kw.arg=='target_reached' and isinstance(kw.value,ast.Constant) and kw.value.value is False for kw in gate.keywords))
check('parent_failure_is_evidence_only_no_prior_gate',not any(kw.arg in {'prior_gate_file','parent_gate_file'} for kw in gate.keywords))
text=script.read_text(encoding='utf-8')
for name in ['CALIBRATION-GATE-WARMOFF.json','selected-profile-warmoff.json','best-config-warmoff.json','v6-cal-warmoff']:
    check('distinct_output_'+name,name in text)
check('isolated_awake_helper_locked','awake_run_v6.py' in candidate.HELPERS)
check('active_awake_not_parent_evidence','epoch-v6/awake-run.json' not in amendment['parent_failure_evidence_sha256'])
check('archived_failed_awake_is_evidence','epoch-v6/awake-calibration-original-failed.json' in amendment['parent_failure_evidence_sha256'])
for name,expected_sha in amendment['parent_failure_evidence_sha256'].items():
    check('parent_evidence_SHA_'+name,candidate.sha(candidate.safe_path(OUT,name))==expected_sha)
check('actual_lineage_preflight',candidate.verify_warmoff_lineage()==amendment)
check('no_old_Gate_created',not any((EPOCH/name).exists() for name in ('CALIBRATION-GATE.json','selected-profile.json','best-config.json')))
check('causal_limits_recorded','does not prove' in amendment['causal_limit'] and 'unmeasured latency gain' in amendment['causal_limit'])

result=dict(state='PASS_NARROW_OFFLINE_ONLY',code_sha256=candidate.sha(script),child_protocol_sha256=candidate.sha(EPOCH/'PROTOCOL-WARMOFF.json'),
    amendment_sha256=candidate.sha(EPOCH/'AMENDMENT-WARMOFF.json'),count=len(checks),checks=checks,
    HTTP_requests=0,Go_commands=0,future_query_contents_parsed=0,source_or_base_protocol_or_old_qualification_modified=False,
    service_helpers_imported=False)
(EPOCH/'calibrate-v6-warmoff-static-checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({key:result[key] for key in ['state','count','code_sha256','child_protocol_sha256','amendment_sha256','HTTP_requests','Go_commands','future_query_contents_parsed']}))
