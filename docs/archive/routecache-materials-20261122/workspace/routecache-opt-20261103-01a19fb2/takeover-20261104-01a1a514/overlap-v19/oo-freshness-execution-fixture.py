"""Offline actual execute/Stack-constructor freshness counterexample, v2 red/v3 green.

No subprocess, HTTP or load is allowed. NativeStack constructors, metadata rename,
dependency YAML/directories and loopback socket reservations are real. Capture,
admission and ledger actions are explicitly synthetic and grant no qualification.
The small fixture tree is retained inside BASE; all sockets are closed on exit.
"""
from contextlib import ExitStack, nullcontext
import datetime
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import traceback
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
sys.path.insert(0, str(HERE))
VERSION = os.environ.get('OO_FRESHNESS_VERSION', 'v3')
if VERSION not in ('v2', 'v3'):
    raise ValueError('Only frozen v2/prospective v3 freshness fixture')
controller = importlib.import_module('overlap_oo_controller_' + VERSION)
c = controller.c


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    output = Path(os.environ.get('OO_FRESHNESS_OUTPUT', str(HERE / f'oo-freshness-{VERSION}-001.json')))
    if not output.is_absolute() or not output.resolve().is_relative_to(BASE.resolve(strict=True)) or output.exists():
        raise ValueError('New absolute owned output only; preserve all earlier fixtures')
    root = Path(tempfile.mkdtemp(prefix=f'oo-fresh-{VERSION}-', dir=BASE)).resolve(strict=True)
    root.relative_to(BASE.resolve(strict=True))
    (root / 'FIXTURE-NO-SERVICES-NO-LOAD.json').write_text(json.dumps({
        'fixture_only': True, 'capture_and_admission_are_synthetic': True,
        'real_processes': 0, 'real_HTTP_requests': 0, 'native_requests': 0,
        'new_load_charge_seconds': 0, 'formal_pairs_added': 0}), encoding='utf-8')
    data = root / 'data/c064'
    data.mkdir(parents=True)
    (data / 'requests.jsonl').write_text('', encoding='utf-8')
    (data / 'labels.jsonl').write_text('', encoding='utf-8')
    protocol = root / f'protocol-{c.tag(64)}.json'
    protocol.write_text('{"fixture_only":true}', encoding='utf-8')
    bindings = {key: 'fixture-only' for key in (
        'candidate_sha256', 'binary_sha256', 'build_receipt_sha256', 'independent_review_sha256')}
    g = controller.configure_graph(controller._graph(), bindings)
    real_stack = g.Stack
    native = g.native.NativeStack
    ledger_path = BASE / 'load-ledger.jsonl'
    ledger_before = sha(ledger_path)
    requested, completed, instances, lifecycle, simulated_events = [], [], [], [], []
    virtual_charge = {'seconds': controller.INHERITED}

    def verify_assets(stack):
        stack._write(stack.base / 'asset-verification.json', {'fixture_only': True,
                     'actual_model_binary_hashing_skipped': True})

    def no_HTTP(*args, **kwargs):
        raise AssertionError('A real HTTP method was reached by the offline freshness fixture')

    def no_spawn(stack, name, argv, directory, ports):
        lifecycle.append({'event': 'spawn_stub_only', 'name': name, 'base': str(stack.base),
                          'ports': {key: stack._ports[key] for key in ports}})
        return SimpleNamespace(name=name, pid=None, fixture_only=True)

    def create_stack(state_root, *, capacity, base_name, owner_root):
        requested.append({'role': ('control', 'treatment')[len(requested)],
                          'base_name_argument': base_name, 'state_root': str(state_root),
                          'owner_root': str(owner_root)})
        stack = real_stack(state_root, capacity=capacity, base_name=base_name, owner_root=owner_root)
        instances.append(stack)
        completed.append({'role': requested[-1]['role'], 'base_name_argument': base_name,
                          'actual_base': str(stack.base), 'actual_base_exists': stack.base.is_dir(),
                          'owner_root': str(stack.root), 'ports_before_dependencies': dict(stack._ports)})
        return stack

    def event(**value):
        simulated_events.append(value)
        if value.get('event') == 'LOAD_CHARGED_BEFORE_ACTIVATION':
            virtual_charge['seconds'] += value['charged_seconds']

    def run_arm(stack, owner, role, inputs, state, pilot):
        # The execute-to-real-constructor and actual start_dependencies have
        # already run. Do not call start_arm, prime, any HTTP or any client.
        stack.set_role(role)
        batch = owner / 'batches' / f'c064-{role}'
        batch.mkdir(parents=True)
        (batch / 'FIXTURE-CAPTURE-IS-SYNTHETIC.json').write_text('{"fixture_only":true}', encoding='utf-8')
        (stack.base / 'fixture-retained-owner-marker.json').write_text(json.dumps({'role': role}), encoding='utf-8')
        yaml_path = stack.base / 'dependencies/qdrant.yaml'
        yaml = stack.yaml.load(yaml_path.read_text('utf-8'))
        completed[-1].update(dependency_directory=str(yaml_path.parent), qdrant_yaml=str(yaml_path),
            storage_paths={key: yaml['storage'][key] for key in ('storage_path', 'snapshots_path', 'temp_path')},
            port_bindings=dict(stack._ports), retained_reservations=list(stack._reservations),
            overlap_upstream=stack.template['cache']['l3']['overlap_upstream'])
        lifecycle.append({'event': 'run_arm_stub_no_prime_or_native', 'role': role})
        return {'fixture_only': True}

    def close_stack(stack, role):
        # Keep reserved sockets through both constructors to prove independently
        # bound endpoints; no real process exists to stop. Release all in finally.
        stack._closed = True
        lifecycle.append({'event': 'close_stub_no_process', 'role': role, 'base': str(stack.base)})

    error, trace, outcome = None, None, None
    import record_end_observation_gate_v2 as end_gate
    try:
        with ExitStack() as mocks:
            replacements = (
                (native, '_verify_assets', verify_assets),
                (native, '_spawn', no_spawn),
                (native, '_wait', lambda *args, **kwargs: None),
                (native, '_request', no_HTTP),
                (native, '_json', lambda *args, **kwargs: {'data': [{'embedding': [0.0] * 512}]}),
                (g, 'Stack', create_stack),
                (g.acquire, 'close_role_stack', close_stack),
                (g.acquire, 'final_role_resources', lambda *args, **kwargs: {'fixture_only': True}),
                (g.bench, 'dispatch_guard', lambda *args, **kwargs: nullcontext()),
                (g.bench, 'charged', lambda: virtual_charge['seconds']),
                (g.bench, 'event', event),
                (g.bench, 'live_arm_admission', lambda *args, **kwargs: {'fixture_only': True}),
                (g.bench, 'final_resources', lambda *args, **kwargs: {'fixture_only': True}),
                (c, 'graph', lambda: g),
                (c, 'paths', lambda owner, level: (root, data, protocol)),
                (c, 'preflight', lambda *args, **kwargs: {'fixture_only': True}),
                (c, 'verify_frozen', lambda *args, **kwargs: ({'fixture_only': True}, g)),
                (c, 'local_runner', lambda *args, **kwargs: SimpleNamespace(run_arm=run_arm)),
                (c, '_VERIFY_CONFIG', lambda *args, **kwargs: {'fixture_only': True}),
                (c, 'seal', lambda *args, **kwargs: None),
                (c, '_COST_GATE', lambda *args, **kwargs: {'passed': True, 'count_complete': True, 'fixture_only': True}),
                (controller.gate, 'verify', lambda *args, **kwargs: {'passed': True, 'issued_count': 0,
                    'expected_UUID_start': {}, 'fixture_only': True}),
                (c.parent_gate, 'native_parent_closure', lambda *args, **kwargs: {'fixture_only': True}),
                (c.parent_gate, 'bind_parent_closure_to_gate', lambda *args, **kwargs: None),
                (end_gate, 'verify', lambda *args, **kwargs: {'passed': True, 'fixture_only': True}),
                (c, 'processor_links', lambda *args, **kwargs: {'passed': True, 'fixture_only': True}))
            for obj, name, replacement in replacements:
                mocks.enter_context(patch.object(obj, name, replacement))
            outcome = c.execute(64, root)
    except Exception as caught:
        error, trace = repr(caught), traceback.format_exc()
    finally:
        for stack in instances:
            stack._release(tuple(stack._reservations))
    ledger_after = sha(ledger_path)
    expected = {'control': 'nc', 'treatment': 'nt'}
    actual = {row['role']: row['base_name_argument'] for row in requested}
    checks = {'actual_execute_requested_distinct_expected_bases': actual == expected,
              'both_actual_constructors_completed': len(completed) == 2,
              'no_execute_exception': error is None,
              'ledger_unchanged': ledger_before == ledger_after,
              'all_real_socket_reservations_released': all(not s._reservations for s in instances)}
    if len(completed) == 2:
        left, right = completed
        checks.update(actual_base_directories_distinct=left['actual_base'] != right['actual_base'],
            dependency_directories_distinct=left['dependency_directory'] != right['dependency_directory'],
            all_storage_directories_distinct=set(left['storage_paths'].values()).isdisjoint(right['storage_paths'].values()),
            retained_first_arm_marker_survives=(Path(left['actual_base']) / 'fixture-retained-owner-marker.json').is_file(),
            ports_independently_reserved=set(left['port_bindings'].values()).isdisjoint(right['port_bindings'].values()),
            each_constructor_starts_with_empty_port_map=not left['ports_before_dependencies'] and not right['ports_before_dependencies'],
            actual_dependency_YAML_and_directories_created=all(Path(p).is_dir() for row in completed for p in row['storage_paths'].values()),
            actual_roles_use_false_then_true=left['overlap_upstream'] is False and right['overlap_upstream'] is True)
    passed = all(checks.values())
    report = {'schema': 'actual_OO_execute_constructor_freshness_fixture_v1',
        'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'version': VERSION,
        'passed': passed, 'checks': checks, 'requested_constructions': requested,
        'completed_real_constructors': completed, 'execute_exception': error, 'traceback': trace,
        'retained_fixture_root': str(root), 'lifecycle': lifecycle,
        'simulation_boundaries': ['Real c.execute branch and real graph Stack constructors/rename/start_dependencies run.',
            'Real dependency directory/YAML/storage paths and exclusive loopback reservations run.',
            'Model hashing, process spawn/wait, embedding HTTP, client/prime/native,capture/cost gates and admissions are mocked.',
            'The fixture intentionally retains both reservation sets until comparison, then closes every socket.',
            'Synthetic capture/checkpoint flags confer no correctness,cost,performance or load admission.'],
        'real_services_spawned': 0, 'real_HTTP_requests': 0, 'native_requests': 0,
        'real_load_charge_seconds': 0, 'formal_pairs_added': 0,
        'ledger_sha256_before': ledger_before, 'ledger_sha256_after': ledger_after,
        'controller_source_sha256': sha(Path(controller.__file__)), 'fixture_source_sha256': sha(Path(__file__)),
        'old_v2_failure_is_fail_closed': VERSION == 'v2' and error is not None and 'Fresh constructor directory identity mismatch' in error,
        'original_runtime_or_frozen_sources_modified': False}
    with output.open('x', encoding='utf-8') as handle:
        json.dump(report, handle, ensure_ascii=True, indent=2)
        handle.write('\n')
    print(json.dumps({'version': VERSION, 'passed': passed, 'actual_mapping': actual,
        'completed_real_constructors': len(completed), 'exception': error,
        'report': str(output), 'real_services': 0, 'native_requests': 0}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
