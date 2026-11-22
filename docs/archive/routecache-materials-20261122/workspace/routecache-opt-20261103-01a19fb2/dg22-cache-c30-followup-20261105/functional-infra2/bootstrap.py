"""Fresh infra2 scope: same frozen functionality, short owned disk namespace."""
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/'functional'
PINNED=PARENT/'bootstrap.py'
if hashlib.sha256(PINNED.read_bytes()).hexdigest()!='803889ed2311498598493d77239caed42c9f46faed751c124c242eacbf0da1d6':
    raise RuntimeError('Preserved first-attempt bootstrap changed')


def _check_path_witness():
    value=json.loads((HERE/'path-witness.json').read_text('utf-8'))
    storage=BASE/'pf30v2/native-stack/dependencies/qdrant-storage'
    if len(str(storage).encode('utf-16-le'))//2!=value['new_storage_utf16_units']:
        raise RuntimeError('Short storage namespace differs from pre-load witness')
    for prefix in ('test_o_','test_p_'):
        name=prefix+'0'*12
        candidate=storage/'collections'/name/value['successful_deep_relative_suffix']
        length=len(str(candidate).encode('utf-16-le'))//2
        if length>value['successful_deep_utf16_units'] or length>=260:
            raise RuntimeError('New deep namespace exceeds actual successful path-length witness')


SOURCE=PINNED.read_text('utf-8')
for before,after in (
    ("SCOPE='C30_original_patched_parser_real_dependencies_C1_functional_v1'",
     "SCOPE='C30_original_patched_parser_real_dependencies_C1_functional_infra2_v1'"),
    ("LIVE=HERE/'live'","LIVE=BASE/'pf30v2'"),
    ("PARSER=FOLLOWUP/'parser'","PARSER=FOLLOWUP/'parser'\nBUILDS_ROOT=FOLLOWUP/'functional/builds'"),
    ("executable.is_relative_to(HERE/'builds')","executable.is_relative_to(BUILDS_ROOT)"),
    ("collection='test_c30_function_'+variant+'_'+secrets.token_hex(6)",
     "collection=('test_o_' if variant=='original' else 'test_p_')+secrets.token_hex(6)"),
    ('def protocol_check():','def protocol_check():\n    _check_path_witness()'),
    ("files=[Path(__file__),HERE/'output_budget.py'",
     "files=[Path(__file__),HERE/'path-witness.json',HERE/'namespace-diagnosis.json',"
     "PARENT/'bootstrap.py',PARENT/'output_budget.py',PARENT/'execute-approved.py',"
     "PARENT/'test_bootstrap_budget.py',PARENT/'review-bootstrap-consumers.py',HERE/'output_budget.py'"),
):
    if SOURCE.count(before)!=1:raise RuntimeError('Exact namespace-only adapter anchor drift: '+before)
    SOURCE=SOURCE.replace(before,after)
exec(compile(SOURCE,str(PINNED)+'::fresh-infra2-short-owned-namespace','exec'),globals())
