"""Separately frozen, opt-in extreme-load controller. Ordinary gates stay closed.

All services and load are serial and owned by the invoking root controller.
No historical input, judge, result, production source or cleanup policy changes.
"""
from __future__ import annotations

import argparse
import base64
import copy
import csv
import datetime
from fractions import Fraction
import gzip
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import traceback

import requests

import semantic_perf as P
import storage_diagnostic as D
from client_control import ControlledClient
from extreme_load_stack import (ExtremeStack, RuntimeSampler, configuration_differences,
                                gateway_overrides, inspect_v9, resource_snapshot)
from extreme_load_workload import build_workload
from l3harness import API_KEY
from perf_day_native import RawGuard
from perf_day_sources import audit_face

REPO = Path(__file__).resolve().parents[2]
MIB = 1048576
GIB = 1073741824


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(MIB), b''):
            digest.update(chunk)
    return digest.hexdigest()


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)


def read(path):
    return json.loads(Path(path).read_bytes())


def event(root, event_name, **data):
    row = dict(event=event_name, unix_ns=time.time_ns(), monotonic_ns=time.monotonic_ns(), **data)
    with (root / 'main' / 'execution-ledger.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
    print(json.dumps(row, ensure_ascii=True), flush=True)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=REPO).decode('utf-8', 'replace').strip()


def freeze(root, v9_root):
    if (root/'main/finite-policy.json').exists():
        from finite_campaign import freeze_finite
        return freeze_finite(root, v9_root)
    if not root.is_absolute() or not v9_root.is_absolute():
        raise ValueError('absolute externally supplied roots required')
    plan = read(v9_root / 'main/pdh901-plan.json')
    identity = inspect_v9(v9_root / 'main/pdh901-plan.json')
    if not identity['valid']:
        raise ValueError('v9 identity differs; no business admission')
    sources = read(v9_root / 'c/formal-direct-plans-series-v9/manifest.json')['source_hashes']
    snapshot = []
    for name, expected in sources.items():
        actual = sha(name)
        if actual != expected and Path(name).resolve() != (REPO/'docs/interfaces/tests.md').resolve():
            raise ValueError('v9 frozen source differs: ' + name)
        snapshot.append(dict(path=name, sha256=actual, v9_sha256=expected,
            variance='new M16 contract documentation only' if actual!=expected else None))
    for name in ('extreme_load.py', 'extreme_load_workload.py', 'extreme_load_stack.py', 'extreme_load_audit.py'):
        path = Path(__file__).with_name(name)
        snapshot.append(dict(path=str(path), sha256=sha(path), scope='new_controlled_entry'))
    for name in ('final-candidate-v9.json', 'final-completion-v9.json'):
        path = v9_root / 'main' / name
        snapshot.append(dict(path=str(path), sha256=sha(path), scope='authority'))
    full_range=(root/'main/user-full-range-requirement.txt').exists()
    if full_range:
        for path in (root/'main/user-full-range-requirement.txt',root/'a/full-range-matrix-v2.json',
                     root/'a/full-range-workload-v1.json'):
            snapshot.append(dict(path=str(path),sha256=sha(path),scope='full_range_requirement_and_matrix'))
    save(root / 'source-manifest.json', dict(schema='extreme_source_manifest_v1',
        head=git('rev-parse', 'HEAD'), branch=git('branch', '--show-current'),
        initial_status=git('status', '--porcelain=v1'), staged=git('diff', '--cached', '--name-only'),
        sources=snapshot, identity=identity, git_commit_equals_tested_snapshot=False))
    snap = resource_snapshot(root)
    if snap['resources']['host_available_physical_bytes'] < 7 * GIB+512*MIB or snap['volume_free_bytes'] < 32 * GIB:
        raise ValueError('initial host memory/disk floor not satisfied')
    ports = dict(qdrant_http=48100, qdrant_grpc=48101, embedding=48102,
                 reranker=48103, mock=48104, gateway=48105, native_proxy=48106)
    g = gateway_overrides(plan, 'G', ports, 'extreme_native_512')
    o = gateway_overrides(plan, 'O', ports, 'extreme_native_512')
    protocol = dict(schema='extreme_load_protocol_v1', status='frozen_before_business',
        ordinary_performance_entry_enabled=False, created_unix_ns=time.time_ns(),
        v9_root=str(v9_root), v9_plan_sha256=sha(v9_root / 'main/pdh901-plan.json'),
        source_manifest_sha256=sha(root / 'source-manifest.json'), ports=ports,
        arms=['D', 'G', 'O'], primary_comparison='G/O', secondary_comparison='D/O',
        configuration_differences=configuration_differences(plan['gateway_template']['path'], g, o),
        optimization_pack=['L1/L2/L3 and request coalescing', 'v9 semantic policy',
                           'routing concurrency 32 to 16 and queue enabled'],
        unchanged=['gateway/backend transport and connection reuse', 'error handling',
                   'request deadline30s', 'native transport10s/noRetry', 'Mock curve and20-80units',
                   'GOMAXPROCS4', 'CPU semantic model threads4', 'raw response capture on all arms'],
        qualification=dict(rps=2, seconds=4, arms=['D','G','O'],
            rejection=dict(arm='G', scenario='miss', rps=192, seconds=8),
            stop=dict(arm='G', scenario='miss', rps=192, seconds=8, after_seconds=2)),
        capacity=dict(stable='all planned business complete successful; no failed or undispatched',
            ttft_p99_ms=1500, new_window_p99_ms_per_workunit=35,
            internal_experiment_criteria_not_product_SLA=True,
            arrival_lag_p99_ms=50, arrival_lag_max_ms=250,
            per_second_bucket_pass_fraction=.95, bucket_tolerance='max(2 requests,0.05*RPS)',
            backlog=dict(exclude_first_seconds=10, ols_slope_max='max(0.5,0.02*RPS)',
                         mean_last20_minus_first20_max='max(2,0.1*RPS)'),
            steps=[12,18,24,36,48,72,96,144,192,256], probe_seconds=60,
            extension_once_if_256_stable=[384,512,768,1024], consecutive_failures_to_stop=2,
            refinements_max_per_arm=3, refinement='even midpoint between last stable and first failure; no repeated cell'),
        workload=dict(scenarios=['mixed','miss','hot'], main='mixed', mixed_NEW_fraction=.5,
            data_root=str(v9_root / 'c/formal-data-v2'), generator=str(v9_root / 'c/build_formal_data.py'),
            construction='immutable v9 prefix; only original unused grammar/arithmetic slots when expanded',
            source_requests=4, source_rps=1, warmup_requests=64, warmup_rps=12,
            formal_concurrency_limit=4096, warmup_concurrency_limit=128,
            per_request_equal_output_units_not_guaranteed=True, output_units='Mock work units, not real tokens'),
        common_load=dict(selection='largest tested stable G/O point <=0.9*min(last_stable_G,last_stable_O); if none use minimum common stable',
            qualification_seconds=60, rounds=3, seconds=600,
            order=[['D','G','O'],['O','G','D'],['G','D','O']],
            seeds=[2026110101,2026110102,2026110103],
            targets=dict(ttft_p99_reduction=.5,new_window_p99_reduction=.3),
            fallback='one next lower previously G/O-stable point, fresh all3rounds; retain original failure and unexecuted faces'),
        boundary=dict(arms=['G','O'], rounds=3, seconds=600,
            reuse='only identical scenario/rps/seed/600s/qualification; never count a reused face twice',
            fallback='next lower short-stable point after any unstable confirmation; at most once'),
        supplemental=dict(scenarios=['miss','hot'], seconds=60,
            rps='minimum of confirmed G/O mixed stable capacity', arms=['D','G','O']),
        overload=dict(multipliers=[1.5,2], burst_seconds=30, recovery_seconds=120,
            recovery_rps='half confirmed capacity, rounded down to even minimum2',
            success='120s recovery zero failures, capacity criteria, original service unforced exit, memory recorded',
            arms=['G','O']),
        metrics=dict(ttft='first nonempty body minus original StartedAt; original nanoseconds',
            planned_ttft='dispatch_lag_ns + first_content_elapsed_ns',
            NEW='pre-registered novel only; (last-first)/(actual units-1)', quantiles='nearest-rank using actual registered N',
            effective_throughput='complete success; planned TTFT<=1500ms; NEWwindow<=35 when applicable; within30s deadline',
            failures='all planned retained; reject429/503,504,status0,transport,cancel,incomplete200,undispatched separate',
            actual_concurrency='HTTP start/end event sweep; time-weighted distribution and peak'),
        diagnostics=dict(enabled=True, interval_seconds=1, cap_bytes=16*MIB,
            endpoints=['Mock /metrics','G/O /metrics'],
            queue_evidence='registered Prometheus gauges/counters plus original access-log queue stages; unavailable quantities remain null',
            host_exclusivity='check before activation and every sample; unowned go.exe or *.test.exe stops own dispatch without stopping shared work',
            prior_observer_failure='qa-g1 debug queue404/instances401 retained; no fallback credential guessing or product change',
            formal_cap_policy='before600s freeze observer-budget.json from all short-probe actual byte rates: ceil(max_rate*(seconds+60)*1.5+1MiB), <=128MiB; C approval required; no dropped records',
            extra_O_cost='full native semantic service/capture; CPU/memory/storage retained, no subtraction'),
        stops=['source/correctness invalid', 'source or asset hash drift', 'resource gate',
               'control/lifecycle unconfirmed', 'generator arrival invalid stops that arm capacity search',
               'unexpected observation failure'],
        reference_rule='No old v9/short-screen observations count as new formal rounds')
    if full_range:
        protocol['full_range']=dict(requirement_path=str(root/'main/user-full-range-requirement.txt'),
            matrix_path=str(root/'a/full-range-matrix-v2.json'),
            matrix_sha256=sha(root/'a/full-range-matrix-v2.json'),
            G_reference_first=True,extreme_low='strictly below0.1*confirmed G reference; exact10% is required',
            same_optimization_strategy_all_conditions=True,
            verdict='every required cell and every3formal rounds and every preregistered non-low segment must pass50%TTFT/30%NEW',
            missing_invalid_insufficient_or_NEW_not_applicable_blocks_overall=True,
            worst_values='unrounded minima; global worst unavailable while any required cell unverified',
            O_admission='closed until G reference and its absolute boundary and full matrix are independently frozen',
            reference_window='only per-cell approved G mixed probe/boundary windows; no wholesale old qualification reactivation')
        protocol['common_load']['superseded_by_user_full_range_requirement']=True
        protocol['supplemental']['superseded_by_user_full_range_requirement']=True
    save(root / 'protocol.json', protocol)
    save(root / 'workload-manifest.json', dict(schema='extreme_workload_registry_v1',
        protocol_sha256=sha(root/'protocol.json'), workload=protocol['workload'],
        v9_data_sha256=sha(v9_root/'c/formal-data-v2/manifest.json'),
        seeds=protocol['common_load']['seeds'], per_cell_manifest_required=True))
    save(root / 'budget-plan.json', dict(schema='extreme_budget_plan_v1', initial=snap,
        per_batch_hard_bytes=GIB, per_batch_early_bytes=768*MIB,
        per_batch_audit_reserve_bytes=112*MIB, per_batch_finish_reserve_bytes=64*MIB,
        aggregate_hard_bytes=32*GIB, aggregate_early_bytes=24*GIB,
        min_available_memory_bytes=7*GIB, next_action_memory_reserve_bytes=512*MIB,
        memory_basis=dict(path=str(root/'c/memory-floor-7gib-qualification-review.json'),
                          sha256=sha(root/'c/memory-floor-7gib-qualification-review.json'),
                          scope='new five-cell qualification only; short-probe/formal memory requires actual growth review'),
        min_free_disk_bytes=32*GIB,
        growth_prior='v9 O24x600 observed506596512Allocation; 494640554logical; native prep estimated96MiB plus encoded/raw/metadata',
        projected_fixed_native_bytes=96*MIB, projected_increment_bytes_per_business_request=35000,
        projected_decoded_audit_bytes_per_business_request=50000,
        projection_basis='v9 O1 consumed577191279 decoded/14468; observed whole root506596512Allocation/14468; conservative fixed+per-request forecast, not strict bound',
        calibration='optional main/growth-budget.json requires C approval of its exact SHA and new short-run actual growth; caps and reserves stay fixed',
        new_action='must fit actual headroom + full audit + finish; if not resource_limited, no shorter formal windows',
        larger_new_group='requires measured growth evidence and separately frozen supplement; historical limits never edited',
        retain_all_failures=True, cleanup='none planned; original stack closed-log lossless gzip only',
        distinctions=['compressed on disk','decoded evidence bytes','logical length','AllocationSize','memory']))
    save(root / 'acceptance-matrix.json', dict(schema='extreme_acceptance_matrix_v1',
        protocol_sha256=sha(root/'protocol.json'), qualification='required before B',
        B='finite D/G/O steps plus bounded refinement', C='3 fresh 600s D/G/O rounds at algorithmic common rate',
        D='G/O3x600 at own last stable; identical C cells reuse once', E='1.5x/2x30s thenhalf120s',
        supplemental='miss/hot representative60s D/G/O',
        initial_status='all_not_executed', denominators='each cell plan persists before activation; all missing phases retained'))
    save(root/'frozen-input-bindings.json',dict(files={name:sha(root/name) for name in
        ('protocol.json','source-manifest.json','budget-plan.json','workload-manifest.json','acceptance-matrix.json')}))
    event(root, 'FREEZE_COMPLETE', protocol_sha256=sha(root/'protocol.json'))


class FailureAwareGuard(RawGuard):
    """Keep success correctness guard; recorded HTTP errors remain failed outcomes."""
    def _record(self, raw):
        row = json.loads(raw)
        if row.get('response_status') == 200:
            return super()._record(raw)
        from perf_day_sources import parse_loadgen_record
        index = row.get('trace_index')
        if index not in self.rows or index in self.seen:
            raise ValueError('failed-response unknown/duplicate identity')
        value = parse_loadgen_record(row, max_output_units=512)
        expected = self.rows[index]
        request = value['request_body']
        if request.get('messages') != [{'role':'user','content':expected['prompt']}] or request.get('temperature') != 0 or request.get('stream') is not True:
            raise ValueError('failed-response frozen request mismatch')
        self.seen.add(index)
        self.count += 1

    def finish_accounted(self, csv_path):
        rows = list(csv.DictReader(Path(csv_path).open(encoding='utf-8-sig', newline='')))
        # Original finish expects every plan to have raw. For stop-before-HTTP,
        # retain the full plan, then require raw only for actual HTTP attempts.
        expected = {int(row['trace_index']) for row in rows if int(row['client_attempts'] or 0) > 0}
        original = self.rows
        self.rows = {key:value for key,value in original.items() if key in expected}
        try:
            result = self.finish()
            if self.seen != expected:
                raise ValueError('all actual HTTP raw identities not closed')
            result.update(all_planned=len(original), actual_http=len(expected),
                          undispatched_or_no_http=len(original)-len(expected))
            return result
        finally:
            self.rows = original


# Populated only after an independently trusted C public-key handoff.
# Empty key is deliberately closed, including all legacy CLI entry points.
C_ED25519_PUBLIC_KEY_HEX = 'e6b8da23d3e719e5f06f2e6c7a00d71f427e6782dd9f2d52312573ccdeb07770'
C_KEY_ID = 'finite-controller-c-ed25519-v1'
CONTROLLER_IDENTITY = 'main/controller-identity-v1.json'
CONTROLLER_APPROVAL_PREFIX = 'c/controller-approval-v1-'
CONTROLLER_CHANGED = ('tests/l3-acceptance/extreme_load.py', 'docs/interfaces/tests.md')
CONTROLLER_ADDED = ('tests/l3-acceptance/test_extreme_load_admission.py',)


def _controller_identity(root):
    path = root/CONTROLLER_IDENTITY
    identity = read(path)
    manifest_path = root/'source-manifest.json'
    if identity.get('schema') != 'finite_controller_identity_v1' or identity.get('historical_manifest_sha256') != sha(manifest_path):
        raise ValueError('controller identity is not bound to historical source manifest')
    manifest = read(manifest_path)
    originals = {str(Path(row['path']).resolve()): row['sha256'] for row in manifest['sources']}
    changes = identity.get('changes')
    added = identity.get('added')
    if not isinstance(changes, dict) or set(changes) != set(CONTROLLER_CHANGED) or not isinstance(added, dict) or set(added) != set(CONTROLLER_ADDED):
        raise ValueError('controller supplement file set differs')
    overrides = {}
    for name, record in changes.items():
        path = (REPO/name).resolve()
        if (not isinstance(record, dict) or set(record) != {'old_sha256', 'new_sha256'} or
            originals.get(str(path)) != record['old_sha256'] or sha(path) != record['new_sha256']):
            raise ValueError('controller supplemental source identity differs')
        overrides[str(path)] = record['new_sha256']
    for name, digest in added.items():
        if str((REPO/name).resolve()) in originals or sha(REPO/name) != digest:
            raise ValueError('controller supplemental test identity differs')
    return identity, overrides


def check_frozen(root):
    manifest = read(root/'source-manifest.json')
    _, overrides = _controller_identity(root)
    changed = [row['path'] for row in manifest['sources']
               if sha(row['path']) != overrides.get(str(Path(row['path']).resolve()), row['sha256'])]
    if changed:
        raise ValueError('frozen source drift: '+repr(changed[:5]))
    bindings=read(root/'frozen-input-bindings.json')
    if any(sha(root/name)!=digest for name,digest in bindings['files'].items()):
        raise ValueError('frozen protocol/workload/resource/acceptance input drift')
    return manifest


GROWTH_COMPONENTS = frozenset(('fixed_native', 'qdrant_storage', 'native_capture',
    'gateway_logs', 'runtime_observer', 'source_ledger', 'decoded_audit', 'finish_reserve'))



ALLOCATED_COMPONENTS = GROWTH_COMPONENTS - {'decoded_audit', 'finish_reserve'}
AUDIT_RESERVE_BYTES = 112*MIB
FINISH_RESERVE_BYTES = 64*MIB


def _observer_cap(root, seconds):
    policy_path = root/'main/observer-budget.json'
    policy = read(policy_path)
    review = read(root/'c/observer-budget-review.json')
    finite = read(root/'protocol.json').get('finite') or {}
    cap = policy.get('caps_by_seconds', {}).get(str(seconds), policy.get('cap_bytes', 0))
    if (policy.get('protocol_id') != finite.get('protocol_id') or
        sha(policy_path) != finite.get('observer_budget_sha256') or
        review.get('budget_sha256') != sha(policy_path) or review.get('approved') is not True or
        type(cap) is not int or not 16*MIB <= cap <= 128*MIB):
        raise ValueError('observer cap not independently frozen')
    return cap


def _growth_prediction(growth, components, requests, observer_cap):
    if (components['runtime_observer'] < observer_cap or
        components['finish_reserve'] < FINISH_RESERVE_BYTES):
        raise ValueError('observer or finish component below frozen reserve')
    # Decoded audit is a separate source-consumption measure, not allocated disk.
    allocated = sum(components[k] for k in ALLOCATED_COMPONENTS)
    formula = growth['fixed_bytes'] + requests*growth['per_request_bytes'] + observer_cap
    prediction = max(allocated, formula) + AUDIT_RESERVE_BYTES + components['finish_reserve']
    decoded = max(requests*growth['decoded_per_request_bytes'], components['decoded_audit'])
    return prediction, decoded

def _window_growth(root, name, window, workload):
    model_path = root/'main'/('growth-budget-v2-'+name+'.json')
    review_path = root/'c'/('growth-budget-review-v2-'+name+'.json')
    model, review = read(model_path), read(review_path)
    window_sha = sha(root/'main/finite-windows'/(name+'.json'))
    scope = {'window_name': name, 'window_sha256': window_sha, 'arm': window['arm'],
             'seconds': window['seconds'], 'profile': workload['profile'],
             'cache_state': workload['cache_state'], 'input_length': workload['real_input_length'],
             'hit_condition': workload['hit_condition']}
    components = model.get('components_bytes')
    if (model.get('schema') != 'finite_window_growth_v2' or model.get('model_kind') != 'observed_growth_v2' or
        model.get('protocol_sha256') != sha(root/'protocol.json') or model.get('scope') != scope or
        not isinstance(components, dict) or set(components) != GROWTH_COMPONENTS or
        any(type(v) is not int or v < 0 for v in components.values()) or
        any(type(model.get(k)) is not int or model[k] <= 0 for k in ('fixed_bytes','per_request_bytes','decoded_per_request_bytes')) or
        not isinstance(model.get('basis'), str) or not model['basis'].strip()):
        raise ValueError('new complete per-window growth model required')
    observer_cap = _observer_cap(root, window['seconds'])
    _growth_prediction(model, components, 0, observer_cap)
    if (review.get('schema') != 'finite_window_growth_review_v2' or review.get('approved') is not True or
        review.get('model_sha256') != sha(model_path) or review.get('scope') != scope or
        review.get('protocol_sha256') != sha(root/'protocol.json')):
        raise ValueError('independent exact-window growth review required')
    return model, model_path, review_path


def _signed_window_preflight(root, name, arm, rps, seconds, scenario, seed, stage, stop_after):
    # All reads and signature checks precede the lock, reservation and ledger.
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name):
        raise ValueError('invalid execution name')
    check_frozen(root)
    if not re.fullmatch(r'[0-9a-f]{64}', C_ED25519_PUBLIC_KEY_HEX):
        raise ValueError('independent C public key not configured')
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError as exc:
        raise ValueError('Ed25519 verifier unavailable') from exc
    approval = read(root/(CONTROLLER_APPROVAL_PREFIX+name+'.json'))
    payload = approval.get('payload')
    required = {'schema','key_id','controller_identity_sha256','historical_manifest_sha256',
                'finite_admission_sha256','window_name','window_sha256','growth_model_sha256','growth_review_sha256','not_before_unix','expires_unix'}
    if not isinstance(payload, dict) or set(payload) != required:
        raise ValueError('invalid C approval payload')
    if any(isinstance(v, float) for v in payload.values()):
        raise ValueError('floating approval values forbidden')
    message = b'routecache-finite-controller-approval-v1\x00' + json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')
    try:
        signature = base64.b64decode(approval['signature_base64'], validate=True)
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(C_ED25519_PUBLIC_KEY_HEX)).verify(signature, message)
    except Exception as exc:
        raise ValueError('C signature invalid') from exc
    window_path = root/'main/finite-windows'/(name+'.json')
    window = read(window_path)
    now = time.time()
    if (payload['schema'] != 'finite_controller_approval_v1' or payload['key_id'] != C_KEY_ID or
        payload['controller_identity_sha256'] != sha(root/CONTROLLER_IDENTITY) or
        payload['historical_manifest_sha256'] != sha(root/'source-manifest.json') or
        payload['finite_admission_sha256'] != sha(root/'c/finite-admission.json') or
        payload['window_name'] != name or payload['window_sha256'] != sha(window_path) or
        type(payload['not_before_unix']) is not int or type(payload['expires_unix']) is not int or
        not payload['not_before_unix'] <= now < payload['expires_unix']):
        raise ValueError('C approval binding or validity differs')
    finite = read(root/'c/finite-admission.json')
    if finite.get('approved') is not True or finite.get('allowed_windows', {}).get(name) != payload['window_sha256']:
        raise ValueError('original exact window approval missing')
    if (window.get('name') != name or window.get('arm') != arm or
        Fraction(str(window.get('peak_rps', 0))) != Fraction(str(rps)) or
        window.get('seconds') != seconds or window.get('scenario') != scenario or
        window.get('seed') != seed or window.get('stage') != stage or stop_after is not None):
        raise ValueError('approved window invocation differs')
    protocol = read(root/'protocol.json')
    finite_policy = protocol.get('finite')
    if not finite_policy:
        raise ValueError('legacy non-finite entry is closed')
    policy_path = root/'main/finite-policy.json'
    policy = read(policy_path)
    protocol_review = read(root/'c/protocol-review.json')
    manifest_path = Path(policy['execution_manifest_path'])
    if (protocol_review.get('protocol_sha256') != sha(root/'protocol.json') or
        protocol_review.get('qualification_admitted') is not True or
        protocol_review.get('frozen_bindings_sha256') != sha(root/'frozen-input-bindings.json') or
        finite.get('finite_policy_sha256') != sha(policy_path) or
        sha(policy_path) != finite_policy['policy_sha256'] or
        finite.get('protocol_sha256') != sha(root/'protocol.json') or
        sha(manifest_path) != policy['execution_manifest_sha256'] or
        finite.get('execution_manifest_sha256') != sha(manifest_path) or
        window.get('execution_manifest_sha256') != sha(manifest_path) or
        window.get('protocol_sha256') != sha(root/'protocol.json') or
        window.get('finite_policy_sha256') != sha(policy_path) or
        policy.get('protocol_id') != finite_policy['protocol_id'] or
        window.get('candidate_id') != policy['candidate_id']):
        raise ValueError('protocol, policy or execution binding differs')
    entry = next((x for x in read(manifest_path)['runs'] if x['execution_id'] == window.get('execution_id')), None)
    if entry is None or entry.get('status') != 'planned_pending_individual_admission':
        raise ValueError('unknown execution slot')
    for key in ('case_id', 'stage', 'arm', 'round', 'seed', 'seconds', 'order'):
        if entry[key] != (window.get('cell_id') if key == 'case_id' else window.get(key)):
            raise ValueError('execution slot differs')
    tier = window.get('tier')
    if (arm not in ('D', 'O') or stage != {1:'screen', 2:'retest', 3:'formal'}.get(tier) or
        seconds != {1:60, 2:180, 3:600}.get(tier) or tier not in finite.get('allowed_tiers', [1]) or
        window.get('input_admission', 'warm-short-steady') not in finite.get('allowed_input_admissions', ['warm-short-steady'])):
        raise ValueError('window scope not admitted')
    clock = read(root/'main/ten-day-timebox-v1.json')
    cutoff = datetime.datetime.fromisoformat(clock['last_new_load_at_asia_shanghai']).timestamp()
    deadline = datetime.datetime.fromisoformat(clock['deadline_asia_shanghai']).timestamp()
    if now >= cutoff or now + seconds + 600 >= deadline:
        raise ValueError('absolute load deadline reached')
    if (root/'batches'/name).exists() or (root/'main'/('controller-reservation-v1-'+name+'.json')).exists():
        raise ValueError('execution identity consumed')
    ledger_path = root/'main/execution-ledger.jsonl'
    if ledger_path.exists() and any(json.loads(line).get('name') == name for line in ledger_path.read_bytes().splitlines()):
        raise ValueError('execution identity already activated')
    workload_path = Path(window['workload_manifest'])
    if sha(workload_path) != window['workload_manifest_sha256']:
        raise ValueError('approved workload manifest drift')
    workload = read(workload_path)
    if (workload.get('input_materialized') is not True or workload.get('formal_seconds') != seconds or
        (window.get('input_admission', 'warm-short-steady') == 'warm-short-steady' and any(workload.get(k) != v for k, v in (('profile','steady'), ('cache_state','warm'), ('real_input_length','short')))) or
        (workload.get('hit_condition') == 'all-hit' and not finite.get('exact_source_admitted', False))):
        raise ValueError('workload scope not admitted')
    for item in workload['files'].values():
        if sha(item['path']) != item['sha256']:
            raise ValueError('approved workload input drift')
    _, growth_model_path, growth_review_path = _window_growth(root, name, window, workload)
    if (payload['growth_model_sha256'] != sha(growth_model_path) or
        payload['growth_review_sha256'] != sha(growth_review_path)):
        raise ValueError('C signature does not bind exact-window growth model and review')
    return payload



def _verify_bound_inputs(root, name, payload):
    if (sha(root/CONTROLLER_IDENTITY) != payload['controller_identity_sha256'] or
        sha(root/'source-manifest.json') != payload['historical_manifest_sha256'] or
        sha(root/'c/finite-admission.json') != payload['finite_admission_sha256'] or
        sha(root/'main/finite-windows'/(name+'.json')) != payload['window_sha256'] or
        sha(root/'main'/('growth-budget-v2-'+name+'.json')) != payload['growth_model_sha256'] or
        sha(root/'c'/('growth-budget-review-v2-'+name+'.json')) != payload['growth_review_sha256']):
        raise ValueError('signed input changed before consumption')
    window = read(root/'main/finite-windows'/(name+'.json'))
    if sha(window['workload_manifest']) != window['workload_manifest_sha256']:
        raise ValueError('workload manifest changed before consumption')
    for item in read(window['workload_manifest'])['files'].values():
        if sha(item['path']) != item['sha256']:
            raise ValueError('workload data changed before consumption')

def source_gate(plan, out, receipt):
    if plan['arm'] != 'O':
        return dict(valid=True, scope='cache disabled/direct; independent raw and Mock count checks still required')
    original = audit_face(plan, out, stack_receipt=receipt)
    ledger = json.loads(gzip.open(out/'source-ledger.json.gz', 'rb').read())
    states = {row['state'] for row in ledger['decisions']}
    failures_valid = True
    actual_success = set()
    by_key = {}
    for phase in plan['phases']:
        path = out/phase['name']/'requests.csv'
        if path.exists():
            for row in csv.DictReader(path.open(encoding='utf-8-sig', newline='')):
                key = (phase['name'], int(row['trace_index']))
                by_key[key] = row
                if row['terminal_class'] == 'success':
                    actual_success.add(key)
    actual_decisions = {(row['identity']['stage'], row['identity']['trace_index']) for row in ledger['decisions']}
    for failure in ledger['failures']:
        ident = failure.get('identity') or {}
        key = (ident.get('stage', failure.get('phase')), ident.get('trace_index',failure.get('trace_index')))
        row = by_key.get(key)
        allowed = (row is not None and row['terminal_class'] != 'success' and
                   (failure.get('reason') == 'actual request not complete HTTP200' or
                    failure.get('state') == 'raw_response_unobserved' and int(row['client_attempts'] or 0) == 0))
        failures_valid = failures_valid and allowed
    valid = (states <= {'valid_generation','valid_native_source'} and actual_decisions == actual_success and failures_valid)
    return dict(valid=valid, original_audit=original, states=sorted(states),
        expected_non_success_exceptions_only=failures_valid, successful_decisions=len(actual_decisions),
        rule='new preregistered failure-aware gate; original audit false stays false; C independent native recomputation required')


def make_plan(root, name, arm, rps, seconds, scenario, seed, stage, stop_after=None, signed_payload=None):
    if not signed_payload:
        raise ValueError('signed controller approval required for plan')
    _verify_bound_inputs(root, name, signed_payload)
    protocol = read(root/'protocol.json')
    v9 = Path(protocol['v9_root'])
    plan = read(v9/'main/pdh901-plan.json')
    folder = root/'batches'/name
    folder.mkdir(exist_ok=False)
    finite=protocol.get('finite')
    raw_workload=None
    if finite:
        window=read(root/'main/finite-windows'/(name+'.json'))
        workload_path=Path(window['workload_manifest'])
        raw_workload=read(workload_path)
        pending_pilot=(window.get('input_admission') in ('cold-allmiss-pilot','length-allmiss-pilot')
            and window['tier']==1 and raw_workload.get('hit_condition')=='all-miss')
        if (sha(workload_path)!=window['workload_manifest_sha256'] or
            raw_workload.get('input_materialized') is not True or
            raw_workload.get('cell_input_status')!='supported_pending_runtime_qualification' and not pending_pilot or
            raw_workload['formal_seconds']!=seconds):
            raise ValueError('finite input identity or construction qualification missing')
        for record in raw_workload['files'].values():
            if sha(record['path'])!=record['sha256']:
                raise ValueError('finite frozen input file changed')
        counts=raw_workload['planned_denominators']
        workload=dict(formal=counts['formal'],source=counts['source'],warmup=counts['warmup'],
            files=raw_workload['files'])
        workload_manifest=workload_path
    else:
        workload = build_workload(v9/'c/formal-data-v2', folder/'input', rps, seconds,
                                  scenario, v9/'c/build_formal_data.py', warmup_rps=12)
        workload_manifest=folder/'input/manifest.json'
    rate=Fraction(str(rps))
    plan.update(schema='extreme_load_batch_v1', run_id=name, arm=arm, scenario=scenario,
        rps=float(rate),rps_rational=str(rate), formal_seconds=seconds, stage=stage, rng_seed=seed,
        protocol_sha256=sha(root/'protocol.json'), budget_root=str(folder), out=str(folder/'run'),
        master_root=str(root), ports=protocol['ports'], collection='extreme_'+name.replace('-','_'),
        wall_limit_seconds=seconds+1200, concurrency=4096,
        min_available_memory_bytes=7*GIB, next_action_memory_reserve_bytes=512*MIB,
        min_free_disk_bytes=32*GIB,
        stop_after_seconds=stop_after, gzip_closed_gateway_logs=arm!='D',
        business_chat_cap=workload['formal']+workload['source']+workload['warmup'], formal_performance_admission=False,
        workload_manifest=str(workload_manifest), workload_manifest_sha256=sha(workload_manifest),
        mock_port=protocol['ports']['mock'], targets=[f"http://127.0.0.1:{protocol['ports']['mock' if arm=='D' else 'gateway']}"],
        phases=[dict(name=phase, count=workload['files'][phase+'-trace.jsonl']['rows'],
            trace_path=workload['files'][phase+'-trace.jsonl']['path'],
            trace_sha256=workload['files'][phase+'-trace.jsonl']['sha256'],
            concurrency=1 if phase=='source' else 128 if phase=='warmup' else 4096,
            estimated_increment_bytes=(32*MIB if phase=='source' else 64*MIB if phase=='warmup'
                                      else max(32*MIB,workload['formal']*35000)),
            settle_after_seconds=0) for phase in ('source','warmup','formal')
            if workload['files'][phase+'-trace.jsonl']['rows']>0])
    if finite:
        plan.update(finite_cell_id=window['cell_id'],evidence_tier=window['tier'],
            candidate_id=window['candidate_id'],profile=raw_workload['profile'],
            cache_state=raw_workload['cache_state'],input_length=raw_workload['real_input_length'],
            hit_condition=raw_workload['hit_condition'],segments=raw_workload['segments'],
            exact_arrivals=raw_workload['files'].get('planned-arrivals.jsonl'),
            finite_policy_sha256=sha(root/'main/finite-policy.json'),
            execution_id=window['execution_id'],round=window['round'],order=window['order'],
            finite_window= dict(path=str(root/'main/finite-windows'/(name+'.json')),
                                sha256=sha(root/'main/finite-windows'/(name+'.json'))),
            execution_manifest_sha256=window['execution_manifest_sha256'])
    plan['gateway_overrides'] = gateway_overrides(plan, arm, plan['ports'], plan['collection'])
    argv = plan['mock_argv']
    argv[argv.index('-addr')+1] = f"127.0.0.1:{plan['ports']['mock']}"
    argv[argv.index('-rng-seed')+1] = str(seed)
    n = plan['business_chat_cap']
    budget=read(root/'budget-plan.json')
    if not finite:
        raise ValueError('legacy growth forecast is not admitted')
    model, calibration_path, growth_review_path = _window_growth(root, name, window, raw_workload)
    if (sha(calibration_path) != signed_payload['growth_model_sha256'] or
        sha(growth_review_path) != signed_payload['growth_review_sha256']):
        raise ValueError('signed growth inputs changed before plan consumption')
    growth = {key: model[key] for key in ('fixed_bytes','per_request_bytes','decoded_per_request_bytes')}
    plan['growth_calibration'] = dict(path=str(calibration_path), sha256=sha(calibration_path),
        review_path=str(growth_review_path), review_sha256=sha(growth_review_path),
        components_bytes=model['components_bytes'], scope=model['scope'])
    plan['growth_forecast']=growth
    plan['phases'][-1]['estimated_increment_bytes']=max(32*MIB,workload['formal']*growth['per_request_bytes'])
    plan['runtime_sampler_cap_bytes']=16*MIB
    if finite or seconds==600:
        policy_path=root/'main/observer-budget.json'
        policy=read(policy_path)
        review=read(root/'c/observer-budget-review.json')
        cap=policy.get('caps_by_seconds',{}).get(str(seconds),policy.get('cap_bytes',0))
        protocol_matches=(policy.get('protocol_id')==finite['protocol_id'] and
            sha(policy_path)==finite['observer_budget_sha256']) if finite else policy.get('protocol_sha256')==sha(root/'protocol.json')
        if (not protocol_matches or
            review.get('budget_sha256')!=sha(policy_path) or review.get('approved') is not True or
            not 16*MIB<=cap<=128*MIB):
            raise ValueError('formal actual-growth observer budget not independently frozen')
        plan['runtime_sampler_cap_bytes']=cap
        plan['observer_budget']=dict(path=str(policy_path),sha256=sha(policy_path))
    plan['source_limits'].update(max_requests=n,max_origins=n,max_pending=n,max_sources=n*4,max_versions=n*8,max_events=n*96+256)
    plan['capture_limits']['max_events'] = n*96+256
    for key in ('calendar_continuation_authorization','capacity_evidence','formal_protocol_path','formal_protocol_sha256',
                'series_supplement','routing_candidate_supplement','correctness_supplement','lifecycle_supplement',
                'resource_supplement','data_manifest_path','data_manifest_sha256',
                'prefix_manifest_path','prefix_manifest_sha256'):
        plan.pop(key,None)
    save(folder/'plan.json', plan)
    event(root,'CELL_PLANNED',name=name,arm=arm,scenario=scenario,rps=rps,seconds=seconds,
          business_planned=n,formal_planned=workload['formal'],plan_sha256=sha(folder/'plan.json'))
    return folder, plan


def run_cell(root, name, arm, rps, seconds, scenario='mixed', seed=2026110101, stage='probe', stop_after=None):
    def _run_cell_reserved():
        check_frozen(root)
        admission=read(root/'c/protocol-review.json')
        if admission.get('protocol_sha256')!=sha(root/'protocol.json') or admission.get('qualification_admitted') is not True:
            raise ValueError('independent frozen-protocol admission missing')
        if admission.get('frozen_bindings_sha256')!=sha(root/'frozen-input-bindings.json'):
            raise ValueError('independent resource/workload binding missing')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',name):
            raise ValueError('plain unique ASCII cell name required')
        current_protocol=read(root/'protocol.json')
        full_range=current_protocol.get('full_range')
        finite=current_protocol.get('finite')
        if finite:
            policy_path=root/'main/finite-policy.json'
            policy=read(policy_path)
            approval=read(root/'c/finite-admission.json')
            window=read(root/'main/finite-windows'/(name+'.json'))
            if approval.get('allowed_windows',{}).get(name)!=sha(root/'main/finite-windows'/(name+'.json')):
                raise ValueError('this exact single-arm window lacks C identity approval')
            manifest_path=Path(policy['execution_manifest_path'])
            if sha(manifest_path)!=policy['execution_manifest_sha256'] or window.get('execution_manifest_sha256')!=sha(manifest_path):
                raise ValueError('finite flattened execution manifest changed')
            entries=read(manifest_path)['runs']
            entry=next((row for row in entries if row['execution_id']==window.get('execution_id')),None)
            if entry is None or entry.get('status') != 'planned_pending_individual_admission':
                raise ValueError('unknown or superseded flattened execution slot')
            for key in ('case_id','stage','arm','round','seed','seconds','order'):
                actual=window.get('cell_id') if key=='case_id' else window.get(key)
                if entry[key]!=actual:
                    raise ValueError('finite execution slot differs: '+key)
            clock=read(root/'main/ten-day-timebox-v1.json')
            cutoff=datetime.datetime.fromisoformat(clock['last_new_load_at_asia_shanghai']).timestamp()
            deadline=datetime.datetime.fromisoformat(clock['deadline_asia_shanghai']).timestamp()
            if time.time()>=cutoff or time.time()+seconds+600>=deadline:
                raise ValueError('absolute ten-day load cutoff/deadline reached')
            expected_stage={1:'screen',2:'retest',3:'formal'}.get(window.get('tier'))
            expected_seconds={1:60,2:180,3:600}.get(window.get('tier'))
            if (approval.get('approved') is not True or approval.get('finite_policy_sha256')!=sha(policy_path) or
                sha(policy_path)!=finite['policy_sha256'] or policy.get('protocol_id')!=finite['protocol_id'] or
                approval.get('protocol_sha256')!=sha(root/'protocol.json') or
                approval.get('execution_manifest_sha256')!=sha(manifest_path) or
                window.get('protocol_sha256')!=sha(root/'protocol.json') or
                window.get('finite_policy_sha256')!=sha(policy_path) or
                arm not in ('D','O') or window.get('arm')!=arm or window.get('name')!=name or
                Fraction(str(window.get('peak_rps',0)))!=Fraction(str(rps)) or
                window.get('seconds')!=seconds or seconds!=expected_seconds or
                window.get('seed')!=seed or window.get('stage')!=stage or stage!=expected_stage or
                window.get('candidate_id')!=policy['candidate_id'] or
                window.get('scenario')!=scenario or stop_after is not None):
                raise ValueError('finite D/O window/policy/tier identity not admitted')
            input_scope=window.get('input_admission','warm-short-steady')
            if input_scope not in approval.get('allowed_input_admissions',['warm-short-steady']):
                raise ValueError('input/source/segment qualification pending')
            input_definition=read(window['workload_manifest'])
            if input_scope=='warm-short-steady' and any(input_definition[key]!=value for key,value in
                (('profile','steady'),('cache_state','warm'),('real_input_length','short'))):
                raise ValueError('input metadata cannot bypass actual state/length/profile admission')
            if input_definition['hit_condition']=='all-hit' and not approval.get('exact_source_admitted',False):
                raise ValueError('exact-hit provenance qualification pending')
            if (root/'batches'/name).exists():
                raise ValueError('immutable execution name already consumed')
            if window['tier'] not in approval.get('allowed_tiers',[1]):
                raise ValueError('this evidence tier lacks independent admission')
            ledger_events=(json.loads(line) for line in (root/'main/execution-ledger.jsonl').read_bytes().splitlines())
            if any(row.get('event')=='CELL_ACTIVATED' and row.get('name')==name for row in ledger_events):
                raise ValueError('single-arm execution identity was already activated')
            input_counts=input_definition['planned_denominators']
            setup_charge=10 if input_counts['source']+input_counts['warmup'] else 0
            reserved_seconds=seconds+setup_charge
            ledger_path=root/'main/load-time-ledger.jsonl'
            charged=policy['prior_reserved_load_seconds']
            if ledger_path.exists():
                charged+=sum(json.loads(line)['reserved_seconds'] for line in ledger_path.read_bytes().splitlines())
            if charged+reserved_seconds>24*3600:
                raise ValueError('24h total reserved pure-load budget exhausted')
            with ledger_path.open('a',encoding='utf-8') as ledger:
                ledger.write(json.dumps(dict(name=name,tier=window['tier'],arm=arm,
                    formal_seconds=seconds,setup_offered_seconds_reserved=setup_charge,
                    reserved_seconds=reserved_seconds,charged_total_seconds=charged+reserved_seconds,
                    conservative_full_window_charge=True,unix_ns=time.time_ns()))+'\n')
        elif full_range:
            window_path=root/'main/reference-windows'/(name+'.json')
            reference=read(root/'main/reference-protocol.json')
            approval=read(root/'c/reference-protocol-review.json')
            window=read(window_path)
            if (approval.get('approved') is not True or approval.get('reference_protocol_sha256')!=sha(root/'main/reference-protocol.json') or
                reference.get('protocol_sha256')!=sha(root/'protocol.json') or
                window.get('reference_protocol_sha256')!=sha(root/'main/reference-protocol.json') or
                arm!='G' or scenario!='mixed' or stage not in ('probe','boundary') or
                window.get('name')!=name or window.get('scenario')!=scenario or
                window.get('arm')!=arm or window.get('rps')!=rps or window.get('seconds')!=seconds or
                window.get('seed')!=seed or window.get('stage')!=stage or stop_after is not None):
                raise ValueError('full-range hold: only frozen G-reference windows are currently admitted')
            if stage=='probe' and seconds!=60 or stage=='boundary' and seconds!=600:
                raise ValueError('G-reference frozen duration differs')
        elif stage=='qualification':
            low=(arm in ('D','G','O') and rps==2 and seconds==4 and scenario=='mixed' and stop_after is None)
            rejection=(arm=='G' and rps==192 and seconds==8 and scenario=='miss' and stop_after in (None,2))
            if not (low or rejection):
                raise ValueError('request is outside frozen low-load/rejection/stop qualification whitelist')
        else:
            if read(root/'main/qualification-result.json').get('passed') is not True:
                raise ValueError('low-load, rejection and stop qualifications not closed')
            if stage not in ('probe','formal','boundary','supplemental','overload') or stop_after is not None:
                raise ValueError('unregistered execution stage or stop action')
            if stage in ('probe','supplemental') and seconds!=60 or stage in ('formal','boundary') and seconds!=600:
                raise ValueError('frozen observation duration differs')
        _verify_bound_inputs(root, name, signed_payload)
        folder, plan = make_plan(root,name,arm,rps,seconds,scenario,seed,stage,stop_after, signed_payload)
        budget=read(root/'budget-plan.json')
        growth=plan['growth_forecast']
        prediction, decoded_prediction = _growth_prediction(growth, plan['growth_calibration']['components_bytes'],
            plan['business_chat_cap'], plan['runtime_sampler_cap_bytes'])
        aggregate=P.storage_inventory(root,'cell_admission')
        admission_record=dict(projected_batch_with_full_audit_and_finish_bytes=prediction,
            projected_decoded_audit_bytes=decoded_prediction,
            aggregate_logical_bytes=aggregate['logical_bytes'],aggregate_allocated_bytes=aggregate['allocated_bytes'],
            next_cell_early_bytes=768*MIB,source_decoded_cap_bytes=plan['source_limits']['max_artifact_bytes'],
            source='independently reviewed per-window growth model; estimate, not strict upper bound',
            growth_model=plan['growth_calibration'])
        save(folder/'resource-admission.json',admission_record)
        if (aggregate['logical_bytes'] is None or aggregate['allocated_bytes'] is None or
            max(aggregate['logical_bytes'],aggregate['allocated_bytes'])+prediction>=budget['aggregate_early_bytes'] or
            prediction>=768*MIB or decoded_prediction>=plan['source_limits']['max_artifact_bytes']):
            review=dict(schema='extreme_load_independent_audit_v1',run_id=name,arm=arm,rps=rps,
                formal_seconds=seconds,scenario=scenario,experiment_valid=False,capacity_pass=False,
                resource_limited=True,planned=plan['business_chat_cap'],actual_HTTP_started=0,
                complete_success=0,all_planned_failure_or_undispatched=plan['business_chat_cap'],
                reason='next full action plus audit/finish not admitted by frozen evidence budget',admission=admission_record)
            save(folder/'not-activated-resource-receipt.json',review)
            if finite:
                with (root/'main/load-time-ledger.jsonl').open('a',encoding='utf-8') as ledger:
                    ledger.write(json.dumps(dict(name=name,reserved_seconds=-reserved_seconds,
                        reason='resource denied before activation; zero services and zero HTTP',unix_ns=time.time_ns()))+'\n')
            event(root,'CELL_NOT_ACTIVATED_RESOURCE_LIMIT',**review)
            return review
        out = folder/'run'
        out.mkdir()
        save(out/'frozen-plan.json',plan)
        diag = D.Diagnostic(P,folder,out,dict(plan,group=stage,compact_inventory=True,inventory_deltas=True))
        diag.collection = plan['collection']
        stack = ExtremeStack(diag,plan,out)
        pump_done = threading.Event()
        sampler = None
        pump_thread = client = None
        summary = dict(schema='extreme_runtime_receipt_v1',phases=[],first_failure=None,started_unix_ns=time.time_ns())
        old_env = dict(os.environ)
        def pump():
            while not pump_done.is_set():
                try:
                    if stack.native_proxy is not None:
                        stack.poll_native()
                        if stack.native_proxy.failure_event.is_set():
                            diag.fail('native_capture_failure',stack.native_proxy.first_failure)
                            return
                except Exception as exc:
                    diag.fail('native_capture_reader_failed',str(exc))
                    return
                pump_done.wait(.025)
        event(root,'CELL_ACTIVATED',name=name,arm=arm,rps=rps,seconds=seconds,stage=stage)
        try:
            from extreme_load_stack import assert_no_unowned_heavy_work
            summary['host_exclusivity_before_services']=assert_no_unowned_heavy_work(diag)
            stack.prepare()
            save(stack.runtime/D.MARKER,diag.owner)
            if arm=='O':
                diag.prepare_qdrant_startup()
            os.environ.update(stack.env)
            diag.sample('initial',full=True)
            diag.start_monitor()
            if arm!='D':
                with (out/'gateway-config-check.log').open('xb') as logfile:
                    proc=subprocess.Popen([plan['assets']['gateway_binary']['path'],'-config',
                        str(stack.cfg_paths['business']),'-check-config'],cwd=out,env=stack.env,
                        stdout=logfile,stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name=='nt' else 0)
                    diag.register_process('gateway-config-check',proc)
                    try:
                        proc.wait(timeout=5)
                    finally:
                        diag.stop(proc,'gateway-config-check')
                    if proc.returncode!=0:
                        raise ValueError('frozen business config rejected by original binary')
            pump_thread = threading.Thread(target=pump,name='extreme-native-reader')
            pump_thread.start()
            stack.start_dependencies()
            with requests.Session() as session:
                session.trust_env=False
                response=session.get(f"http://127.0.0.1:{plan['ports']['mock']}/admin/status",timeout=5)
                response.raise_for_status()
                status=response.json()
            save(out/'mock-status-before.json',status)
            expected=dict(rng_seed=seed,tokens_range=[20,80],base_latency_ms=120,tpot_ms=8,
                queue_threshold=16,queue_slope_ms=30,max_queue_delay_ms=800,max_inflight=200,
                tpot_batch_threshold=6,tpot_batch_slope=.08,tpot_max_multiple=4)
            if any(status.get(key)!=value for key,value in expected.items()):
                raise ValueError('actual Mock curve differs from frozen')
            if arm=='O':
                stack.prepare_native_indexes()
            if arm!='D':
                stack.start_business_gateway()
            if finite and plan.get('cache_state')=='cold':
                if any(phase['name'] in ('source','warmup') for phase in plan['phases']):
                    raise ValueError('cold formal start has unexpected producer/preheat phase')
                proof=dict(prior_business_HTTP=0,fresh_owned_business_process=arm!='D',
                    exact_cache_driver='not_applicable' if arm=='D' else stack.business['cache']['l2']['driver'],
                    fixture_enabled=stack.env['MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE'],
                    scope='fresh process-local exact caches; empty owned native collection before first business')
                if arm=='O':
                    info=stack._request('GET','/collections/'+plan['collection'],via_capture=True)['result']
                    if info['points_count']!=0 or proof['exact_cache_driver']!='memory':
                        raise ValueError('actual initial cold cache state not empty/local')
                    proof['actual_native_points_count']=info['points_count']
                summary['cold_start_proof']=proof
            sampler=RuntimeSampler(stack,out/'runtime-observation',enabled=True,observe_host_processes=True,
                                   max_bytes=plan['runtime_sampler_cap_bytes'])
            sampler.start()
            target = plan['targets'][0]
            for phase in plan['phases']:
                diag.check()
                phase_name=phase['name']
                directory=out/phase_name
                directory.mkdir()
                trace=directory/'trace.jsonl'
                trace.write_bytes(Path(phase['trace_path']).read_bytes())
                trace_rows=[json.loads(line) for line in trace.read_bytes().splitlines()]
                argv=[plan['assets']['loadgen_binary']['path'],'-url',target,'-model',plan['model'],
                    '-key',API_KEY,'-tenant','loadtest','-system-prompt-repeats','40','-trace',str(trace),
                    '-concurrency',str(phase['concurrency']),'-max-tokens','512','-stream=true',
                    '-request-timeout','30s','-trace-timeout',str(seconds+120)+'s','-drain','30s',
                    '-connection-warm','0','-dial-concurrency',str(phase['concurrency']),
                    '-out-dir',str(directory),'-csv',str(directory/'requests.csv'),'-label',name,
                    '-control-stdin','-live-jsonl','samples.jsonl','-diagnostic-events','diagnostics.jsonl',
                    '-response-evidence','responses.jsonl.gz']
                save(directory/'client-command.json',dict(argv=argv))
                guard=None
                def measure():
                    nonlocal client,guard
                    stack.resource_floor('client_'+phase_name)
                    client=ControlledClient(argv,directory,trace,env=stack.env,drain_seconds=30)
                    diag.register_process('loadgen-'+phase_name,client.proc)
                    guard=FailureAwareGuard(directory/'responses.jsonl.gz',trace_rows,arm,diag).start()
                    timer=None
                    if phase_name=='formal' and stop_after is not None:
                        timer=threading.Timer(stop_after,lambda:diag.abort.request('qualification_explicit_stop',{}))
                        timer.start()
                    try:
                        result=client.wait(diag.abort,timeout=seconds+120)
                    finally:
                        if timer:
                            timer.cancel()
                    guarded=guard.finish_accounted(directory/'requests.csv')
                    row=dict(name=phase_name,client=result,raw_guard=guarded)
                    summary['phases'].append(row)
                    if result.get('forced') or not result.get('control_accepted'):
                        raise ValueError('controlled client accounting/lifecycle invalid')
                    if result.get('errors'):
                        raise ValueError('controlled client evidence errors: '+repr(result['errors']))
                    if phase_name!='formal' and result.get('outcome')!='completed':
                        raise ValueError('source/warmup failed; no capacity admission')
                diag.action('phase_'+phase_name,phase['estimated_increment_bytes'],measure,full=False)
                if phase_name=='source' and arm=='O':
                    summary['native_source_readback']=stack.verify_source_phase(directory,trace_rows)
            with requests.Session() as session:
                session.trust_env=False
                response=session.get(f"http://127.0.0.1:{plan['ports']['mock']}/admin/status",timeout=5)
                response.raise_for_status()
                save(out/'mock-status-after.json',response.json())
        except BaseException as exc:
            diag.fail('extreme_batch_failed',dict(type=type(exc).__name__,reason=str(exc)))
            summary['error']=dict(type=type(exc).__name__,reason=str(exc),traceback=traceback.format_exc())
        finally:
            if client is not None and client.proc.poll() is None:
                diag.abort.request('finalize_pending_client',{})
                client.wait(diag.abort,timeout=35)
            if sampler:
                summary['runtime_sampler']=sampler.close()
            try:
                summary['stack_close']=stack.stop()
                if summary['stack_close'].get('cleanup_blocked') or summary['stack_close'].get('errors'):
                    diag.fail('stack_close_not_valid',summary['stack_close'].get('errors'))
            except Exception as exc:
                diag.fail('stack_close_failed',str(exc))
                summary['stack_close_error']=str(exc)
            pump_done.set()
            if pump_thread:
                pump_thread.join(3)
            if stack.native_proxy is not None:
                try:
                    deadline=time.monotonic()+5
                    while stack.poll_native():
                        if time.monotonic()>deadline:
                            raise TimeoutError('native final tail exceeded')
                except Exception as exc:
                    diag.fail('native_final_tail_failed',str(exc))
            try:
                diag.assert_cleanup_safe()
                diag.sample('before_source_audit',full=True)
                if (diag.maximum or 0)+112*MIB+64*MIB>=768*MIB:
                    raise ValueError('audit and finish reserve exceed early threshold')
                summary['source_audit']=source_gate(plan,out,summary.get('stack_close',{}))
                if not summary['source_audit']['valid']:
                    diag.fail('source_evidence_invalid',summary['source_audit'])
            except Exception as exc:
                diag.fail('source_or_lifecycle_audit_failed',str(exc))
                summary['source_error']=str(exc)
            diag.finished.set()
            if diag.monitor:
                diag.monitor.join(10)
            try:
                diag.sample('final',full=True)
            except Exception as exc:
                diag.fail('final_resource_sample_failed',str(exc))
            try:
                check_frozen(root)
                summary['source_hashes_stable']=True
                summary['asset_hashes_stable']=all(sha(item['path'])==item['sha256'] for item in plan['assets'].values())
                if not summary['asset_hashes_stable']:
                    diag.fail('frozen_asset_changed',{})
            except Exception as exc:
                summary['source_hashes_stable']=False
                diag.fail('frozen_identity_changed',str(exc))
            close=summary.get('stack_close',{})
            summary.update(first_failure=diag.first_failure,ended_unix_ns=time.time_ns(),
                all_original_instances_exited=close.get('all_original_instances_exited') is True,
                unforced=not any(row.get('forced') for row in diag.result['processes']),
                resources_valid=diag.first_failure is None,
                source_evidence_valid=summary.get('source_audit',{}).get('valid') is True,
                resources=dict(max_logical_bytes=diag.maximum,max_allocated_bytes=diag.maximum_allocated),
                process_exit_evidence=diag.result['processes'])
            save(out/'runtime-receipt.json',summary)
            save(out/'diagnostic-result.json',diag.result)
            os.environ.clear()
            os.environ.update(old_env)
        audit_module = os.environ.get('EXTREME_AUDIT_MODULE')
        if audit_module:
            # Candidate-package selection: the exact reviewed audit module is
            # chosen by the invoking controller, not by a renamed frozen file.
            spec = importlib.util.spec_from_file_location('extreme_load_audit_candidate', audit_module)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            review = module.audit_batch(out, judge_root=Path(read(root/'protocol.json')['v9_root'])/'c')
        else:
            from extreme_load_audit import audit_batch
            review = audit_batch(out, judge_root=Path(read(root/'protocol.json')['v9_root'])/'c')
        save(folder/'independent-review.json',review)
        event(root,'CELL_CLOSED',name=name,first_failure=diag.first_failure,
              review_path=str(folder/'independent-review.json'))
        return review


    args = (root, name, arm, rps, seconds, scenario, seed, stage, stop_after)
    _signed_window_preflight(*args)
    lock_path = root/'main/controller-dispatch-v1.lock'
    # Stale locks and reservations require explicit review; never auto-clear after a crash.
    with lock_path.open('x', encoding='utf-8') as lock:
        lock.write(json.dumps({'name': name, 'pid': os.getpid()}))
    try:
        signed_payload = _signed_window_preflight(*args)
        reservation = root/'main'/('controller-reservation-v1-'+name+'.json')
        save(reservation, {'schema': 'finite_controller_reservation_v1', 'name': name,
                           'created_unix_ns': time.time_ns()})
        return _run_cell_reserved()
    finally:
        lock_path.unlink()



def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--v9-root',type=Path)
    sub=parser.add_subparsers(dest='action',required=True)
    sub.add_parser('freeze')
    single=sub.add_parser('cell')
    single.add_argument('--name',required=True)
    single.add_argument('--arm',choices=['D','G','O'],required=True)
    single.add_argument('--rps',required=True)
    single.add_argument('--seconds',type=int,required=True)
    single.add_argument('--scenario',choices=['mixed','miss','hot'],default='mixed')
    single.add_argument('--stage',default='qualification')
    single.add_argument('--seed',type=int,default=2026110101)
    single.add_argument('--stop-after',type=float)
    args=parser.parse_args()
    if args.action=='cell':
        exact_rate=Fraction(args.rps)
        args.rps=exact_rate.numerator if exact_rate.denominator==1 else float(exact_rate)
    if not args.root.is_absolute():
        raise ValueError('absolute experiment root required')
    if args.action=='freeze':
        freeze(args.root,args.v9_root)
    else:
        result=run_cell(args.root,args.name,args.arm,args.rps,args.seconds,args.scenario,args.seed,args.stage,args.stop_after)
        return 0 if result.get('experiment_valid') is True else 1


if __name__=='__main__':
    raise SystemExit(main())
