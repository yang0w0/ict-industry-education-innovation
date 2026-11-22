"""Explicit, verified collector-only binding for a future private runner namespace.

No service, dispatch, ledger or historical-file action is performed here.
"""
from pathlib import Path
import hashlib
import json

BASE = Path(__file__).resolve().parent

def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)

def verify_binding(path, expected_sha256):
    path = Path(path)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise RuntimeError('Inventory v3 binding identity changed')
    binding = json.loads(raw)
    if binding.get('schema') != 'inventory_v3_source_binding_v1':
        raise RuntimeError('Explicit inventory v3 binding required')
    required = {BASE/name for name in ('storage_inventory.py', 'live_inventory_retry_v2.py',
                'storage_inventory_v3.py', 'live_inventory_retry_v3.py', 'inventory_binding_v3.py',
                'admission.py')}
    rows = binding['artifacts']
    if len(rows) != len(required) or {Path(r['path']) for r in rows} != required:
        raise RuntimeError('Inventory binding artifact set differs')
    for row in rows:
        if identity(row['path']) != row:
            raise RuntimeError('Inventory binding source changed: ' + row['path'])
    return binding

def guard_view(snapshot):
    """Keep the legacy conservative gate separate from fresh inventory facts."""
    if (snapshot.get('errors') != [] or snapshot.get('complete') is not True
            or snapshot.get('integrity_passed') is not True):
        raise RuntimeError('Incomplete inventory cannot enter a resource gate')
    logical, allocated = snapshot.get('logical_bytes'), snapshot.get('allocated_bytes')
    if any(type(v) is not int or v < 0 for v in (logical, allocated)):
        raise RuntimeError('Complete physical counts are required')
    fresh = max(logical, allocated)
    conservative = snapshot.get('conservative_guard_bytes')
    if snapshot.get('gate_bytes') != fresh or type(conservative) is not int or conservative < fresh:
        raise RuntimeError('Fresh inventory and conservative guard are inconsistent')
    return dict(schema='inventory_resource_guard_view_v3', errors=[], gate_bytes=conservative,
                fresh_inventory_gate_bytes=fresh, fresh_inventory=snapshot,
                interpretation='Guard value retains observed-max conservatism only after a fresh error-free scan; no bound on unsampled true peaks.')

def bind_runner(runner, *, binding_path, binding_sha256):
    """Call only on an explicitly owned clone, before any collector is created."""
    binding = verify_binding(binding_path, binding_sha256)
    if not getattr(runner, '__name__', '').startswith('_'):
        raise RuntimeError('Only an explicitly owned private runner namespace may be adapted')
    if getattr(runner, '_inventory_v3_bound', False):
        raise RuntimeError('Inventory binding cannot be applied twice')
    previous = runner.LiveInventory
    if not any(cls.__name__ == 'LiveInventory' for cls in previous.__mro__):
        raise RuntimeError('Original live collector binding differs')
    original_collect = runner.collect_live_resources
    if tuple(original_collect.__code__.co_varnames[:2]) != ('own_collector', 'aggregate_collector'):
        raise RuntimeError('Original resource collector call signature differs')
    repaired = repaired_modules()
    def collect_live_resources(own_collector, aggregate_collector):
        own = own_collector.collect()
        aggregate = aggregate_collector.collect()
        return guard_view(own), guard_view(aggregate)
    runner.LiveInventory = repaired.LiveInventory
    runner.LiveInventoryFailure = repaired.LiveInventoryFailure
    runner.collect_live_resources = collect_live_resources
    runner._inventory_v3_bound = True
    return dict(passed=True, private_namespace=runner.__name__,
                changed_names=['LiveInventory', 'LiveInventoryFailure', 'collect_live_resources'],
                binding_sha256=binding_sha256, original_live_class=previous.__name__,
                original_supervisor_and_stop_chain_unchanged=True,
                automatic_dispatch=False, source_binding=binding)

def repaired_modules():
    import live_inventory_retry_v3 as repaired
    if (Path(repaired.__file__).resolve() != BASE/'live_inventory_retry_v3.py'
            or Path(repaired.scanner.__file__).resolve() != BASE/'storage_inventory_v3.py'):
        raise RuntimeError('Loaded repaired module origins differ from the source binding')
    return repaired

def bind_static_namespace(namespace, *, binding_path, binding_sha256):
    """Bind a future private admission namespace; never mutate a shared module."""
    verify_binding(binding_path, binding_sha256)
    if (not getattr(namespace, '__name__', '').startswith('_')
            or getattr(namespace, '_static_inventory_v3_bound', False)
            or not callable(getattr(namespace, 'inventory', None))):
        raise RuntimeError('An unused explicitly owned inventory namespace is required')
    namespace.inventory = repaired_modules().scanner.inventory
    namespace._static_inventory_v3_bound = True
    return dict(passed=True, private_namespace=namespace.__name__, changed_names=['inventory'],
                original_resource_check_and_limits_unchanged=True, automatic_dispatch=False)
