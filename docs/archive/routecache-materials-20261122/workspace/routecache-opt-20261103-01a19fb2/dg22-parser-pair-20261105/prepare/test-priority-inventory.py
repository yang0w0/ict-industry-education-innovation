"""Tiny real metadata scans, plus unchanged retry rejection; no services/load."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import os
import sys
from unittest.mock import patch

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
sys.path.insert(0,str(BASE))


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def main():
    priority=load('_priority_fixture_module',HERE/'priority-inventory.py')
    frozen=load('_unchanged_inventory_fixture',BASE/'storage_inventory.py')
    compaction=load('_unchanged_compaction_fixture',BASE/'queue-c64-20261105/compaction_inventory.py')
    from live_inventory_retry_v2 import LiveInventoryFailure
    root=HERE/'pif2'
    if root.exists():raise FileExistsError('Preserve prior fixture evidence')
    root.mkdir()
    roots=[]
    for i in range(13):
        directory=root/f'r{i:02d}';directory.mkdir();roots.append(directory)
        (directory/'data.bin').write_bytes(bytes([i])*17)
    active=roots[10]/'z-active/qdrant-storage'
    payload=active/'collections/c/0/segments/559f7c61-586a-4194-a181-9e66a2376a75/payload_index'
    payload.mkdir(parents=True);(active/'collections/c/0/wal').mkdir()
    (roots[10]/'a-first').mkdir();(roots[10]/'a-first/other.bin').write_bytes(b'full scan kept')
    excluded=roots[0]/'venv';excluded.mkdir();(excluded/'not-counted.bin').write_bytes(b'excluded unchanged')
    os.link(roots[0]/'data.bin',roots[12]/'alias.bin')
    (payload/'000069.log').write_bytes(b'witnessed compaction log')
    baseline=frozen.inventory(roots)
    observed=[]
    original=priority._priority_dirs
    def record(folder,names,target):
        value=original(folder,names,target);observed.append((str(folder),list(names),list(value)));return value
    with patch.object(priority,'_priority_dirs',side_effect=record):
        scan=priority.make_inventory(active)
        ordered=scan(roots)
    fields=('logical_bytes','allocated_bytes','gate_bytes','hardlink_alias_count','hardlink_alias_logical_bytes','exclusions','errors','scan_is_atomic')
    assert all(ordered[key]==baseline[key] for key in fields)
    assert len(ordered['roots'])==13 and {r['root'] for r in ordered['roots']}=={str(r.resolve()) for r in roots}
    assert ordered['roots'][0]['root']==str(roots[10].resolve())
    assert any(Path(folder)==roots[10] and after[0]=='z-active' for folder,before,after in observed)
    assert len(priority._priority_dirs(roots[0],['z','a'],active))==2
    assert priority._priority_dirs(roots[0],['z','a'],active)==['z','a']
    adapted=priority._source()
    restored=adapted.replace(priority.ROOT_REPLACEMENT,priority.ROOT_ANCHOR).replace(priority.DIR_REPLACEMENT,priority.DIR_ANCHOR)
    assert restored.encode('utf-8')==(BASE/'storage_inventory.py').read_bytes()
    Wrapped=priority.bind_live_inventory(compaction.LiveInventory)
    assert Wrapped._witnesses is compaction.LiveInventory._witnesses
    assert Wrapped._retryable is compaction.LiveInventory._retryable
    assert Wrapped.collect is compaction.LiveInventory.collect
    idle=Wrapped(roots,roots[10]/'idle-history.jsonl',allowed_retry_roots=[])
    original_scan=idle.scan
    assert not idle.allowed and original_scan is idle._unprioritized_scan
    idle.high_water.update(logical_bytes=111,allocated_bytes=222)
    idle.set_allowed_retry_roots([active])
    assert list(idle.allowed)==[active.resolve()] and idle.scan is not original_scan
    idle.set_allowed_retry_roots([])
    assert not idle.allowed and idle.scan is original_scan
    assert idle.high_water=={'logical_bytes':111,'allocated_bytes':222} and idle.poll==0
    collector=Wrapped(roots,roots[10]/'history.jsonl',allowed_retry_roots=[active])
    assert (collector.max_attempts,collector.max_elapsed_seconds,collector.max_history_bytes)==(3,45,8*1024**2)
    assert list(collector.allowed)==[active.resolve()]
    calls=[]
    unknown=payload/'000175.log'
    def unknown_scan(_):
        calls.append(True)
        # File born and gone after the original prescan was never witnessed.
        unknown.write_bytes(b'new after prescan');unknown.unlink()
        return {'errors':[{'path':str(unknown),'error':"FileNotFoundError(2, 'missing')"}],
                'partial_logical_bytes':100,'partial_allocated_bytes':200}
    collector.scan=unknown_scan
    try:collector.collect()
    except LiveInventoryFailure as error:
        assert error.reason=='live_inventory_nonretryable_error' and error.attempts==1
        unknown_rejected=True
    else:raise AssertionError('Unwitnessed new compaction file must remain default-deny')
    assert len(calls)==1
    before=dict(collector.high_water)
    collector.set_allowed_retry_roots([active])
    assert collector.high_water==before and collector.poll==1
    evidence={'schema':'priority_only_full_inventory_fixture_v1','passed':True,
        'source_binding':priority.source_binding(),'module_sha256':hashlib.sha256((HERE/'priority-inventory.py').read_bytes()).hexdigest(),
        'fixture_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'exact_original_source_restored_after_inverse_two_order_replacements':True,
        'complete_13_root_counts_equal_on_unchanged_fixture':{key:baseline[key] for key in fields},
        'all_roots_and_exclusions_and_unique_physical_ID_accounting_unchanged':True,
        'priority_root':ordered['roots'][0]['root'],'priority_branch_observed':True,
        'original_witness_retry_and_collect_methods_same_objects':True,
        'idle_constructor_and_active_to_idle_setter_keep_original_scanner_and_highwater':True,
        'unwitnessed_born_then_gone_log_still_rejected':unknown_rejected,
        'original_3_attempt_45s_8MiB_limits_and_highwater_preserved':True,
        'services_started':0,'native_requests':0,'ledger_writes':0,
        'limitations':'Offline scan-order and gate equivalence only. Does not guarantee all live races disappear or provide native performance evidence.'}
    with (HERE/'priority-inventory-validation-v2.json').open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'passed':True,'roots':13,'unknown_still_rejected':True,'new_business_requests':0,'source_binding':priority.source_binding()}))


if __name__=='__main__':main()
