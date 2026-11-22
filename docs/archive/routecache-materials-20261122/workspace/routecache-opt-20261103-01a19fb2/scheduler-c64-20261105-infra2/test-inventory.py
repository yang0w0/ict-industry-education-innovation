"""Offline reproduction of the failed disabled-Qdrant witness and fail-closed fix."""
import importlib.util
import json
from pathlib import Path
import sys
import time
import traceback

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
spec=importlib.util.spec_from_file_location('_infra2_fixture',HERE/'run.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
sys.path.insert(0,str(BASE/'queue-c64-20261105'))
from compaction_inventory import LiveInventory
from live_inventory_retry_v2 import LiveInventoryFailure
root=HERE/'fixtures'/str(time.time_ns());empty=root/'qdrant-storage';empty.mkdir(parents=True)
old=LiveInventory([root],root/'old-history.jsonl',allowed_retry_roots=[empty])
try:
    old.collect()
    raise AssertionError('Expected exact missing collections failure')
except LiveInventoryFailure as error:
    assert error.reason=='live_inventory_scan_exception' and isinstance(error.__cause__,FileNotFoundError)
    (root/'original-traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
fixed_class=m.no_cache_inventory(LiveInventory)
fixed=fixed_class([root],root/'fixed-history.jsonl',allowed_retry_roots=[empty])
result=fixed.collect()
assert result['errors']==[] and result['retry_attempts']==1 and fixed.allowed=={}
fixed.set_allowed_retry_roots([empty]);again=fixed.collect()
assert again['gate_bytes']>=result['gate_bytes'] and fixed.allowed=={}
def broken_scan(roots):
    return {'errors':[{'path':str(root/'unexpected-missing'),'error':"FileNotFoundError(2, 'missing')"}],
        'partial_logical_bytes':0,'partial_allocated_bytes':0,'gate_bytes':0}
negative=fixed_class([root],root/'negative-history.jsonl',allowed_retry_roots=[empty],scan=broken_scan)
try:
    negative.collect()
    raise AssertionError('Missing file must still fail, not retry or pass partial data')
except LiveInventoryFailure as error:
    assert error.reason=='live_inventory_nonretryable_error' and error.attempts==1
receipt={'passed':True,'fixture_root':str(root),'original_missing_collections_failure_reproduced':True,
    'empty_allowlist_real_full_inventory_passed':True,'unchanged_high_water_monotonic':True,
    'unwitnessed_missing_file_fails_on_first_scan':True,'servers_spawned':0,'business_requests_sent':0}
m.run.save(HERE/'inventory-fixtures.json',receipt)
print(json.dumps(receipt))
