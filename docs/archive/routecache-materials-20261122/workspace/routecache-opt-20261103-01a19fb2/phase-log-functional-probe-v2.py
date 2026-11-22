"""One native8/C2 phase-log FUNCTIONAL probe. Import/prepare never activate load."""
from __future__ import annotations
import argparse
import hashlib
import itertools
import inspect
import json
import logging
from pathlib import Path
import time
import traceback
import types
import psutil

from admission import LIMITS, check
from artifact_storage import seal
from helpers import save, sha, utc
from storage_inventory import inventory, frozen_roots
import native_end_functional_pilot as parent_gate

BASE = Path(__file__).resolve().parent
ROOT = BASE / 'phase-log-functional-002'
COMMON = BASE / 'phase-log-common-source-plan-v2.json'
SCOPE = 'nonscore_native_phase_log_functional_v2'
CASE = 'phase-log-gateway-8'
COUNT, CONCURRENCY, WORKERS = 8, 2, 2
PREDICTION, CHARGE, HOLD, INHERITED = 450 * 1024**2, 250, 14640, 34512
EXPECTED_RUNTIME_SHA = 'c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e'
EXPECTED_RUNTIME_PATH = BASE / 'round-004/gateway-cgo0-v16.exe'
TAP = BASE / 'phase-log-tap-v1'
REVIEWS = (TAP / 'independent-review.json', BASE / 'native-phase-log-gate-independent-review-v1.json')
REQUIRED_SOURCES = {
    'phase_log_functional_probe_v2.py', 'test_phase_log_functional_probe_v2.py',
    'matrix_timed_controller_v4.py', 'test_matrix_timed_controller_v4.py',
    'matrix_timed_verify_v4.py', 'test_matrix_timed_verify_v4.py', 'native_phase_log_gate_v1.py',
    'matrix-timed-v3-plan.json', 'phase-log-tap-v1/plan.json',
    'phase-log-tap-v1/io_shim_v2/sitecustomize.py',
    'phase-log-tap-v1/io_shim_v2/artifact_gzip_io.py',
    'phase-log-tap-v1/io_shim_v2/native_phase_log_tap.py'}


def controller():
    import matrix_timed_controller_v4
    return matrix_timed_controller_v4


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_new(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2); stream.write('\n')


def root_path(root=ROOT):
    root = Path(root).resolve()
    if root != ROOT.resolve():
        raise ValueError('Only exact owned phase-log-functional-002 is authorized')
    for path in (root, *root.parents):
        if path.exists() and (path.is_symlink() or getattr(path.stat(), 'st_file_attributes', 0) & 1024):
            raise ValueError('Reparse probe root')
    return root


def expected_runtime(protocol):
    identity = protocol.get('candidate')
    if not isinstance(identity, dict) or identity.get('revision') != 16:
        raise RuntimeError('Exact v16 candidate identity required')
    binary = identity.get('diagnostic_binary')
    primary = (identity.get('candidate') or {}).get('binary')
    if not isinstance(binary, dict) or not isinstance(primary, dict):
        raise RuntimeError('Candidate lacks paired binary identities')
    expected = EXPECTED_RUNTIME_PATH.resolve(strict=True)
    for value in (binary, primary):
        if (value.get('sha256') != EXPECTED_RUNTIME_SHA or type(value.get('bytes')) is not int
            or value['bytes'] != expected.stat().st_size or Path(value.get('path', '')).resolve(strict=True) != expected):
            raise RuntimeError('Candidate binary path/SHA/size drift')
    return {'path': str(expected), 'sha256': EXPECTED_RUNTIME_SHA, 'bytes': binary['bytes']}


def verify_runtime_graph(protocol, graph):
    """Use the verified graph, not a separately constructed historical asset namespace."""
    expected = expected_runtime(protocol)
    selected = graph.native.ASSETS.get('gateway')
    if (not isinstance(selected, tuple) or len(selected) != 2 or selected[1] != expected['sha256']
        or Path(selected[0]).resolve(strict=True) != Path(expected['path'])):
        raise RuntimeError('Runtime graph Gateway asset is not the frozen candidate')
    if (graph.acquire.native_stack is not graph.native or graph.bench.native_stack is not graph.native
        or graph.acquire.connection.native_stack is not graph.native):
        raise RuntimeError('Runtime graph native namespaces are not shared with the verified Stack')
    if sha(Path(selected[0])) != expected['sha256']:
        raise RuntimeError('Selected runtime binary bytes changed')
    return {'passed': True, 'expected_binary': expected, 'selected_path': str(Path(selected[0]).resolve()),
            'selected_sha256': selected[1], 'scope': 'Before charge, constructor and every service start'}


def verify_stack_assets(protocol, graph, stack):
    runtime = verify_runtime_graph(protocol, graph)
    base = Path(stack.base).resolve(strict=True)
    if base != root_path(ROOT) / 'c002/nt':
        raise RuntimeError('Actual Stack asset audit is outside the exact owned state directory')
    audit_path = base / 'asset-verification.json'
    for path in (audit_path, *audit_path.parents):
        if path.exists() and (path.is_symlink() or getattr(path.stat(), 'st_file_attributes', 0) & 1024):
            raise RuntimeError('Reparse Stack asset audit')
    row = read(audit_path).get('assets', {}).get('gateway')
    expected = runtime['expected_binary']
    if (not isinstance(row, dict) or row.get('match') is not True or row.get('sha256') != expected['sha256']
        or row.get('expected_sha256') != expected['sha256'] or row.get('bytes') != expected['bytes']
        or Path(row.get('path', '')).resolve(strict=True) != Path(expected['path'])):
        raise RuntimeError('Actual Stack asset audit does not bind the selected candidate')
    return {'passed': True, 'asset_verification_path': str(audit_path),
            'asset_verification_sha256': sha(audit_path), 'gateway': row,
            'scope': 'Actual constructor audit before first charge or service start'}


def digest_leaves(value):
    if isinstance(value, dict):
        return set().union(*(digest_leaves(v) for v in value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*(digest_leaves(v) for v in value)) if value else set()
    return {value} if isinstance(value, str) else set()


def freeze_common():
    """Source-only freeze; deliberately independent of the future v4 execution plan."""
    if COMMON.exists():
        raise FileExistsError('Never overwrite the common source freeze')
    prior = read(BASE / 'matrix-timed-v3-plan.json')
    names = set(prior['script_sha256']) | REQUIRED_SOURCES
    for name, digest in prior['script_sha256'].items():
        if sha(BASE / name) != digest:
            raise RuntimeError('Prior accepted helper changed: ' + name)
    reviews = {}
    for path, source in zip(REVIEWS, (TAP / 'io_shim_v2/native_phase_log_tap.py', BASE / 'native_phase_log_gate_v1.py')):
        review = read(path)
        if review.get('accepted') is not True or sha(source) not in digest_leaves(review):
            raise RuntimeError('Independent review does not accept the current source: ' + str(path))
        reviews[str(path)] = sha(path)
    parent_gate.verify_plan()
    native = dict(prior['native_source_sha256'])
    stdlib = Path(inspect.getsourcefile(logging.Logger.makeRecord)).resolve()
    native[str(stdlib)] = sha(stdlib)
    value = {'schema': 'phase_log_common_source_freeze_v2', 'source_only_no_execution_admission': True,
        'at_utc': utc(), 'script_sha256': {name: sha(BASE / name) for name in sorted(names)},
        'native_source_sha256': native, 'accepted_reviews_sha256': reviews,
        'runner_source_sha256': hashlib.sha256(runner_source().encode()).hexdigest(),
        'observer_plan_sha256': sha(parent_gate.PLAN_PATH), 'parent_v4_execution_plan_required': False,
        'limits': LIMITS, 'arm_prediction_bytes': PREDICTION, 'arm_charge_seconds': CHARGE,
        'protected_hold_seconds': HOLD, 'inherited_charged_floor_seconds': INHERITED,
        'probe_confirmation': 'pending real native8; no performance/formal qualification'}
    old = BASE / 'phase-log-functional-001'
    previous = [BASE/'phase_log_functional_probe_v1.py', BASE/'test_phase_log_functional_probe_v1.py',
        BASE/'phase-log-common-source-plan-v1.json', old/'protocol.json', old/'dispatch-lock.json', old/'checkpoint.json',
        old/'c002/nt/asset-verification.json', old/'c002/nt/lifecycle.jsonl']
    previous += list((old/'batches').rglob('*.partial.json'))
    if sha(BASE/'phase-log-common-source-plan-v1.json') != '80dc08b0bbe59dff0ad13a37130d4b87de1fd3833e53aeaab4e3a18b956890f3':
        raise RuntimeError('Retained failed v1 common freeze changed')
    value['prior_failed_probe_v1_sha256'] = {str(path): sha(path) for path in previous}
    value['v2_change'] = 'Use verify_frozen returned graph; bind candidate/runtime tuple and actual constructor audit before charge/services'
    write_new(COMMON, value)
    return value


def verify_common():
    value = read(COMMON)
    if value.get('schema') != 'phase_log_common_source_freeze_v2' or value.get('source_only_no_execution_admission') is not True:
        raise RuntimeError('Wrong source-only common freeze')
    if not REQUIRED_SOURCES.issubset(value.get('script_sha256', {})):
        raise RuntimeError('Incomplete mandatory tap/probe source freeze')
    for key, expected in (('arm_prediction_bytes', PREDICTION), ('arm_charge_seconds', CHARGE),
                          ('protected_hold_seconds', HOLD), ('inherited_charged_floor_seconds', INHERITED)):
        if value.get(key) != expected:
            raise RuntimeError('Probe resource/budget drift: ' + key)
    for name, digest in value['script_sha256'].items():
        if sha(BASE / name) != digest:
            raise RuntimeError('Frozen probe/source helper changed: ' + name)
    for name, digest in value['native_source_sha256'].items():
        if sha(Path(name)) != digest:
            raise RuntimeError('Native source changed: ' + name)
    if set(value.get('accepted_reviews_sha256', {})) != {str(p) for p in REVIEWS}:
        raise RuntimeError('Missing exact independent source reviews')
    for name, digest in value['accepted_reviews_sha256'].items():
        if sha(Path(name)) != digest or read(name).get('accepted') is not True:
            raise RuntimeError('Source review changed')
    if hashlib.sha256(runner_source().encode()).hexdigest() != value['runner_source_sha256']:
        raise RuntimeError('Functional runner changed')
    if sha(parent_gate.PLAN_PATH) != value['observer_plan_sha256']:
        raise RuntimeError('Original observer source plan changed')
    parent_gate.verify_plan()
    for name, digest in value.get('prior_failed_probe_v1_sha256', {}).items():
        if sha(Path(name)) != digest:
            raise RuntimeError('Original failed v1 evidence changed: ' + name)
    return value


def prefix_bytes():
    import matrix_workload_v1 as master
    source = BASE / 'matrix-001/data/c008'
    expected = list(itertools.islice(master.rows(), COUNT))
    result = []
    for index, name in enumerate(('requests.jsonl', 'labels.jsonl')):
        with (source / name).open('rb') as stream:
            content = b''.join(stream.readline() for _ in range(COUNT))
        if content != b''.join(master.line(pair[index]) for pair in expected):
            raise RuntimeError('Mechanical original6000-master first8 prefix changed')
        result.append(content)
    return result, {'requests': COUNT, 'NEW': 4, 'REPEAT': 4,
        'source_files_sha256': {str(source / name): sha(source / name) for name in ('requests.jsonl', 'labels.jsonl')},
        'generator_sha256': sha(BASE / 'matrix_workload_v1.py')}


def functional_command(info, out, inputs, count=COUNT, concurrency=CONCURRENCY, workers=WORKERS):
    import acquire_timeout_diagnostic_runner_v4 as frozen
    if (count, concurrency, workers) != (COUNT, CONCURRENCY, WORKERS):
        raise ValueError('Only native8/C2/workers2 is authorized')
    argv = frozen.command(info, out, inputs, count, concurrency, workers)
    argv[argv.index('--log-level') + 1] = 'NOTICE'
    return argv


def validate_cli(argv):
    from aiperf.cli_commands.profile import app
    from aiperf.config.flags.resolver import resolve_config
    _, bound, unused = app.parse_args(argv[2:], exit_on_error=False, print_error=False)
    cli = bound.arguments['cli_config']; cfg = resolve_config(cli, cli.config_file).benchmark
    phases = cfg.get_profiling_phases(); dataset = cfg.get_default_dataset()
    p = phases[0]
    if (unused or len(phases) != 1 or str(p.type) != 'concurrency' or (p.requests, p.concurrency, p.duration) != (8, 2, None)
        or p.sessions is not None or p.prefill_concurrency is not None or p.adaptive_scale
        or cfg.runtime.workers != 2 or cfg.runtime.record_processors != 4 or str(cli.log_level) != 'NOTICE'
        or str(dataset.format) != 'mooncake_trace' or str(dataset.sampling) != 'sequential'
        or not cli.disable_auto_fixed_schedule or str(dataset.cache_bust.target) != 'none'):
        raise RuntimeError('Functional native8/C2/RP4/count-only command drift')
    return {'passed': True, 'phase': p.model_dump(mode='json', exclude_none=True),
            'workers': 2, 'record_processors': 4, 'functional_only': True}


def runner_source():
    c = controller(); source = c.runner_source(2)
    changes = {'count, concurrency, workers = (1200, 2, 2)': 'count, concurrency, workers = (8, 2, 2)',
        "case = 'c002-' + role": "case = 'phase-log-gateway-8'",
        "'scope': 'exploratory_native_timed_matrix_v4'": "'scope': 'nonscore_native_phase_log_functional_v2'"}
    for before, after in changes.items():
        source = c.once(source, before, after)
    old = f"root / 'checkpoint-{c.tag(2)}.json'"
    if source.count(old) != 2:
        raise RuntimeError('Frozen checkpoint adaptation anchor changed')
    return source.replace(old, "root / 'checkpoint.json'")


def local_runner(root):
    c = controller(); donor = c.local_runner(root, 2)
    module = types.ModuleType('_owned_phase_log_functional_probe'); module.__file__ = str(Path(__file__))
    exec(compile(runner_source(), str(Path(__file__)) + '::count8-runner', 'exec'), module.__dict__)
    module.environment = donor.environment; module.command = functional_command; module.ROOT = Path(root)
    module.reset_live_inventory_action(root)
    return module


def prepare(root=ROOT):
    root = root_path(root)
    if root.exists():
        raise FileExistsError('Retain every existing functional probe root; never overwrite')
    content, prefix = prefix_bytes()
    common = verify_common() if COMMON.exists() else freeze_common()
    g = controller().graph(); identity = g.acquire.verify_identity(root)
    verify_runtime_graph({'candidate': identity}, g)
    old, scripts = g.acquire.collection_sources()
    root.mkdir(); (root / 'c002').mkdir()
    for name, data in zip(('requests.jsonl', 'labels.jsonl'), content):
        with (root / name).open('xb') as stream:
            stream.write(data)
    preview = functional_command({'endpoint': 'http://127.0.0.1:1/v1/chat/completions', 'api_key': 'offline'},
        root / 'preview', root / 'requests.jsonl')
    protocol = {'schema': 'native_phase_log_functional_probe_v2', 'scope': SCOPE,
        'score_eligible': False, 'formal_acceptance': False, 'requests_per_arm': 8,
        'expected_windows': 1, 'concurrency': 2, 'workers': 2, 'capacity': 1024, 'planned_cohorts': {'NEW': 4, 'REPEAT': 4},
        'input_sha256': sha(root / 'requests.jsonl'), 'workload_sha256': sha(root / 'requests.jsonl'),
        'labels_sha256': sha(root / 'labels.jsonl'), 'prefix': prefix, 'candidate': identity,
        'configuration_overlay': g.acquire.OVERLAY, 'acquire_timeout_ms': 2, 'four_primes_excluded': True,
        'native_cli': preview, 'native_cli_resolved': validate_cli(preview),
        'script_sha256': {**scripts, **common['script_sha256']},
        'native_export_source_sha256': old['native_export_source_sha256'], 'common_source_plan_sha256': sha(COMMON),
        'whole_prediction_bytes': PREDICTION, 'pure_load_charge_seconds': CHARGE, 'formal_hold_seconds': HOLD,
        'auxiliary_wall_forecast_seconds': 2000, 'native_outer_seconds': 240, 'limits': LIMITS,
        'purpose': 'Count-only8 real native cross-process phase LogRecord tap; no60s or performance claim'}
    write_new(root / 'protocol.json', protocol)
    return protocol


def verify_frozen(root):
    common = verify_common(); protocol = read(root / 'protocol.json')
    if (protocol.get('scope') != SCOPE or protocol.get('requests_per_arm') != COUNT or protocol.get('concurrency') != 2
        or protocol.get('expected_windows') != 1 or protocol.get('common_source_plan_sha256') != sha(COMMON)
        or protocol.get('score_eligible') is not False):
        raise RuntimeError('Functional purpose/protocol drift')
    for name, field in (('requests.jsonl', 'input_sha256'), ('labels.jsonl', 'labels_sha256')):
        if sha(root / name) != protocol[field]:
            raise RuntimeError('Frozen functional8 input changed')
    g = controller().graph(); g.bench.verify_scripts(protocol); g.acquire.verify_identity(root)
    verify_runtime_graph(protocol, g)
    return protocol, g


def preflight(root=ROOT):
    root = root_path(root); protocol, g = verify_frozen(root)
    review = read(root / 'controller-review.json')
    if (review.get('accepted') is not True or review.get('protocol_sha256') != sha(root / 'protocol.json')
        or review.get('common_source_plan_sha256') != sha(COMMON)):
        raise RuntimeError('Exact functional probe independent review missing')
    if (root / 'dispatch-lock.json').exists():
        raise RuntimeError('Consumed functional probe is never repeated')
    if g.acquire.build_temp_state(g.acquire.ROUND)['empty_or_cleaned'] is not True:
        raise RuntimeError('Owned build staging not empty')
    stock = inventory(frozen_roots(BASE / 'constraints-audit.json')); charged = g.bench.charged()
    if stock['errors'] or charged < INHERITED:
        raise RuntimeError('Incomplete inventory or ledger regression')
    verdict = check(logical_bytes=stock['logical_bytes'], allocated_bytes=stock['allocated_bytes'], projected_bytes=PREDICTION,
        available_memory_bytes=psutil.virtual_memory().available, free_disk_bytes=psutil.disk_usage(BASE.anchor).free,
        charged_seconds=charged, reserved_seconds=CHARGE + HOLD, candidate_slots_consumed=3, candidate_slot=3)
    verdict.update(at_utc=utc(), scope=SCOPE, inventory=stock, charged_seconds=charged,
        prediction_bytes=PREDICTION, charge_seconds=CHARGE, formal_hold_seconds=HOLD,
        protocol_sha256=sha(root / 'protocol.json'), common_source_plan_sha256=sha(COMMON))
    save(root / 'admission.json', verdict)
    if verdict['admitted'] is not True:
        raise RuntimeError('Functional probe fresh admission denied: ' + repr(verdict['failures']))
    return verdict


def verify_closed(batch, root):
    import independent_verify as strict
    from matrix_timed_verify_v2 import rows
    from native_phase_log_gate_v1 import verify as phase_verify
    from record_end_observation_gate_v2 import verify as marker_verify
    phase = phase_verify(batch, cap=COUNT, duration=None)
    write_new(batch / 'native-phase-log-verification.json', phase)
    if phase.get('passed') is not True:
        raise RuntimeError('Original native phase capture failed')
    full = strict.verify(batch, 'l3', COUNT, labels=root / 'labels.jsonl', inputs=root / 'requests.jsonl', protocol=root / 'protocol.json')
    write_new(batch / 'independent-verification.json', full)
    if full.get('passed') is not True:
        raise RuntimeError('Original complete SSE/ID/header/source verification failed')
    expected = {}
    for record in rows(batch / 'artifacts/profile_export_raw.jsonl'):
        uuid = record['metadata']['x_request_id']; start = record['start_perf_ns']
        if not uuid or uuid in expected or type(start) is not int or start <= 0:
            raise RuntimeError('Raw UUID/start missing or duplicate')
        expected[uuid] = start
    if len(expected) != COUNT:
        raise RuntimeError('Whole functional population differs from8')
    marker = marker_verify(batch / 'artifacts/native-record-end-v1', expected, expected_count=COUNT)
    write_new(batch / 'record-end-observation-verification.json', marker)
    if marker.get('passed') is not True:
        raise RuntimeError('Read-marker coverage failed')
    parent_gate.bind_parent_closure_to_gate(phase['parent_closure'], marker)
    write_new(batch / 'native-processor-ownership-verification.json', controller().processor_links(batch,
        {'strict_result': full, 'expected_UUID_start': expected, 'issued_count': COUNT}, marker))
    for name, digest in phase['source_artifact_sha256'].items():
        if sha(Path(name)) != digest:
            raise RuntimeError('Original phase capture changed after whole-population verification')
    return {'phase': phase, 'strict': full, 'marker': marker}


def execute(root=ROOT):
    root = root_path(root)
    if (root / 'dispatch-lock.json').exists() or (root / 'checkpoint.json').exists() or (root / 'batches' / CASE).exists():
        raise RuntimeError('Consumed probe is never repeated')
    g = controller().graph(); stack = None; started = time.monotonic()
    state = {'scope': SCOPE, 'state': 'preparing', 'expected_windows': 1, 'completed_windows': 0,
        'score_eligible': False, 'formal_pairs_completed': 0, 'started_at_utc': utc()}
    with g.bench.dispatch_guard(SCOPE):
        preflight(root); protocol, g = verify_frozen(root)
        runtime = verify_runtime_graph(protocol, g)
        write_new(root / 'dispatch-lock.json', {'pid': psutil.Process().pid, 'create_time': psutil.Process().create_time(),
            'at_utc': utc(), 'protocol_sha256': sha(root / 'protocol.json')})
        try:
            g.bench.live_arm_admission(root, CASE + '-setup', PREDICTION)
            stack = g.Stack(root / 'c002', capacity=1024, base_name='nt', owner_root=root)
            assets = verify_stack_assets(protocol, g, stack)
            write_new(root / 'preactivation-runtime-binding.json', {'runtime': runtime, 'Stack_assets': assets, 'at_utc': utc()})
            g.bench.event(event='LOAD_CHARGED_BEFORE_ACTIVATION', phase=SCOPE, path=str(root), arm='gateway',
                charged_seconds=CHARGE, charged_total_seconds=g.bench.charged() + CHARGE,
                rule='count-only8/C2 native within240outer+10precharge250; no refund; formalhold14640 unchanged')
            stack.start_dependencies(); g.bench.live_arm_admission(root, CASE, PREDICTION)
            local_runner(root).run_arm(stack, root, 'gateway', root / 'requests.jsonl', state, pilot=True)
            base = stack.base; g.acquire.close_role_stack(stack, 'gateway'); stack = None
            batch = root / 'batches' / CASE
            save(batch / 'configuration-verification.json', g.acquire.verify_actual_config(batch, 'control-2ms'))
            g.bench.final_resources(batch); g.acquire.final_role_resources(batch, base)
            verify_frozen(root); seal(batch); verify_closed(batch, root); verify_frozen(root)
            g.bench.final_resources(batch); g.acquire.final_role_resources(batch, base)
            state.update(state='complete', completed_windows=1, capture_integrity=True, formal_acceptance=False)
        except Exception as error:
            state.update(state='incomplete', failure=repr(error), traceback=traceback.format_exc()); raise
        finally:
            if stack is not None:
                try:
                    g.acquire.close_role_stack(stack, 'failed-functional-probe')
                except Exception as error:
                    state.update(state='incomplete', cleanup_failure=repr(error))
            state['finished_at_utc'] = utc(); save(root / 'checkpoint.json', state)
            save(root / 'auxiliary-wall.json', {'actual_wall_seconds': time.monotonic() - started,
                'forecast_seconds': 2000, 'scope': 'deps/prime/native8/export/drain/verification; no performance score'})
            g.bench.event(event='PHASE_CLOSED', phase=SCOPE, path=str(root), state=state['state'],
                completed_windows=state['completed_windows'], failure=state.get('failure'))
    return state


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'preflight', 'run')); args = parser.parse_args()
    if args.action == 'prepare': value = prepare()
    elif args.action == 'preflight':
        with controller().graph().bench.dispatch_guard(SCOPE + '-preflight'): value = preflight()
    else: value = execute()
    print(json.dumps({'action': args.action, 'state': value.get('state'), 'scope': SCOPE, 'formal_acceptance': False}))
