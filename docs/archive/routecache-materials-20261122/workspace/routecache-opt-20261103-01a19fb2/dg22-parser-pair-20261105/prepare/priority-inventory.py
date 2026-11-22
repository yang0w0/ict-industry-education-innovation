"""Reorder complete frozen inventory only; no retry policy or count changes.

The original collector supplies its already authorized active storage root.
Every original root/file/exclusion/physical-ID/allocation computation remains.
"""
from pathlib import Path
import hashlib
import types

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
FROZEN=BASE/'storage_inventory.py'
FROZEN_SHA256='29f28ddbf9b9d7a0503acdd904aa90ca55e481f468f1d9323489139dbec68105'
ROOT_ANCHOR='    for root in [Path(p).resolve(strict=True) for p in roots]:'
ROOT_REPLACEMENT='    for root in _PRIORITY_ROOTS([Path(p).resolve(strict=True) for p in roots], _ACTIVE_STORAGE):'
DIR_ANCHOR='            dirs[:] = [n for n in dirs if n not in exclusions]'
DIR_REPLACEMENT='            dirs[:] = _PRIORITY_DIRS(Path(folder), [n for n in dirs if n not in exclusions], _ACTIVE_STORAGE)'


def _priority_roots(roots,active):
    # Stable partition only. No root is added, removed or resolved differently.
    if sum(active.is_relative_to(root) for root in roots)!=1:
        raise ValueError('The exact active storage must belong to one explicit root')
    return sorted(roots,key=lambda root:not active.is_relative_to(root))


def _priority_dirs(folder,names,active):
    if folder==active or not active.is_relative_to(folder):return names
    child=active.relative_to(folder).parts[0]
    return sorted(names,key=lambda name:name!=child)


def _source():
    raw=FROZEN.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=FROZEN_SHA256:
        raise RuntimeError('Frozen inventory source changed')
    source=raw.decode('utf-8')
    for before,after in ((ROOT_ANCHOR,ROOT_REPLACEMENT),(DIR_ANCHOR,DIR_REPLACEMENT)):
        if source.count(before)!=1:raise RuntimeError('Exact inventory ordering anchor changed')
        source=source.replace(before,after)
    return source


def source_binding():
    return {'frozen_source':str(FROZEN),'frozen_sha256':FROZEN_SHA256,
            'adapted_sha256':hashlib.sha256(_source().encode('utf-8')).hexdigest(),
            'exact_source_replacements':2,'counts_exclusions_and_retry_rules_changed':False}


def make_inventory(active_storage):
    supplied=Path(active_storage)
    if not supplied.is_absolute() or '..' in supplied.parts or supplied.name!='qdrant-storage':
        raise ValueError('Exact absolute qdrant-storage root required')
    active=supplied.resolve(strict=True)
    if not active.is_dir():raise ValueError('Active storage is not an existing directory')
    namespace=types.ModuleType('_priority_only_frozen_inventory')
    namespace.__file__=str(FROZEN)
    namespace.__dict__.update(_PRIORITY_ROOTS=_priority_roots,_PRIORITY_DIRS=_priority_dirs,
                              _ACTIVE_STORAGE=active)
    exec(compile(_source(),str(__file__)+'::same-inventory-two-order-only-replacements','exec'),namespace.__dict__)
    return namespace.inventory


def bind_live_inventory(existing):
    """Retain exact old collector predicates; replace only its full-scan order."""
    class PriorityInventory(existing):
        def __init__(self,*args,**kwargs):
            if kwargs.get('scan') is not None:
                raise ValueError('Production priority adapter requires the frozen complete scanner')
            super().__init__(*args,**kwargs)
            self._unprioritized_scan=self.scan
            self._priority_scanner()
        def _priority_scanner(self):
            if len(self.allowed)>1:
                raise ValueError('Only the existing single active authorized storage root may be prioritized')
            active=next(iter(self.allowed)) if self.allowed else None
            self.scan=make_inventory(active) if active is not None else self._unprioritized_scan
            self._append({'event':'inventory_traversal_priority_only',
                'active_storage':str(active) if active is not None else None,'all_original_roots_retained':[str(root) for root in self.roots],
                'source_binding':source_binding(),'scan_is_atomic':False,
                'witness_retry_predicates_or_budgets_changed':False})
        def set_allowed_retry_roots(self,roots):
            value=super().set_allowed_retry_roots(roots)
            self._priority_scanner()
            return value
    return PriorityInventory
