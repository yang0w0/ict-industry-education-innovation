"""B22 canonical wrapper: frozen verification and narrow rejection fixtures."""
from pathlib import Path
import copy
import gzip
import hashlib
import importlib.util
import json
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[2]
SEAL = BASE / 'dual-track-20261104-01a1a60b/route-b'
for p in (BASE, SEAL): sys.path.insert(0, str(p))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
ledger = sha(BASE / 'load-ledger.jsonl')
spec = importlib.util.spec_from_file_location('independent_b22_binding', SEAL / 'native_do_binding_v22.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
module = adapter.module
protocol, graph = adapter.c.verify_frozen(64, module.ROOT)
plan = json.loads((SEAL / 'native-do-plan-v22.json').read_text('utf-8'))
checks = {'actual_freeze_verify_passed': True,
    'pinned_original_parent': sha(adapter.PARENT) == adapter.PARENT_SHA == '7f31c5e379ecf4cfffa1d97e78944a8f760be7929fdfeced52b295fac9a9ddd8',
    'canonical22_uses_runtime21_binary': protocol['candidate']['revision'] == 22 and protocol['candidate']['diagnostic_binary']['sha256'] == '50c93df0e392478b510a04a79c3f2e0ba1e7a1f2d15ea27b259ccea55c6e581d',
    'current39762_floor': module.INHERITED == plan['inherited_charge_floor_seconds'] == graph.bench.charged() == 39762,
    'fresh_short_b1_nc_nt': len(str(module.ROOT)) == 52 and module.ROOT.name == 'b1' and plan['short_namespace']['roles_to_fresh_bases'] == {'direct': 'nc', 'gateway': 'nt'},
    'new_D_then_O64_w8_RP4_native60_finite6000': tuple(adapter.c.ROLES) == ('direct', 'gateway') and protocol['new_native_arms'] == ['direct', 'gateway'] and protocol['tier'] == {'C': 64, 'workers': 8, 'record_processors': 4, 'cap': 6000, 'duration': 60, 'grace': 120},
    'only_B_modular_role_configuration': plan['overlap_upstream_by_role'] == {'direct': None, 'gateway': False} and plan['execution_core_by_role'] == {'direct': None, 'gateway': 'modular'} and 'overlap_launch_grace_ms_by_role' not in plan,
    'resource_protection_unchanged': all(plan[k] == v for k, v in {'arm_prediction_bytes': 450*1024**2, 'pair_prediction_bytes': 900*1024**2, 'arm_charge_seconds': 250, 'pair_charge_seconds': 500, 'outer_seconds': 240, 'protected_hold_seconds': 14640, 'backend_capacity': 1024, 'native_start_headroom_bytes': 12*1024**3}.items()),
    'OWN_wrapper_bound': plan['script_sha256'].get('dual-track-20261104-01a1a60b/route-b/native_do_binding_v22.py') == sha(SEAL/'native_do_binding_v22.py'),
    'canonical_review_bound': plan['script_sha256'].get('dual-track-20261104-01a1a60b/route-b/independent-review-v22.json') == sha(SEAL/'independent-review-v22.json'),
    'old_OO_not_reused_as_D': plan['OO_prerequisite']['O_O_not_reused_as_direct_or_fair_gain'] is True,
    'cost_and_capture_gate_preserved': module.c._COST_GATE is module.cost.verify and 'physical_cost=_COST_GATE(batch,result,role)' in module.adapted_source() and 'Timed whole-population integrity failed' in module.adapted_source()}

real_read = adapter.read
for case in ('false_review', 'truthy_review', 'stale_candidate', 'stale_build_receipt'):
    def changed(path, case=case):
        value = copy.deepcopy(real_read(path))
        if Path(path).name == 'independent-review-v22.json':
            if case == 'false_review': value['accepted'] = False
            if case == 'truthy_review': value['accepted'] = 1
            if case == 'stale_candidate': value['binary_binding']['candidate_receipt']['sha256'] = '0'*64
            if case == 'stale_build_receipt': value['binary_binding']['build_receipt']['sha256'] = '0'*64
        return value
    with patch.object(adapter, 'read', changed):
        try: adapter.require_review()
        except RuntimeError: checks[case+'_rejected'] = True
        else: checks[case+'_rejected'] = False

with tempfile.TemporaryDirectory(prefix='b22-config-review-') as tmp:
    path = Path(tmp)/'actual.yaml'; path.write_text('{}', encoding='utf-8')
    for core, overlap, grace in [('modular', False, False), ('legacy', False, False), (None, False, False), ('modular', True, False), ('modular', 0, False), ('modular', 'false', False), ('modular', False, True)]:
        actual = {'cache': {'l3': {'overlap_upstream': overlap, 'execution_core': core}}}
        if grace: actual['cache']['l3']['overlap_launch_grace_ms'] = 0
        acquire = SimpleNamespace(verify_actual_config=lambda *a: {}, YAML=lambda **kw: SimpleNamespace(load=lambda stream: copy.deepcopy(actual)), normalized_config=lambda cfg, ports: copy.deepcopy(cfg))
        def config_read(name): return {'path': str(path)} if Path(name).name == 'gateway-config-binding.json' else {'ports': {}}
        with patch.object(module.parent, 'read', config_read):
            try: value = module.verify_config(acquire, Path(tmp), 'gateway')
            except RuntimeError: accepted = False
            else: accepted = value['execution_core'] == 'modular'
        expected = core == 'modular' and overlap is False and not grace
        checks['config_'+repr((core, overlap, grace))] = accepted is expected

for value in (False, 1):
    with patch.object(adapter.c, 'verify_frozen', lambda *a: ({}, SimpleNamespace())), patch.object(adapter.c, 'read', lambda *a: {'accepted': value}), patch.object(adapter.c, 'inventory', side_effect=AssertionError('review rejection reached inventory')):
        try: module._preflight(64, module.ROOT)
        except RuntimeError as error: checks['controller_'+repr(value)+'_rejected_before_inventory'] = 'approval missing' in str(error)
        else: checks['controller_'+repr(value)+'_rejected_before_inventory'] = False

# Independently verify the two same-Goal archived duplicate builds in a stream;
# do not restore, copy, or change either canonical candidate binary.
mapping_path = BASE/'dual-track-20261104-01a1a60b/owned-duplicate-build-archives-v1.json'
mapping = json.loads(mapping_path.read_text('utf-8'))
archive_results = []
for row in mapping['files']:
    digest = hashlib.sha256(); size = 0
    with gzip.open(row['archive'], 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            digest.update(chunk); size += len(chunk)
    okay = size == row['original_bytes'] and digest.hexdigest() == row['decoded_sha256'] == row['canonical_sha256'] and sha(row['archive']) == row['archive_sha256'] and sha(row['canonical_preserved']) == row['canonical_sha256']
    archive_results.append({'source': row['source'], 'archive': row['archive'], 'decoded_bytes': size, 'decoded_sha256': digest.hexdigest(), 'passed': okay})
checks['owned_duplicate_build_archives_lossless_canonical_untouched'] = len(archive_results) == 2 and all(x['passed'] for x in archive_results)
checks['no_dispatch_runtime_or_ledger_change'] = sha(BASE/'load-ledger.jsonl') == ledger and not (module.ROOT/('dispatch-'+adapter.c.tag(64)+'.json')).exists() and not (module.ROOT/'c064').exists()
print(json.dumps({'accepted': all(checks.values()), 'checks': checks, 'plan_sha256': sha(SEAL/'native-do-plan-v22.json'), 'protocol_sha256': sha(module.ROOT/('protocol-'+adapter.c.tag(64)+'.json')), 'wrapper_sha256': sha(SEAL/'native_do_binding_v22.py'), 'ledger_sha256': ledger, 'owned_duplicate_archive_mapping_sha256': sha(mapping_path), 'archive_results': archive_results}, ensure_ascii=True))
if not all(checks.values()): raise SystemExit(1)
