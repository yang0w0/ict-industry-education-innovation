from pathlib import Path
import json

here=Path(__file__).resolve().parent
pairs={'overlap_oo_controller.py':'overlap_oo_controller_v2.py',
       'overlap_oo_verifier.py':'overlap_oo_verifier_v2.py',
       'overlap_cost_gate.py':'overlap_cost_gate_v2.py','test_overlap_oo.py':'test_overlap_oo_v2.py'}
for before,after in pairs.items():
    target=here/after
    if target.exists():raise RuntimeError('Never overwrite prepared v2 sources')
    text=(here/before).read_text('utf-8')
    for old,new in pairs.items():text=text.replace(old,new)
    for old,new in [('import overlap_cost_gate as','import overlap_cost_gate_v2 as'),
                    ('import overlap_oo_controller as','import overlap_oo_controller_v2 as'),
                    ('import overlap_oo_verifier as','import overlap_oo_verifier_v2 as'),
                    ('from overlap_oo_verifier import','from overlap_oo_verifier_v2 import'),
                    ("ROOT=HERE/'oo-001'","ROOT=HERE/'oo-002'"),
                    ("PLAN=HERE/'oo-plan-v19-r2.json'","PLAN=HERE/'oo-plan-v19-r2-v2.json'"),
                    ('nonscore_c064_native60_semantic_overlap_OO_v19_r2','nonscore_c064_native60_semantic_overlap_OO_v19_r2_v2'),
                    ('semantic_overlap_OO_plan_v19_r2','semantic_overlap_OO_plan_v19_r2_v2'),
                    ('semantic_overlap_native_OO_v19_r2','semantic_overlap_native_OO_v19_r2_v2'),
                    ('-overlap-oo-v19-r2\'', '-overlap-oo-v19-r2-v2\'')]:text=text.replace(old,new)
    with target.open('x',encoding='utf-8',newline='\n') as f:f.write(text)
print(json.dumps({'new_source_files':list(pairs.values()),'old_v1_untouched':True}))
