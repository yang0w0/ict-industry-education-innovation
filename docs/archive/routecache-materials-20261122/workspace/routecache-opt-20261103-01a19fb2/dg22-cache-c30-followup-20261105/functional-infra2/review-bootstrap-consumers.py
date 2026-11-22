"""Reuse the retained actual-consumer fixture with infra2 namespace hooks only."""
from pathlib import Path
import hashlib
import json

_HERE=Path(__file__).resolve().parent
_PIN=_HERE.parent/'functional/review-bootstrap-consumers.py'
if hashlib.sha256(_PIN.read_bytes()).hexdigest()!='773a6a8cdd67f699a6219d30b98005a67da22efdc875e1a109d8900fcac448af':
    raise RuntimeError('Preserved actual-consumer fixture changed')
_SOURCE=_PIN.read_text('utf-8')
for _before,_after in (
    ("build_receipt=HERE/'builds/build-receipt.json'","build_receipt=HERE.parent/'functional/builds/build-receipt.json'"),
    ("def main():\n", "def main():\n    assert b.LIVE==b.BASE/'pf30v2' and not b.LIVE.exists()\n    b._check_path_witness()\n"),
    ("shutil.copyfile(HERE/'output_budget.py',root/'output_budget.py')",
     "shutil.copyfile(HERE.parent/'functional/output_budget.py',root/'output_budget.py')\n        shutil.copyfile(HERE/'path-witness.json',root/'path-witness.json')"),
    ("def loader(name,path):", "def loader(name,path):\n            if name=='_functional_encoded_output_quota':path=HERE/'output_budget.py'"),
    ("runtime['qdrant_collection'].startswith('test_c30_function_'+variant+'_')",
     "runtime['qdrant_collection'].startswith('test_o_' if variant=='original' else 'test_p_') and len(runtime['qdrant_collection'])==19"),
    ("elif '/collections/' in url:value={'result':{'points_count':0},'status':'ok'}",
     "elif '/collections/' in url:\n                        if method=='PUT':\n                            assert body=={'vectors':{'size':512,'distance':'Cosine'},'optimizers_config':{'default_segment_number':1},'wal_config':{'wal_capacity_mb':1}}\n                        value={'result':{'points_count':0},'status':'ok'}"),
    ("assert source_hashes==", "assert not (b.BASE/'pf30v2').exists()\n        assert source_hashes=="),
):
    if _SOURCE.count(_before)!=1:raise RuntimeError('Exact fixture namespace adapter anchor drift: '+_before)
    _SOURCE=_SOURCE.replace(_before,_after)
_receipt=_HERE/'bootstrap-consumer-validation.json'
if not _receipt.exists():_receipt.write_text(json.dumps({'fixture_pending':True})+'\n','utf-8')
exec(compile(_SOURCE,str(_PIN)+'::fresh-short-namespace-no-process-fixture','exec'),globals())
