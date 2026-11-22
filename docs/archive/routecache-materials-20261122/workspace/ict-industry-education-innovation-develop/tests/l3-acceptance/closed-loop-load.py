"""Closed-loop concurrency controller for the 1..200 worker acceptance campaign.

Separately frozen and opt-in: ordinary performance entry stays closed. This
controller owns admission, process windows, the closed-loop clients and final
cleanup. It reuses the frozen stack, control/FINALIZED lifecycle, raw-response
guard, source gate and resource monitor; it does not dispatch more than the
registered worker count of HTTP requests and never retries to pass.

Every execution window is bound by an independent Ed25519 approval that names
the exact window, workload manifest, resource model and controller identity.
"""
from __future__ import annotations

import argparse
import base64
import datetime
from fractions import Fraction
import importlib.util
import json
import os
import re
from pathlib import Path
import subprocess
import threading
import time
import traceback

import requests

import semantic_perf as P
import storage_diagnostic as D
from client_control import ControlledClient
from extreme_load import FailureAwareGuard, source_gate
from extreme_load_stack import (ExtremeStack, RuntimeSampler, configuration_differences,
                                gateway_overrides, inspect_v9, resource_snapshot,
                                assert_no_unowned_heavy_work)
from l3harness import API_KEY
from perf_day_sources import audit_face

REPO = Path(__file__).resolve().parents[2]
MIB = 1048576
GIB = 1073741824
MAX_CONCURRENCY = 200
WINDOW_SECONDS = {"screen": 60, "formal": 600}
WINDOW_ROUNDS = {"screen": 1, "formal": 3}
SETUP_RESERVE_SECONDS = 10
TOTAL_BUDGET_SECONDS = 86400
PRIOR_CHARGED_SECONDS = 4660
AUDIT_RESERVE_BYTES = 112 * MIB
FINISH_RESERVE_BYTES = 64 * MIB
OBSERVER_CAP_BYTES = 20 * MIB

C_ED25519_PUBLIC_KEY_HEX = 'e6b8da23d3e719e5f06f2e6c7a00d71f427e6782dd9f2d52312573ccdeb07770'
C_KEY_ID = 'closed-loop-concurrency-c-ed25519-v1'
APPROVAL_PREFIX = b'routecache-concurrency-controller-approval-v1\x00'
CONTROLLER_IDENTITY = 'controller-identity-v1.json'
APPROVAL_DIR = 'c/controller-approval-v1-'
CONTROLLER_FILES = (
    'tests/l3-acceptance/closed_loop_load.py',
    'tests/l3-acceptance/closed_loop_workload.py',
    'tests/l3-acceptance/closed_loop_audit.py',
    'tests/l3-acceptance/test_closed_loop_load.py',
    'tests/l3-acceptance/test_closed_loop_workload.py',
    'tools/loadgen/main.go',
    'tools/loadgen/trace.go',
    'tools/loadgen/protocol.go',
    'tools/loadgen/main_test.go',
    'tools/loadgen/trace_shard_test.go',
    'docs/interfaces/tests.md',
)
ROOT_FILES = ('tools/m16/path_budget.py', 'tools/m16/storage_diagnostic.py',
              'tools/m16/extreme_load_audit_v4.py', 'entry/run_closed_loop.py')


def controller_paths(root):
    paths = {name: (REPO / name).resolve() for name in CONTROLLER_FILES}
    paths.update({name: (Path(root) / name).resolve() for name in ROOT_FILES})
    return {str(path): path for path in paths.values()}


def sha(path):
    import hashlib
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(MIB), b''):
            digest.update(chunk)
    return digest.hexdigest()


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)


def read(path):
    import json as _json
    return _json.loads(Path(path).read_bytes())


def event(root, event_name, **data):
    row = dict(event=event_name, unix_ns=time.time_ns(), monotonic_ns=time.monotonic_ns(), **data)
    with (root / 'main' / 'execution-ledger.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(row, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')
    print(json.dumps(row, ensure_ascii=True), flush=True)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=REPO).decode('utf-8', 'replace').strip()


def check_frozen(root):
    """Recompute every frozen source, controller and input binding."""
    manifest = read(root / 'source-manifest.json')
    identity = read(root / CONTROLLER_IDENTITY)
    if identity.get('schema') != 'closed_loop_controller_identity_v1':
        raise ValueError('controller identity schema differs')
    if identity.get('source_manifest_sha256') != sha(root / 'source-manifest.json'):
        raise ValueError('controller identity does not bind the source manifest')
    recorded = {row['path']: row['sha256'] for row in manifest['sources']}
    files = identity.get('files')
    expected = controller_paths(root)
    if not isinstance(files, dict) or set(files) != set(expected):
        raise ValueError('controller file set differs')
    for name, digest in files.items():
        path = expected[name]
        if not path.is_file() or sha(path) != digest or recorded.get(name) != digest:
            raise ValueError('controller source identity drift: ' + name)
    for row in manifest['sources']:
        if sha(row['path']) != row['sha256']:
            raise ValueError('frozen source drift: ' + row['path'])
    bindings = read(root / 'frozen-input-bindings.json')
    for name, digest in bindings['files'].items():
        if sha(root / name) != digest:
            raise ValueError('frozen protocol/workload/resource input drift: ' + name)
    return manifest


def _path_budget(root, batch, collection):
    path = root / 'tools/m16/path_budget.py'
    if sha(path) != read(root / CONTROLLER_IDENTITY)['files'][str(path.resolve())]:
        raise ValueError('path budget tool drifted')
    spec = importlib.util.spec_from_file_location('closed_loop_path_budget', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.evaluate(root, batch, collection)
    if not result['passes_hard_limit'] or not result['meets_recommended_margin']:
        raise ValueError('Qdrant atomicwrite path budget exceeded: ' + json.dumps(result))
    return result


def _load_budget(root):
    budget = read(root / 'budget-plan.json')
    if budget.get('prior_charged_seconds') != PRIOR_CHARGED_SECONDS:
        raise ValueError('prior charge differs from the 4660 s checkpoint')
    if budget.get('limit_seconds') != TOTAL_BUDGET_SECONDS:
        raise ValueError('total budget limit differs')
    ledger = root / 'main/load-time-ledger.jsonl'
    charged = PRIOR_CHARGED_SECONDS
    if ledger.exists():
        for line in ledger.read_bytes().splitlines():
            if line.strip():
                row = json.loads(line)
                charged += row['reserved_seconds']
    return budget, charged, ledger


def _deadline_open(root, seconds):
    clock = read(root / 'main/timebox.json')
    cutoff = datetime.datetime.fromisoformat(clock['last_new_load_at_asia_shanghai']).timestamp()
    deadline = datetime.datetime.fromisoformat(clock['deadline_asia_shanghai']).timestamp()
    now = time.time()
    if now >= cutoff or now + seconds + 600 >= deadline:
        raise ValueError('absolute load cutoff/deadline reached')
    return clock


def _window_scope(root, name, arm, concurrency, seconds, stage, round_number, seed):
    window_path = root / 'main/windows' / (name + '.json')
    window = read(window_path)
    policy_path = root / 'main/concurrency-policy.json'
    policy = read(policy_path)
    protocol_path = root / 'protocol.json'
    protocol = read(protocol_path)
    admission_path = root / 'c/concurrency-admission.json'
    admission = read(admission_path)
    workload_path = Path(window['workload_manifest'])
    if sha(workload_path) != window['workload_manifest_sha256']:
        raise ValueError('workload manifest drift')
    workload = read(workload_path)
    if (policy.get('protocol_sha256') != sha(protocol_path) or
        window.get('protocol_sha256') != sha(protocol_path) or
        window.get('policy_sha256') != sha(policy_path) or
        admission.get('protocol_sha256') != sha(protocol_path) or
        admission.get('policy_sha256') != sha(policy_path) or
        admission.get('approved') is not True or
        admission.get('allowed_windows', {}).get(name) != sha(window_path)):
        raise ValueError('protocol/policy/window/independent admission mismatch')
    if (window.get('name') != name or window.get('arm') != arm or
        window.get('concurrency') != concurrency or window.get('seconds') != seconds or
        window.get('stage') != stage or window.get('round') != round_number or
        window.get('seed_mock') != seed or window.get('load_model') != 'closed_loop_client_workers' or
        window.get('scenario') != 'half-repeat-half-new' or window.get('worker_shards') is not True or
        window.get('max_inflight') != MAX_CONCURRENCY or seconds != WINDOW_SECONDS.get(stage) or
        window.get('send_window_seconds') != seconds or window.get('drain_seconds') != 30 or
        window.get('setup_reserve_seconds') != SETUP_RESERVE_SECONDS or
        window.get('formal_cap') != workload.get('formal_cap') or
        window.get('candidate_package_sha256') != sha(root / 'candidate-package-v1.json') or
        window.get('thresholds') != policy.get('thresholds') or
        window.get('minimum_samples') != policy.get('minimum_samples', {}).get(stage) or
        not 1 <= round_number <= WINDOW_ROUNDS.get(stage, 0)):
        raise ValueError('window invocation differs from the admitted identity')
    if (workload.get('concurrency') != concurrency or workload.get('formal_seconds') != seconds or
        workload.get('seed') != window.get('seed_input') or workload.get('schema') != 'closed_loop_workload_v1'):
        raise ValueError('workload scope differs from the window')
    for item in workload['files'].values():
        if sha(item['path']) != item['sha256']:
            raise ValueError('frozen input drift: ' + str(item['path']))
    return window, window_path, policy, policy_path, protocol, protocol_path, admission_path, workload


def _signed_preflight(root, name, arm, concurrency, seconds, stage, round_number, seed):
    """All reads and Ed25519 checks precede lock, reservation and charge."""
    if not re.fullmatch(r'c[0-9]{3}-(?:d|o)', name):
        raise ValueError('plain unique closed-loop cell name required')
    check_frozen(root)
    window, window_path, policy, policy_path, protocol, protocol_path, admission_path, workload = _window_scope(
        root, name, arm, concurrency, seconds, stage, round_number, seed)
    budget, charged, ledger = _load_budget(root)
    reserved = seconds + SETUP_RESERVE_SECONDS
    if charged + reserved > TOTAL_BUDGET_SECONDS:
        raise ValueError('total pure-load budget exhausted: ' + str(charged) + '+' + str(reserved))
    _deadline_open(root, seconds)
    window_budget = policy.get('budget', {})
    if (window_budget.get('screen_seconds') != 28000 or window_budget.get('formal_maximum_seconds') != 14640 or
        window_budget.get('prior_seconds') != PRIOR_CHARGED_SECONDS or
        window_budget.get('registered_estimate_seconds') != 47300 or
        window_budget.get('campaign_limit_seconds') != TOTAL_BUDGET_SECONDS):
        raise ValueError('registered budget plan differs')
    batch = root / 'batches' / name
    if batch.exists() or (root / 'main' / ('controller-reservation-v1-' + name + '.json')).exists():
        raise ValueError('execution identity consumed')
    ledger_path = root / 'main/execution-ledger.jsonl'
    if ledger_path.exists() and any(json.loads(line).get('name') == name
                                    for line in ledger_path.read_bytes().splitlines()):
        raise ValueError('execution identity already activated')
    resource_model_path = Path(window['resource_model'])
    if sha(resource_model_path) != window['resource_model_sha256']:
        raise ValueError('resource model drift')
    approval_path = root / (APPROVAL_DIR + name + '.json')
    approval = read(approval_path)
    payload = approval.get('payload')
    required = {'schema', 'key_id', 'controller_identity_sha256', 'source_manifest_sha256',
                'concurrency_admission_sha256', 'window_name', 'window_sha256',
                'workload_manifest_sha256', 'resource_model_sha256', 'budget_plan_sha256',
                'not_before_unix', 'expires_unix'}
    if not isinstance(payload, dict) or set(payload) != required:
        raise ValueError('invalid C approval payload')
    if any(isinstance(value, float) for value in payload.values()):
        raise ValueError('floating approval values forbidden')
    message = APPROVAL_PREFIX + json.dumps(payload, sort_keys=True, separators=(',', ':'),
                                          ensure_ascii=False, allow_nan=False).encode('utf-8')
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        signature = base64.b64decode(approval['signature_base64'], validate=True)
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(C_ED25519_PUBLIC_KEY_HEX)).verify(signature, message)
    except Exception as exc:
        raise ValueError('C signature invalid') from exc
    now = time.time()
    if (payload['schema'] != 'concurrency_controller_approval_v1' or payload['key_id'] != C_KEY_ID or
        payload['controller_identity_sha256'] != sha(root / CONTROLLER_IDENTITY) or
        payload['source_manifest_sha256'] != sha(root / 'source-manifest.json') or
        payload['concurrency_admission_sha256'] != sha(admission_path) or
        payload['window_name'] != name or payload['window_sha256'] != sha(window_path) or
        payload['workload_manifest_sha256'] != sha(Path(window['workload_manifest'])) or
        payload['resource_model_sha256'] != sha(resource_model_path) or
        payload['budget_plan_sha256'] != sha(root / 'budget-plan.json') or
        type(payload['not_before_unix']) is not int or type(payload['expires_unix']) is not int or
        not payload['not_before_unix'] <= now < payload['expires_unix']):
        raise ValueError('C approval binding or validity differs')
    return dict(payload=payload, reserved=reserved, window=window, window_path=window_path,
                policy=policy, policy_path=policy_path, protocol=protocol, protocol_path=protocol_path,
                budget=budget, charged=charged, ledger=ledger, workload=workload)


def _failure_receipt(root, folder, name, arm, concurrency, seconds, stage, round_number, seed, reason, detail):
    review = dict(schema='closed_loop_independent_audit_v1', run_id=name, arm=arm,
                  concurrency=concurrency, formal_seconds=seconds, stage=stage, round=round_number,
                  rng_seed=seed, experiment_valid=False, dual_metric_pass=None,
                  planned=0, actual_HTTP_started=0, complete_success=0,
                  all_planned_failure_or_undispatched=0, reason=reason, detail=detail)
    save(folder / 'not-activated-receipt.json', review)
    event(root, 'CELL_NOT_ACTIVATED', **review)
    return review


def make_plan(root, signed, name, arm, concurrency, seconds, stage, round_number, seed):
    v9 = Path(read(root / 'protocol.json')['v9_root'])
    plan = read(v9 / 'main/pdh901-plan.json')
    folder = root / 'batches' / name
    folder.mkdir(parents=True, exist_ok=False)
    window = signed['window']
    workload = signed['workload']
    workload_path = Path(window['workload_manifest'])
    workload_dir = workload_path.parent
    collection = 'cl_' + name.replace('-', '_')
    plan.update(schema='closed_loop_batch_v1', run_id=name, arm=arm, concurrency=concurrency,
                concurrency_limit=MAX_CONCURRENCY, load_model='closed_loop_client_workers',
                worker_shards=True, scenario='half-repeat-half-new', repeat_fraction=0.5,
                formal_seconds=seconds, stage=stage, round=round_number, rng_seed=seed,
                protocol_sha256=sha(root / 'protocol.json'), budget_root=str(folder),
                out=str(folder / 'run'), master_root=str(root), ports=read(root / 'protocol.json')['ports'],
                collection=collection, wall_limit_seconds=seconds + 1200,
                min_available_memory_bytes=7 * GIB, next_action_memory_reserve_bytes=512 * MIB,
                min_free_disk_bytes=32 * GIB, gzip_closed_gateway_logs=arm != 'D',
                drain_seconds=30, request_timeout_seconds=30, max_tokens=512,
                business_chat_cap=workload['files']['source-trace.jsonl']['rows'] +
                    workload['files']['warmup-trace.jsonl']['rows'] + workload['formal_cap'],
                input_seed=workload['seed'],
                workload_manifest=str(workload_path), workload_manifest_sha256=sha(workload_path),
                mock_port=read(root / 'protocol.json')['ports']['mock'],
                targets=[f"http://127.0.0.1:{read(root / 'protocol.json')['ports']['mock' if arm == 'D' else 'gateway']}"],
                window=dict(path=str(signed['window_path']), sha256=sha(signed['window_path'])),
                resource_model=dict(path=str(window['resource_model']),
                                    sha256=sha(window['resource_model'])))
    plan['assets']['gateway_binary'] = read(root / 'candidate-package-v1.json')['binary']
    plan['assets']['loadgen_binary'] = read(root / 'candidate-package-v1.json')['loadgen_binary']
    plan['assets']['gateway_binary']['built_for'] = 'candidate-2-pagination'
    plan['candidate_package'] = dict(path=str(root / 'candidate-package-v1.json'),
                                     sha256=sha(root / 'candidate-package-v1.json'))
    plan['phases'] = [
        dict(name='source', count=workload['files']['source-trace.jsonl']['rows'],
             trace_path=workload['files']['source-trace.jsonl']['path'],
             trace_sha256=workload['files']['source-trace.jsonl']['sha256'],
             concurrency=1, dispatch='fifo', send_window_seconds=None,
             estimated_increment_bytes=32 * MIB, settle_after_seconds=0),
        dict(name='warmup', count=workload['files']['warmup-trace.jsonl']['rows'],
             trace_path=workload['files']['warmup-trace.jsonl']['path'],
             trace_sha256=workload['files']['warmup-trace.jsonl']['sha256'],
             concurrency=min(concurrency, 8), dispatch='fifo', send_window_seconds=None,
             estimated_increment_bytes=64 * MIB, settle_after_seconds=0),
        dict(name='measured', count=workload['files']['formal-trace.jsonl']['rows'],
             trace_path=workload['files']['formal-trace.jsonl']['path'],
             trace_sha256=workload['files']['formal-trace.jsonl']['sha256'],
             concurrency=concurrency, dispatch='worker_shards', send_window_seconds=seconds,
             estimated_increment_bytes=max(32 * MIB, workload['formal_cap'] * 35000),
             settle_after_seconds=0),
    ]
    plan['gateway_overrides'] = gateway_overrides(plan, arm, plan['ports'], plan['collection'])
    argv = plan['mock_argv']
    argv[argv.index('-addr') + 1] = f"127.0.0.1:{plan['ports']['mock']}"
    argv[argv.index('-rng-seed') + 1] = str(seed)
    model = read(Path(window['resource_model']))
    cap = int(workload['formal_cap'])
    plan['growth_calibration'] = dict(path=str(window['resource_model']),
                                      sha256=sha(window['resource_model']),
                                      components_bytes=model['components_bytes'],
                                      scope=model['scope'])
    plan['growth_forecast'] = dict(fixed_bytes=model['fixed_bytes'],
                                   per_request_bytes=model['per_request_bytes'],
                                   decoded_per_request_bytes=model['decoded_per_request_bytes'])
    plan['runtime_sampler_cap_bytes'] = _observer_cap(root, seconds)
    plan['observer_budget'] = dict(path=str(root / 'main/observer-budget.json'),
                                   sha256=sha(root / 'main/observer-budget.json'))
    plan['source_limits'].update(max_requests=cap + 68, max_origins=cap + 68, max_pending=cap + 68,
                                 max_sources=(cap + 68) * 4, max_versions=(cap + 68) * 8,
                                 max_events=(cap + 68) * 96 + 256)
    plan['capture_limits']['max_events'] = (cap + 68) * 96 + 256
    for key in ('calendar_continuation_authorization', 'capacity_evidence', 'formal_protocol_path',
                'formal_protocol_sha256', 'series_supplement', 'routing_candidate_supplement',
                'correctness_supplement', 'lifecycle_supplement', 'resource_supplement',
                'data_manifest_path', 'data_manifest_sha256', 'prefix_manifest_path',
                'prefix_manifest_sha256'):
        plan.pop(key, None)
    save(folder / 'plan.json', plan)
    event(root, 'CELL_PLANNED', name=name, arm=arm, concurrency=concurrency, seconds=seconds,
          stage=stage, round=round_number, business_planned=cap,
          plan_sha256=sha(folder / 'plan.json'))
    return folder, plan


def _observer_cap(root, seconds):
    policy_path = root / 'main/observer-budget.json'
    policy = read(policy_path)
    try:
        review = read(root / 'c/observer-budget-review.json')
    except (OSError, ValueError) as exc:
        raise ValueError('observer cap not independently frozen') from exc
    cap = policy.get('caps_by_seconds', {}).get(str(seconds), policy.get('cap_bytes', 0))
    if (policy.get('protocol_sha256') != sha(root / 'protocol.json') or
        review.get('budget_sha256') != sha(policy_path) or review.get('approved') is not True or
        type(cap) is not int or not 16 * MIB <= cap <= 128 * MIB):
        raise ValueError('observer cap not independently frozen')
    return cap


def _growth_prediction(plan, requests, observer_cap):
    components = plan['growth_calibration']['components_bytes']
    if components['runtime_observer'] < observer_cap or components['finish_reserve'] < FINISH_RESERVE_BYTES:
        raise ValueError('observer or finish component below reserve')
    allocated_components = {'fixed_native', 'qdrant_storage', 'native_capture', 'gateway_logs',
                            'runtime_observer', 'source_ledger'}
    allocated = sum(components[key] for key in allocated_components)
    growth = plan['growth_forecast']
    formula = growth['fixed_bytes'] + requests * growth['per_request_bytes'] + observer_cap
    prediction = max(allocated, formula) + AUDIT_RESERVE_BYTES + components['finish_reserve']
    decoded = max(requests * growth['decoded_per_request_bytes'], components['decoded_audit'])
    return prediction, decoded


def run_window(root, name, arm, concurrency, seconds, stage='screen', round_number=1, seed=2026110101):
    def _run_reserved(signed):
        folder, plan = make_plan(root, signed, name, arm, concurrency, seconds, stage, round_number, seed)
        _path_budget(root, name, plan['collection'])
        prediction, decoded = _growth_prediction(plan, plan['phases'][-1]['count'],
                                                  plan['runtime_sampler_cap_bytes'])
        aggregate = P.storage_inventory(root, 'cell_admission')
        admission_record = dict(projected_batch_with_full_audit_and_finish_bytes=prediction,
                                projected_decoded_audit_bytes=decoded,
                                aggregate_logical_bytes=aggregate['logical_bytes'],
                                aggregate_allocated_bytes=aggregate['allocated_bytes'],
                                early_gate_bytes=768 * MIB, hard_limit_bytes=GIB,
                                resource_model=plan['growth_calibration'],
                                source='per-window closed-loop model; estimate, not a strict upper bound')
        save(folder / 'resource-admission.json', admission_record)
        if (aggregate['logical_bytes'] is None or aggregate['allocated_bytes'] is None or
            max(aggregate['logical_bytes'], aggregate['allocated_bytes']) + prediction >=
            read(root / 'budget-plan.json')['aggregate_early_bytes'] or
            prediction >= 768 * MIB or decoded >= plan['source_limits']['max_artifact_bytes']):
            return _failure_receipt(root, folder, name, arm, concurrency, seconds, stage, round_number,
                                    seed, 'resource_denied_before_activation', admission_record)
        ledger = signed['ledger']
        charged = signed['charged'] + signed['reserved']
        with ledger.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(dict(name=name, arm=arm, stage=stage, round=round_number,
                                         formal_seconds=seconds, setup_reserved_seconds=SETUP_RESERVE_SECONDS,
                                         reserved_seconds=signed['reserved'],
                                         charged_total_seconds=charged,
                                         prior_charged_seconds=PRIOR_CHARGED_SECONDS,
                                         conservative_full_window_charge=True,
                                         unix_ns=time.time_ns()), ensure_ascii=False) + '\n')
        out = folder / 'run'
        out.mkdir()
        save(out / 'frozen-plan.json', plan)
        diag = D.Diagnostic(P, folder, out, dict(plan, group=stage, compact_inventory=True,
                                                 inventory_deltas=True))
        diag.collection = plan['collection']
        stack = ExtremeStack(diag, plan, out)
        pump_done = threading.Event()
        sampler = None
        pump_thread = client = None
        summary = dict(schema='closed_loop_runtime_receipt_v1', phases=[], first_failure=None,
                       started_unix_ns=time.time_ns(), concurrency=concurrency, seconds=seconds,
                       stage=stage, round=round_number)
        old_env = dict(os.environ)

        def pump():
            while not pump_done.is_set():
                try:
                    if stack.native_proxy is not None:
                        stack.poll_native()
                        if stack.native_proxy.failure_event.is_set():
                            diag.fail('native_capture_failure', stack.native_proxy.first_failure)
                            return
                except Exception as exc:
                    diag.fail('native_capture_reader_failed', str(exc))
                    return
                pump_done.wait(.025)

        event(root, 'CELL_ACTIVATED', name=name, arm=arm, concurrency=concurrency,
              seconds=seconds, stage=stage, round=round_number)
        try:
            summary['host_exclusivity_before_services'] = assert_no_unowned_heavy_work(diag)
            stack.prepare()
            save(stack.runtime / D.MARKER, diag.owner)
            if arm == 'O':
                diag.prepare_qdrant_startup()
            os.environ.update(stack.env)
            diag.sample('initial', full=True)
            diag.start_monitor()
            if arm != 'D':
                with (out / 'gateway-config-check.log').open('xb') as logfile:
                    proc = subprocess.Popen([plan['assets']['gateway_binary']['path'], '-config',
                                             str(stack.cfg_paths['business']), '-check-config'],
                                            cwd=out, env=stack.env, stdout=logfile,
                                            stderr=subprocess.STDOUT,
                                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0)
                    diag.register_process('gateway-config-check', proc)
                    try:
                        proc.wait(timeout=5)
                    finally:
                        diag.stop(proc, 'gateway-config-check')
                    if proc.returncode != 0:
                        raise ValueError('frozen business config rejected by original binary')
            pump_thread = threading.Thread(target=pump, name='closed-loop-native-reader')
            pump_thread.start()
            stack.start_dependencies()
            with requests.Session() as session:
                session.trust_env = False
                response = session.get(f"http://127.0.0.1:{plan['ports']['mock']}/admin/status", timeout=5)
                response.raise_for_status()
                status = response.json()
            save(out / 'mock-status-before.json', status)
            expected = dict(rng_seed=seed, tokens_range=[20, 80], base_latency_ms=120, tpot_ms=8,
                            queue_threshold=16, queue_slope_ms=30, max_queue_delay_ms=800,
                            max_inflight=200, tpot_batch_threshold=6, tpot_batch_slope=.08,
                            tpot_max_multiple=4)
            if any(status.get(key) != value for key, value in expected.items()):
                raise ValueError('actual Mock curve differs from frozen')
            if arm == 'O':
                stack.prepare_native_indexes()
                info = stack._request('GET', '/collections/' + plan['collection'], via_capture=True)['result']
                summary['cold_start_proof'] = dict(prior_business_HTTP=0,
                                                   actual_native_points_count=info['points_count'],
                                                   fresh_owned_business_process=True,
                                                   exact_cache_driver=stack.business['cache']['l2']['driver'])
                if info['points_count'] != 0 or stack.business['cache']['l2']['driver'] != 'memory':
                    raise ValueError('actual initial warm-up cache state not empty/local')
            if arm != 'D':
                stack.start_business_gateway()
            sampler = RuntimeSampler(stack, out / 'runtime-observation', enabled=True,
                                     observe_host_processes=True,
                                     max_bytes=plan['runtime_sampler_cap_bytes'])
            sampler.start()
            target = plan['targets'][0]
            for phase in plan['phases']:
                diag.check()
                phase_name = phase['name']
                directory = out / phase_name
                directory.mkdir()
                trace = directory / 'trace.jsonl'
                trace.write_bytes(Path(phase['trace_path']).read_bytes())
                trace_rows = [json.loads(line) for line in trace.read_bytes().splitlines()]
                argv = [plan['assets']['loadgen_binary']['path'], '-url', target, '-model', plan['model'],
                        '-key', API_KEY, '-tenant', 'loadtest', '-system-prompt-repeats', '40',
                        '-trace', str(trace), '-concurrency', str(phase['concurrency']),
                        '-max-tokens', '512', '-stream=true', '-request-timeout', '30s',
                        '-trace-timeout', str(seconds + 120) + 's', '-drain', '30s',
                        '-connection-warm', '0', '-dial-concurrency', str(phase['concurrency']),
                        '-out-dir', str(directory), '-csv', str(directory / 'requests.csv'),
                        '-label', name, '-control-stdin', '-live-jsonl', 'samples.jsonl',
                        '-diagnostic-events', 'diagnostics.jsonl',
                        '-response-evidence', 'responses.jsonl.gz']
                if phase['dispatch'] == 'worker_shards':
                    argv += ['-rps', '0', '-trace-send-for', str(phase['send_window_seconds']) + 's',
                             '-trace-worker-shards']
                else:
                    argv += ['-rps', '0']
                save(directory / 'client-command.json', dict(argv=argv))
                guard = None

                def measure():
                    nonlocal client, guard
                    stack.resource_floor('client_' + phase_name)
                    client = ControlledClient(argv, directory, trace, env=stack.env, drain_seconds=30)
                    diag.register_process('loadgen-' + phase_name, client.proc)
                    guard = FailureAwareGuard(directory / 'responses.jsonl.gz', trace_rows, arm, diag).start()
                    try:
                        result = client.wait(diag.abort, timeout=seconds + 120)
                    finally:
                        pass
                    guarded = guard.finish_accounted(directory / 'requests.csv')
                    row = dict(name=phase_name, client=result, raw_guard=guarded,
                               send_window_seconds=phase['send_window_seconds'])
                    summary['phases'].append(row)
                    if result.get('forced') or not result.get('control_accepted'):
                        raise ValueError('controlled client accounting/lifecycle invalid')
                    if result.get('errors'):
                        raise ValueError('controlled client evidence errors: ' + repr(result['errors']))
                    if phase_name != 'measured' and result.get('outcome') != 'completed':
                        raise ValueError('source/warmup failed; no performance admission')

                diag.action('phase_' + phase_name, phase['estimated_increment_bytes'], measure, full=False)
                if phase_name == 'source' and arm == 'O':
                    summary['native_source_readback'] = stack.verify_source_phase(directory, trace_rows)
            with requests.Session() as session:
                session.trust_env = False
                response = session.get(f"http://127.0.0.1:{plan['ports']['mock']}/admin/status", timeout=5)
                response.raise_for_status()
                save(out / 'mock-status-after.json', response.json())
        except BaseException as exc:
            diag.fail('closed_loop_batch_failed', dict(type=type(exc).__name__, reason=str(exc)))
            summary['error'] = dict(type=type(exc).__name__, reason=str(exc),
                                    traceback=traceback.format_exc())
        finally:
            if client is not None and client.proc.poll() is None:
                diag.abort.request('finalize_pending_client', {})
                client.wait(diag.abort, timeout=35)
            if sampler:
                summary['runtime_sampler'] = sampler.close()
            try:
                summary['stack_close'] = stack.stop()
                if summary['stack_close'].get('cleanup_blocked') or summary['stack_close'].get('errors'):
                    diag.fail('stack_close_not_valid', summary['stack_close'].get('errors'))
            except Exception as exc:
                diag.fail('stack_close_failed', str(exc))
                summary['stack_close_error'] = str(exc)
            pump_done.set()
            if pump_thread:
                pump_thread.join(3)
            if stack.native_proxy is not None:
                try:
                    deadline = time.monotonic() + 5
                    while stack.poll_native():
                        if time.monotonic() > deadline:
                            raise TimeoutError('native final tail exceeded')
                except Exception as exc:
                    diag.fail('native_final_tail_failed', str(exc))
            try:
                diag.assert_cleanup_safe()
                diag.sample('before_source_audit', full=True)
                if (diag.maximum or 0) + AUDIT_RESERVE_BYTES + FINISH_RESERVE_BYTES >= 768 * MIB:
                    raise ValueError('audit and finish reserve exceed early threshold')
                summary['source_audit'] = source_gate(plan, out, summary.get('stack_close', {}))
                if not summary['source_audit']['valid']:
                    diag.fail('source_evidence_invalid', summary['source_audit'])
            except Exception as exc:
                diag.fail('source_or_lifecycle_audit_failed', str(exc))
                summary['source_error'] = str(exc)
            diag.finished.set()
            if diag.monitor:
                diag.monitor.join(10)
            try:
                diag.sample('final', full=True)
            except Exception as exc:
                diag.fail('final_resource_sample_failed', str(exc))
            try:
                check_frozen(root)
                summary['source_hashes_stable'] = True
                summary['asset_hashes_stable'] = all(sha(item['path']) == item['sha256']
                                                     for item in plan['assets'].values())
                if not summary['asset_hashes_stable']:
                    diag.fail('frozen_asset_changed', {})
            except Exception as exc:
                summary['source_hashes_stable'] = False
                diag.fail('frozen_identity_changed', str(exc))
            close = summary.get('stack_close', {})
            summary.update(first_failure=diag.first_failure, ended_unix_ns=time.time_ns(),
                           all_original_instances_exited=close.get('all_original_instances_exited') is True,
                           unforced=not any(row.get('forced') for row in diag.result['processes']),
                           resources_valid=diag.first_failure is None,
                           source_evidence_valid=summary.get('source_audit', {}).get('valid') is True,
                           resources=dict(max_logical_bytes=diag.maximum,
                                          max_allocated_bytes=diag.maximum_allocated),
                           process_exit_evidence=diag.result['processes'])
            save(out / 'runtime-receipt.json', summary)
            save(out / 'diagnostic-result.json', diag.result)
            os.environ.clear()
            os.environ.update(old_env)
        audit_module = os.environ.get('CLOSED_LOOP_AUDIT_MODULE')
        if audit_module:
            spec = importlib.util.spec_from_file_location('closed_loop_audit_candidate', audit_module)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            review = module.audit_batch(out, judge_root=Path(read(root / 'protocol.json')['v9_root']) / 'c')
        else:
            from closed_loop_audit import audit_batch
            review = audit_batch(out, judge_root=Path(read(root / 'protocol.json')['v9_root']) / 'c')
        save(folder / 'independent-review.json', review)
        event(root, 'CELL_CLOSED', name=name, first_failure=diag.first_failure,
              review_path=str(folder / 'independent-review.json'))
        return review

    args = (root, name, arm, concurrency, seconds, stage, round_number, seed)
    _signed_preflight(*args)
    lock_path = root / 'main/controller-dispatch-v1.lock'
    # Stale locks and reservations require explicit review; never auto-clear.
    with lock_path.open('x', encoding='utf-8') as lock:
        lock.write(json.dumps({'name': name, 'pid': os.getpid()}))
    try:
        signed = _signed_preflight(*args)
        reservation = root / 'main' / ('controller-reservation-v1-' + name + '.json')
        save(reservation, {'schema': 'closed_loop_controller_reservation_v1', 'name': name,
                           'created_unix_ns': time.time_ns()})
        return _run_reserved(signed)
    finally:
        lock_path.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True)
    parser.add_argument('--name', required=True)
    parser.add_argument('--arm', choices=('D', 'O'), required=True)
    parser.add_argument('--concurrency', required=True, type=int)
    parser.add_argument('--seconds', required=True, type=int)
    parser.add_argument('--stage', choices=('screen', 'formal'), default='screen')
    parser.add_argument('--round', type=int, default=1)
    parser.add_argument('--seed', type=int, default=2026110101)
    args = parser.parse_args()
    root = Path(args.root).resolve()
    if not root.is_absolute() or not 1 <= args.concurrency <= MAX_CONCURRENCY:
        parser.error('absolute root and 1..200 concurrency required')
    review = run_window(root, args.name, args.arm, args.concurrency, args.seconds,
                        args.stage, args.round, args.seed)
    print(json.dumps({'run_id': review.get('run_id'), 'experiment_valid': review.get('experiment_valid'),
                      'concurrency': review.get('concurrency'), 'arm': review.get('arm')},
                     ensure_ascii=False))
    return 0 if review.get('experiment_valid') else 1


if __name__ == '__main__':
    raise SystemExit(main())
