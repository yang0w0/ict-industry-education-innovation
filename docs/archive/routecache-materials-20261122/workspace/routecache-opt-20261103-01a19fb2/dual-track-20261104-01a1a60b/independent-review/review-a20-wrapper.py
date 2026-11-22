"""Read-only frozen-wrapper checks and negative fixtures; never dispatches."""
from pathlib import Path
import copy
import hashlib
import importlib.util
import json
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[2]
SEAL = BASE / 'dual-track-20261104-01a1a60b/route-a'
for p in (BASE, SEAL):
    sys.path.insert(0, str(p))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
ledger_before = sha(BASE / 'load-ledger.jsonl')
spec = importlib.util.spec_from_file_location('independent_a20_binding', SEAL / 'native_do_binding.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
module = adapter.module
checks = {}
protocol, graph = adapter.c.verify_frozen(64, module.ROOT)
plan = json.loads((SEAL / 'native-do-plan-v20.json').read_text('utf-8'))
checks['real_frozen_verify_succeeded'] = True
checks['same_parent_source_SHA'] = sha(adapter.PARENT) == adapter.PARENT_SHA
checks['strict_candidate20_current_identity'] = protocol['candidate']['revision'] == 20 and protocol['candidate']['diagnostic_binary']['sha256'] == 'e305841929b6e3def1e6e25dfe5b0dd087c753485f8d1c4c2da0fa8f5a599301'
checks['ledger_floor39262'] = module.INHERITED == plan['inherited_charge_floor_seconds'] == graph.bench.charged() == 39262
checks['same_short52char_nc_nt'] = len(str(module.ROOT)) == plan['short_namespace']['ROOT_characters'] == 52 and plan['short_namespace']['roles_to_fresh_bases'] == {'direct': 'nc', 'gateway': 'nt'}
checks['D_then_O64_w8_RP4_native60_finite6000'] = tuple(adapter.c.ROLES) == ('direct', 'gateway') and plan['roles'] == ['direct', 'gateway'] and protocol['tier'] == {'C': 64, 'workers': 8, 'record_processors': 4, 'cap': 6000, 'duration': 60, 'grace': 120}
checks['resource_protection_unchanged'] = all(plan[k] == v for k, v in {'arm_prediction_bytes': 450 * 1024**2, 'pair_prediction_bytes': 900 * 1024**2, 'arm_charge_seconds': 250, 'pair_charge_seconds': 500, 'outer_seconds': 240, 'protected_hold_seconds': 14640, 'backend_capacity': 1024, 'native_start_headroom_bytes': 12 * 1024**3}.items())
checks['wrapper_OWN_hash_bound'] = plan['script_sha256'].get(str((SEAL / 'native_do_binding.py').relative_to(BASE)).replace('\\', '/')) == sha(SEAL / 'native_do_binding.py')
checks['supplemental_receipt_review_hash_bound'] = plan['script_sha256'].get(str(adapter.RECEIPT_REVIEW.relative_to(BASE)).replace('\\', '/')) == sha(adapter.RECEIPT_REVIEW)
checks['old_OO_only_prerequisite_not_D'] = plan['OO_prerequisite']['O_O_not_reused_as_direct_or_fair_gain'] is True and protocol['new_native_arms'] == ['direct', 'gateway']
checks['real_cost_and_capture_inherited'] = module.c._COST_GATE is module.cost.verify and module.c.ROLES == ('direct', 'gateway') and 'physical_cost=_COST_GATE(batch,result,role)' in module.adapted_source() and 'Timed whole-population integrity failed' in module.adapted_source()

# Actual callback rejects stale or merely truthy approvals. No files are edited.
real_read = adapter.read
for name in ('source_review_false', 'source_review_truthy1', 'receipt_review_false', 'stale_candidate', 'stale_receipt'):
    def changed(path, name=name):
        value = copy.deepcopy(real_read(path))
        if Path(path).name == 'independent-review-v20.json':
            if name == 'source_review_false': value['accepted'] = False
            if name == 'source_review_truthy1': value['accepted'] = 1
            if name == 'stale_candidate': value['binary_binding']['candidate_receipt']['sha256'] = '0' * 64
        if Path(path).name == 'independent-review-v20-receipt-binding.json':
            if name == 'receipt_review_false': value['accepted'] = False
            if name == 'stale_receipt': value['build_receipt_sha256'] = '0' * 64
        return value
    with patch.object(adapter, 'read', changed):
        try:
            adapter.require_review()
        except RuntimeError:
            checks[name + '_rejected'] = True
        else:
            checks[name + '_rejected'] = False

# Execute the actual per-role config callback against supplied YAML values.
# Existing acquire correctness remains its original qualified implementation;
# only the new strict integer/role check is isolated here.
with tempfile.TemporaryDirectory(prefix='a20-wrapper-review-') as tmp:
    path = Path(tmp) / 'actual.yaml'
    path.write_text('{}', encoding='utf-8')
    for value in (30, True, 30.0, '30', 0, None):
        actual = {'cache': {'l3': {'overlap_upstream': True, 'overlap_launch_grace_ms': value}}}
        acquire = SimpleNamespace(verify_actual_config=lambda *a: {}, YAML=lambda **kw: SimpleNamespace(load=lambda stream: copy.deepcopy(actual)), normalized_config=lambda cfg, ports: copy.deepcopy(cfg))
        def read_config(name):
            return {'path': str(path)} if Path(name).name == 'gateway-config-binding.json' else {'ports': {}}
        with patch.object(module.parent, 'read', read_config):
            try:
                result = module.verify_config(acquire, Path(tmp), 'gateway')
            except RuntimeError:
                accepted = False
            else:
                accepted = result['overlap_launch_grace_ms'] == 30
        checks['strict_grace_' + repr(value)] = accepted is (type(value) is int and value == 30)

# Exercise the original, unmodified admission function with its I/O replaced:
# a non-true controller review must fail before inventory/admission are reached.
for value in (False, 1):
    with patch.object(adapter.c, 'verify_frozen', lambda *a: ({}, SimpleNamespace())), patch.object(adapter.c, 'read', lambda *a: {'accepted': value}), patch.object(adapter.c, 'inventory', side_effect=AssertionError('review failure reached inventory')):
        try:
            module._preflight(64, module.ROOT)
        except RuntimeError as error:
            checks['controller_review_' + repr(value) + '_rejected_before_inventory'] = 'approval missing' in str(error)
        else:
            checks['controller_review_' + repr(value) + '_rejected_before_inventory'] = False

checks['ledger_unchanged'] = sha(BASE / 'load-ledger.jsonl') == ledger_before
checks['no_dispatch_or_runtime_state_started'] = not (module.ROOT / ('dispatch-' + adapter.c.tag(64) + '.json')).exists() and not (module.ROOT / 'c064').exists()
print(json.dumps({'accepted': all(checks.values()), 'checks': checks, 'plan_sha256': sha(SEAL / 'native-do-plan-v20.json'), 'protocol_sha256': sha(module.ROOT / ('protocol-' + adapter.c.tag(64) + '.json')), 'wrapper_sha256': sha(SEAL / 'native_do_binding.py'), 'ledger_sha256': ledger_before}, ensure_ascii=True))
if not all(checks.values()):
    raise SystemExit(1)
