from pathlib import Path
import hashlib
import json

here=Path(__file__).resolve().parent
base=here.parent.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
failed=here/'oo-002'
diagnosis=here/'OO-V2-DEPLOYMENT-DIAGNOSIS-v3.json'
source=here/'overlap_oo_controller_v2.py'
target=here/'overlap_oo_controller_v3.py'
test=here/'test_overlap_oo_v3.py'
if target.exists() or test.exists() or diagnosis.exists():raise RuntimeError('Keep all previous v3 preparation')
stock=[failed/'c064/nt/dependencies/qdrant-storage']
paths=[p for root in stock for p in root.rglob('*')]
longest=max(paths,key=lambda p:len(str(p)))
newroot=base/'t-01a1a514/o3'
bindings=[source,here/'oo-plan-v19-r2-v2.json',failed/'protocol-c064-overlap-oo-v19-r2-v2.json',
          failed/'checkpoint-c064-overlap-oo-v19-r2-v2.json',
          failed/'c064/nt/aux-http-errors/000005.body',failed/'c064/nt/aux-http-errors/000005.json',
          failed/'c064/nt/dependencies/qdrant.yaml',failed/'c064/nt/dependencies/qdrant.stdout.log.gz',
          failed/'c064/nt/lifecycle.jsonl']
value={'schema':'OO_v2_deployment_failure_v3_prospective_repair','v2_state':'INCOMPLETE_SETUP_0_OF_2_RETAINED_250_SECONDS',
    'observed_error':'PUT collection HTTP500 / Windows os error3; Qdrant log does not identify exact failing filename.',
    'long_path_hypothesis':'Supported candidate cause, not a proved root cause; generated temporary filename not observed.',
    'longest_existing_path':str(longest),'longest_existing_path_characters':len(str(longest)),
    'old_ROOT_characters':len(str(failed)),'new_ROOT_characters':len(str(newroot)),
    'prior_success_ROOT_characters':len(str(base/'matrix-w8-001')),
    'characters_removed':len(str(failed))-len(str(newroot)),
    'freshness_defect':'The inherited execute base_name selector tests direct; both O/O roles resolve nt. Existing constructor target.exists() would reject the second role, not silently reuse its DB.',
    'repair':'New short chat-owned ROOT plus explicit control->nc/treatment->nt at actual execution construction call; unchanged candidate/cost verifier/Qdrant settings/Mock/workload/resources.',
    'charge_floor_seconds':38012,'protected_hold_seconds':14640,'native_load_in_old_attempt':False,
    'old_source_and_failure_sha256':{str(p.relative_to(base)).replace('\\','/'):sha(p) for p in bindings},
    'new_load_or_service_started':False,'old_artifacts_moved_or_rewritten':False}
with diagnosis.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
text=source.read_text('utf-8')
changes={"ROOT=HERE/'oo-002'":"ROOT=BASE/'t-01a1a514/o3'",
 "PLAN=HERE/'oo-plan-v19-r2-v2.json'":"PLAN=HERE/'oo-plan-v19-r2-v3.json'",
 'nonscore_c064_native60_semantic_overlap_OO_v19_r2_v2':'nonscore_c064_native60_semantic_overlap_OO_v19_r2_v3',
 'semantic_overlap_OO_plan_v19_r2_v2':'semantic_overlap_OO_plan_v19_r2_v3',
 'semantic_overlap_native_OO_v19_r2_v2':'semantic_overlap_native_OO_v19_r2_v3',
 '-overlap-oo-v19-r2-v2\'':'-overlap-oo-v19-r2-v3\'',
 "'overlap_oo_controller_v2.py'":"'overlap_oo_controller_v3.py'",
 "'test_overlap_oo_v2.py'":"'test_overlap_oo_v3.py'",
 'INHERITED=37762':'INHERITED=38012',
 "'HOLD,CHARGE,INHERITED=14640,250,37762'":"'HOLD,CHARGE,INHERITED=14640,250,38012'",
 'Expected inherited37762':'Expected inherited38012',
 "ROOT.mkdir();data=ROOT/'data/c064';data.mkdir(parents=True)":"ROOT.parent.mkdir(exist_ok=True);ROOT.mkdir();data=ROOT/'data/c064';data.mkdir(parents=True)"}
for before,after in changes.items():
    if before not in text:raise RuntimeError('v3 expected anchor missing:'+before)
    text=text.replace(before,after)
anchor="        'matrix_native_timed_tier_v5':'semantic_overlap_native_OO_v19_r2_v3',"
addition=anchor+"\n        \"base_name='nc' if role=='direct' else 'nt'\":\"base_name='nc' if role=='control' else 'nt'\","
if text.count(anchor)!=1:raise RuntimeError('v3 actual execution selector anchor missing')
text=text.replace(anchor,addition)
with target.open('x',encoding='utf-8',newline='\n') as f:f.write(text)
with test.open('x',encoding='utf-8',newline='\n') as f:f.write((here/'test_overlap_oo_v2.py').read_text('utf-8').replace('import overlap_oo_controller_v2 as controller','import overlap_oo_controller_v3 as controller'))
print(json.dumps({'controller':str(target),'new_ROOT':str(newroot),'diagnosis_sha256':sha(diagnosis)}))
