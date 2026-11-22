"""Actual infra3 metadata/alias/local-collector consumers, without a scan/load."""
from pathlib import Path
from types import SimpleNamespace
import hashlib

_PIN_META2=Path(__file__).resolve().parent.parent/'runner-v2/test-controller.py'
if hashlib.sha256(_PIN_META2.read_bytes()).hexdigest()!='a25a2feb794f60455af5b3e75f204ef5335e4d778f6ead871425a907105bbca5':
    raise RuntimeError('Preserved metadata2 controller fixture changed')


def check_priority_consumers(root):
    module=r.run.c.local_runner(root,30)
    cls=module.LiveInventory;base=cls.__bases__[0]
    assert cls.__name__=='PriorityInventory'
    for name in ('collect','_witnesses','_retryable'):
        assert getattr(cls,name) is getattr(base,name)
    assert module.live_collectors.__globals__['LiveInventory'] is cls
    stackbase=root/'c030/nt';active=stackbase/'dependencies/qdrant-storage';active.mkdir(parents=True)
    out=root/'batches/c030-gateway';out.mkdir(parents=True)
    module._action_root=root.resolve();module._aggregate_collector=None
    own,aggregate=module.live_collectors(root,out,SimpleNamespace(base=stackbase))
    assert type(own) is type(aggregate) is cls
    assert len(aggregate.roots)==13 and set(map(Path,aggregate.roots))==set(r.complete_inventory_roots())
    for collector in (own,aggregate):
        assert collector.scan.__globals__['_ACTIVE_STORAGE']==active.resolve()
    aggregate.set_allowed_retry_roots([])
    assert not aggregate.allowed


_RAW=_PIN_META2.read_text('utf-8')
for _before,_after in (
    ("controller-validation-v5.json","controller-validation-v7.json"),
    ("'interim-reserve-validation-v2.json')", "'interim-reserve-validation-v2.json','inventory-roots.json')"),
    ("570*1024**2","578*1024**2"),
    ("_SOURCE=_PIN.read_text('utf-8')", "_SOURCE=_PIN.read_text('utf-8').replace('56012','56262')"),
    ("_SOURCE=_SOURCE.replace(_BEFORE,_AFTER)", "_SOURCE=_SOURCE.replace(_BEFORE,_AFTER+\"\\n                assert plan['independent_verifier_reserve_bytes']==8*1024**2\\n                assert len(plan['frozen_inventory_roots'])==13\\n                assert plan['input_materialization']['method']=='hardlinks' and plan['input_materialization']['immutable'] is True\\n                for name in ('requests.jsonl','labels.jsonl','workload-audit.json'):\\n                    left=(r.BASE/'dg30v2/data'/name).stat();right=(campaign/'data'/name).stat()\\n                    assert (left.st_dev,left.st_ino)==(right.st_dev,right.st_ino) and right.st_nlink>=2\\n                if index==1:check_priority_consumers(campaign/'a01')\")"),
):
    if _before not in _RAW:raise RuntimeError('Exact infra3 fixture anchor drift: '+_before)
    _RAW=_RAW.replace(_before,_after)
exec(compile(_RAW,str(_PIN_META2)+'::infra3-actual-consumers','exec'),globals())
