"""Separately frozen, opt-in extreme-load controller. Ordinary gates stay closed.

All services and load are serial and owned by the invoking root controller.
No historical input, judge, result, production source or cleanup policy changes.
"""
from __future__ import annotations

import argparse
import copy
import csv
import gzip
import hashlib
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


def check_frozen(root):
    manifest = read(root/'source-manifest.json')
    changed = [row['path'] for row in manifest['sources'] if sha(row['path']) != row['sha256']]
    if changed:
        raise ValueError('frozen source drift: '+repr(changed[:5]))
    bindings=read(root/'frozen-input-bindings.json')
    if any(sha(root/name)!=digest for name,digest in bindings['files'].items()):
        raise ValueError('frozen protocol/workload/resource/acceptance input drift')
    return manifest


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


def make_plan(root, name, arm, rps, seconds, scenario, seed, stage, stop_after=None):
    protocol = read(root/'protocol.json')
    v9 = Path(protocol['v9_root'])
    plan = read(v9/'main/pdh901-plan.json')
    folder = root/'batches'/name
    folder.mkdir(exist_ok=False)
    workload = build_workload(v9/'c/formal-data-v2', folder/'input', rps, seconds,
                              scenario, v9/'c/build_formal_data.py', warmup_rps=12)
    plan.update(schema='extreme_load_batch_v1', run_id=name, arm=arm, scenario=scenario,
        rps=rps, formal_seconds=seconds, stage=stage, rng_seed=seed,
        protocol_sha256=sha(root/'protocol.json'), budget_root=str(folder), out=str(folder/'run'),
        master_root=str(root), ports=protocol['ports'], collection='extreme_'+name.replace('-','_'),
        wall_limit_seconds=seconds+1200, concurrency=4096,
        min_available_memory_bytes=7*GIB, next_action_memory_reserve_bytes=512*MIB,
        min_free_disk_bytes=32*GIB,
        stop_after_seconds=stop_after, gzip_closed_gateway_logs=arm!='D',
        business_chat_cap=workload['formal']+68, formal_performance_admission=False,
        workload_manifest=str(folder/'input/manifest.json'), workload_manifest_sha256=sha(folder/'input/manifest.json'),
        mock_port=protocol['ports']['mock'], targets=[f"http://127.0.0.1:{protocol['ports']['mock' if arm=='D' else 'gateway']}"],
        phases=[dict(name=phase, count=workload['files'][phase+'-trace.jsonl']['rows'],
            trace_path=workload['files'][phase+'-trace.jsonl']['path'],
            trace_sha256=workload['files'][phase+'-trace.jsonl']['sha256'],
            concurrency=1 if phase=='source' else 128 if phase=='warmup' else 4096,
            estimated_increment_bytes=(32*MIB if phase=='source' else 64*MIB if phase=='warmup'
                                      else max(32*MIB,workload['formal']*35000)),
            settle_after_seconds=0) for phase in ('source','warmup','formal')])
    plan['gateway_overrides'] = gateway_overrides(plan, arm, plan['ports'], plan['collection'])
    argv = plan['mock_argv']
    argv[argv.index('-addr')+1] = f"127.0.0.1:{plan['ports']['mock']}"
    argv[argv.index('-rng-seed')+1] = str(seed)
    n = plan['business_chat_cap']
    budget=read(root/'budget-plan.json')
    growth=dict(fixed_bytes=budget['projected_fixed_native_bytes'],
        per_request_bytes=budget['projected_increment_bytes_per_business_request'],
        decoded_per_request_bytes=budget['projected_decoded_audit_bytes_per_business_request'])
    calibration_path=root/'main/growth-budget.json'
    if calibration_path.exists():
        calibration=read(calibration_path)
        approval=read(root/'c/growth-budget-review.json')
        if (calibration.get('protocol_sha256')!=sha(root/'protocol.json') or
            approval.get('budget_sha256')!=sha(calibration_path) or approval.get('approved') is not True):
            raise ValueError('actual-growth forecast supplement not independently approved')
        growth=calibration['arms'][arm]
        if any(type(growth.get(key)) is not int or growth[key]<=0 for key in
               ('fixed_bytes','per_request_bytes','decoded_per_request_bytes')):
            raise ValueError('positive measured growth forecast fields required')
        plan['growth_calibration']=dict(path=str(calibration_path),sha256=sha(calibration_path))
    plan['growth_forecast']=growth
    plan['phases'][-1]['estimated_increment_bytes']=max(32*MIB,workload['formal']*growth['per_request_bytes'])
    plan['runtime_sampler_cap_bytes']=16*MIB
    if seconds==600:
        policy_path=root/'main/observer-budget.json'
        policy=read(policy_path)
        review=read(root/'c/observer-budget-review.json')
        if (policy.get('protocol_sha256')!=sha(root/'protocol.json') or
            review.get('budget_sha256')!=sha(policy_path) or review.get('approved') is not True or
            not 16*MIB<=policy.get('cap_bytes',0)<=128*MIB):
            raise ValueError('formal actual-growth observer budget not independently frozen')
        plan['runtime_sampler_cap_bytes']=policy['cap_bytes']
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
    check_frozen(root)
    admission=read(root/'c/protocol-review.json')
    if admission.get('protocol_sha256')!=sha(root/'protocol.json') or admission.get('qualification_admitted') is not True:
        raise ValueError('independent frozen-protocol admission missing')
    if admission.get('frozen_bindings_sha256')!=sha(root/'frozen-input-bindings.json'):
        raise ValueError('independent resource/workload binding missing')
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',name):
        raise ValueError('plain unique ASCII cell name required')
    full_range=read(root/'protocol.json').get('full_range')
    if full_range:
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
    folder, plan = make_plan(root,name,arm,rps,seconds,scenario,seed,stage,stop_after)
    budget=read(root/'budget-plan.json')
    growth=plan['growth_forecast']
    prediction=growth['fixed_bytes']+plan['business_chat_cap']*growth['per_request_bytes']+plan['runtime_sampler_cap_bytes']+112*MIB+64*MIB
    decoded_prediction=plan['business_chat_cap']*growth['decoded_per_request_bytes']
    aggregate=P.storage_inventory(root,'cell_admission')
    admission_record=dict(projected_batch_with_full_audit_and_finish_bytes=prediction,
        projected_decoded_audit_bytes=decoded_prediction,
        aggregate_logical_bytes=aggregate['logical_bytes'],aggregate_allocated_bytes=aggregate['allocated_bytes'],
        next_cell_early_bytes=768*MIB,source_decoded_cap_bytes=plan['source_limits']['max_artifact_bytes'],
        source='frozen v9 actual growth plus registered fixed/per-request forecast; not instantaneous strict bound')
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
    from extreme_load_audit import audit_batch
    review=audit_batch(out,judge_root=Path(read(root/'protocol.json')['v9_root'])/'c')
    save(folder/'independent-review.json',review)
    event(root,'CELL_CLOSED',name=name,first_failure=diag.first_failure,
          review_path=str(folder/'independent-review.json'))
    return review


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--v9-root',type=Path)
    sub=parser.add_subparsers(dest='action',required=True)
    sub.add_parser('freeze')
    single=sub.add_parser('cell')
    single.add_argument('--name',required=True)
    single.add_argument('--arm',choices=['D','G','O'],required=True)
    single.add_argument('--rps',type=int,required=True)
    single.add_argument('--seconds',type=int,required=True)
    single.add_argument('--scenario',choices=['mixed','miss','hot'],default='mixed')
    single.add_argument('--stage',default='qualification')
    single.add_argument('--seed',type=int,default=2026110101)
    single.add_argument('--stop-after',type=float)
    args=parser.parse_args()
    if not args.root.is_absolute():
        raise ValueError('absolute experiment root required')
    if args.action=='freeze':
        freeze(args.root,args.v9_root)
    else:
        result=run_cell(args.root,args.name,args.arm,args.rps,args.seconds,args.scenario,args.seed,args.stage,args.stop_after)
        return 0 if result.get('experiment_valid') is True else 1


if __name__=='__main__':
    raise SystemExit(main())
