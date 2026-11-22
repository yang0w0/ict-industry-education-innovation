"""Read-only B24 native60 pair review; never runs services, tests or loads."""
from pathlib import Path
import collections, datetime as dt, gzip, hashlib, importlib.util, json, math, re, sys
import psutil

BASE = Path(__file__).resolve().parents[2]
RUN = BASE / 't-01a1a6b3/b2'
SEAL = BASE / 'continuation-20261104-01a1a6b3/candidate-b24'
OUT = Path(__file__).resolve().parent
for path in (BASE, SEAL, BASE / 'takeover-20261104-01a1a514/overlap-v19'):
    sys.path.insert(0, str(path))
import overlap_do_verifier_v1 as original_metrics
import overlap_do_cost_v1 as original_cost

read = lambda path: json.loads(Path(path).read_text('utf-8-sig'))
sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()

def rows(path):
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(path, 'rt', encoding='utf-8-sig') as stream:
        for line in stream:
            line = re.sub(r'^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2} ', '', line, count=1)
            if line.lstrip().startswith('{'):
                yield json.loads(line)

def stats(values):
    values = sorted(v for v in values if type(v) in (int, float) and math.isfinite(v))
    if not values:
        return dict(observed=0, mean=None, p99_nearest_rank=None, min=None, max=None)
    return dict(observed=len(values), mean=sum(values)/len(values),
                p99_nearest_rank=values[math.ceil(.99*len(values))-1], min=values[0], max=values[-1])

sources, checks = {}, {}
def bind(path):
    path = Path(path)
    sources[str(path)] = sha(path)
    return path

ledger_sha = sha(BASE / 'load-ledger.jsonl')
decision = read(bind(RUN / 'DO-value-and-cost-decision.json'))
checkpoint = read(bind(RUN / 'checkpoint-c064-route-b-staged-do-v24-attempt2.json'))
spec = importlib.util.spec_from_file_location('b24_readonly_pair_binding', SEAL / 'native_do_binding_v24_attempt2.py')
binding = importlib.util.module_from_spec(spec)
spec.loader.exec_module(binding)
protocol, graph = binding.module.c.verify_frozen(64, RUN)
checks['frozen_source_binary_config_collector_bindings_current'] = True
candidate = read(bind(SEAL / 'candidate-v24.json'))
checks['new_candidate46_source_binding'] = len(candidate['source_files']) == 46 and candidate['runtime_revision'] == 24 and all(sha(Path(candidate['source_root']) / name) == digest for name, digest in candidate['source_files'].items())
checks['complete_two_fresh_windows'] = checkpoint['state'] == 'complete' and checkpoint['completed_windows'] == checkpoint['new_activated_windows'] == 2 and checkpoint['reused_direct_closed_evidence'] is False and checkpoint['capture_integrity'] is True
checks['same_C64_native60_workload'] = protocol['tier'] == dict(C=64, workers=8, record_processors=4, cap=6000, duration=60, grace=120)
for name in ('candidate-v24.json', 'build-receipt-v24.json', 'independent-review-v24.json', 'native-do-plan-v24-attempt2.json', 'native_do_binding_v24_attempt2.py', 'native_do_binding_v24.py', 'gateway-cgo0-v24.exe'):
    bind(SEAL / name)
bind(RUN / 'protocol-c064-route-b-staged-do-v24-attempt2.json')
labels = {r['session_id']: r['cohort'] for r in rows(bind(RUN / 'data/c064/labels.jsonl'))}
input_sha = sha(bind(RUN / 'data/c064/requests.jsonl'))
metrics, costs, gates, resources, owned, windows, cohorts, configs = {}, {}, {}, {}, {}, {}, {}, {}
access = {}

for role, sub in [('direct', 'nc'), ('gateway', 'nt')]:
    batch = RUN / 'batches' / ('c064-' + role)
    gate = read(bind(batch / 'matrix-integrity-verification.json'))
    gates[role] = gate
    cost = original_cost.verify(batch, gate, role)
    saved = read(bind(batch / 'overlap-cost-verification.json'))
    costs[role] = cost
    checks[role + '_cost_reparsed_pass_complete'] = cost['passed'] is True and cost['count_complete'] is True and not cost['issues'] and all(cost[k] == saved[k] for k in ['all_observed_Mock_records', 'all_executed_Mock_work_units', 'unknown_Do_only_or_stage_only_IDs'])
    if role == 'direct':
        checks['direct_native_IDs_unique_and_complete_anonymous_primes_aggregate_only'] = cost['native_request_stage_linkage_complete'] is True and not cost['missing_or_nonunique_native_stage_IDs'] and not cost['unexpected_backend_IDs'] and not cost['invalid_backend_records']
    else:
        checks['gateway_unique_no_unknown_cost_IDs'] = all(not cost[k] for k in ['unknown_Do_only_or_stage_only_IDs', 'duplicate_backend_IDs', 'unexpected_backend_IDs', 'invalid_backend_records'])
    for path, digest in saved['source_sha256'].items():
        assert sha(path) == digest, path
        sources[path] = digest
    metrics[role] = original_metrics.metrics(batch, gate, RUN / 'data/c064/labels.jsonl')
    checks[role + '_metrics_match_original_decision'] = metrics[role] == decision['metrics'][role]
    counters = gate['native_counters']
    checks[role + '_original_capture_SSE_zero_errors_cancel'] = gate['passed'] is True and not gate['issues'] and gate['strict_result']['passed'] is True and counters['errors'] == counters['cancelled'] == 0 and counters['issued'] == counters['completed_including_errors'] == gate['issued_count'] and gate['raw_HTTP_status_counts'] == {'200': gate['issued_count']} and gate['all_raw_SSE_complete_count'] == gate['issued_count']
    checks[role + '_actual_peak64_complete_TPOT'] = gate['strict_result']['http_observed_concurrency_all_responses']['peak'] == 64 and gate['strict_result']['valid_tpot_requests'] == gate['issued_count']
    checks[role + '_native60_cap6000_not_exhausted'] = counters['duration_seconds'] == 60 and counters['request_safety_cap'] == 6000 and gate['issued_count'] < 6000
    windows[role] = read(bind(batch / 'window.json'))
    if role == 'gateway':
        configs[role] = read(bind(batch / 'configuration-verification.json'))
    launch = read(bind(batch / 'launch.json'))
    checks[role + '_same_frozen_input'] = launch['inputs_sha256'] == input_sha
    mapping, native = {}, set()
    for trace in rows(bind(batch / 'artifacts/profile_export.jsonl.gz')):
        meta = trace['metadata']
        uuid = meta['x_request_id']
        assert uuid not in native
        native.add(uuid)
        headers = {k.lower(): v for k, v in trace['trace_data']['response_headers'].items()}
        rid = uuid if role == 'direct' else headers['x-request-id']
        assert rid not in mapping
        mapping[rid] = labels[meta['conversation_id']]
    checks[role + '_whole_native_ID_mapping'] = native == set(gate['expected_UUID_start']) and len(mapping) == gate['issued_count']
    cohorts[role] = mapping
    if role == 'gateway':
        selected = {r['request_id'] for r in gate['gateway_scalar_observations']['scalar_records']}
        data = [x for x in rows(bind(batch / 'native/gateway.stdout.log.gz')) if x.get('request_id') in selected]
        checks['whole_gateway_access_ID_mapping'] = len(data) == len({x['request_id'] for x in data}) == gate['issued_count'] and {x['request_id'] for x in data} == set(mapping)
        access = {x['request_id']: x for x in data}
        checks['gateway_actual_staged_overlap_false'] = configs[role]['execution_core'] == 'staged' and configs[role]['overlap_upstream'] is False
        checks['NEW_all_MISS_no_cache_reuse'] = all(x['cache_status'] == 'MISS' for rid, x in access.items() if mapping[rid] == 'NEW')
    else:
        ready = read(bind(batch / 'native/ready.json'))
        checks['direct_actual_fresh_baseline_endpoint'] = ready['arm'] == 'baseline' and ready['endpoint'] == launch['argv'][launch['argv'].index('--url')+1].rstrip('/') + '/v1/chat/completions'
    assets = read(bind(RUN / f'c064/{sub}/asset-verification.json'))
    checks[role + '_actual_asset_gateway_binary_bound'] = assets['assets']['gateway']['sha256'] == candidate['binary']['sha256'] and assets['assets']['gateway']['match'] is True
    live = list(rows(bind(batch / 'resources.jsonl')))
    final = read(bind(batch / 'final-resource-check.json'))
    role_final = read(bind(batch / 'final-role-resource-check.json'))
    start = read(bind(batch / 'native-start-headroom.json'))
    checks[role + '_saved_final_resource_pass'] = final['passed'] is True and role_final['passed'] is True and not final['failures'] and not role_final['failures']
    checks[role + '_native12GiB_guard'] = start['admitted'] is True and start['required_memory_bytes'] == 12*1024**3 and start['available_memory_bytes'] >= start['required_memory_bytes']
    checks[role + '_sampled_live_resource_floors'] = bool(live) and all(x['available_memory_bytes'] >= 7.5*1024**3 and x['volume_free_bytes'] >= 32*1024**3 and x['evidence_bytes'] < 768*1024**2 and x['aggregate_evidence_bytes'] < 24*1024**3 and not x['inventory_errors'] for x in live)
    for sample in live:
        for process in sample['processes']:
            owned[(process['pid'], process['create_time'])] = process
    resources[role] = dict(samples=len(live), RAM_available_bytes=stats(x['available_memory_bytes'] for x in live), disk_free_bytes=stats(x['volume_free_bytes'] for x in live), window_evidence_bytes=stats(x['evidence_bytes'] for x in live), aggregate_evidence_bytes=stats(x['aggregate_evidence_bytes'] for x in live), native_start=start, continuous_occupancy=None)
    close = read(bind(RUN / f'c064/{sub}/role-closed.json'))
    observer = read(bind(batch / 'native-observer-parent-closure.json'))
    marker = read(bind(batch / 'record-end-observation-verification.json'))
    processor = read(bind(batch / 'native-processor-ownership-verification.json'))
    checks[role + '_saved_owner_and_native_closure'] = close['closed'] is True and not close['surviving_owned_pids'] and close['error'] is None and observer['passed'] is True and marker['passed'] is True and processor['passed'] is True
    checks[role + '_full_record_end_and_four_processor_coverage'] = marker['expected'] == marker['rows'] == marker['unique_UUIDs'] == gate['issued_count'] and not marker['failures'] and marker['observed_read_marker_concurrency']['peak'] == 64 and len(processor['writers']) == 4 and processor['covered_requests'] == sum(x['records'] for x in processor['writers']) == gate['issued_count']
    for path, digest in marker['source_artifact_sha256'].items():
        assert sha(path) == digest, path
        sources[path] = digest
    for process in [*close['processes'], *observer['actual_native_identities'], *processor['writers']]:
        owned[(process['pid'], process['create_time'])] = process

data = list(access.values())
zero = [x for x in data if x['semantic_overlap_do_calls'] == 0]
called = [x for x in data if x['semantic_overlap_do_calls'] == 1]
checks['complete_staged_core_and_terminal_cleanup'] = all(x.get('request_execution_core') == 'staged' and x.get('request_execution_lookup_joined') is True and type(x.get('request_execution_cleanup_ns')) is int and x['request_execution_cleanup_ns'] >= 0 for x in data)
checks['zeroDo_HIT_has_no_virtual_adapter_or_dispatch_events'] = len(zero) + len(called) == len(data) and all(x['cache_status'] == 'HIT' and x.get('request_execution_pre_adapter_callback_entered') is None and len((x.get('gateway_observation') or {}).get('attempts') or []) == 0 and all(k not in x for k in ['semantic_overlap_do_start_elapsed_ns', 'semantic_overlap_do_return_elapsed_ns', 'semantic_overlap_response_close_elapsed_ns', 'semantic_overlap_returned_status', 'gateway_dispatch_started_elapsed_ms']) for x in zero)
checks['actual_Do1_callback_and_attempt_counts_consistent'] = all(x.get('request_execution_pre_adapter_callback_entered') is True and len((x.get('gateway_observation') or {}).get('attempts') or []) == 1 for x in called)
checks['candidate_HIT_waits_before_Do'] = all(x['semantic_overlap_do_calls'] == 0 for x in data if x.get('request_execution_stage1_verdict') == 'candidates' and x['cache_status'] == 'HIT')
checks['dispatch_wait_complete_and_valid'] = all(type(x.get('request_execution_dispatch_wait_ns')) is int and x['request_execution_dispatch_wait_ns'] >= 0 and x.get('request_execution_stage1_verdict') in ['candidates', 'definite_miss', 'escalate', 'lookup_complete'] for x in data)
coverage = dict(denominator=len(data), cohorts=dict(collections.Counter(cohorts['gateway'].values())), core_modes=dict(collections.Counter(x['request_execution_core'] for x in data)), verdicts=dict(collections.Counter(x['request_execution_stage1_verdict'] for x in data)), outcomes=dict(collections.Counter(x['request_execution_selected_outcome'] for x in data)), Do_counts=dict(collections.Counter(x['semantic_overlap_do_calls'] for x in data)), zero_Do_HIT_requests=len(zero), actual_business_Do_calls=len(called), lookup_abandoned=sum(x.get('request_execution_lookup_abandoned') is True for x in data), writeback_skipped=sum(x.get('request_execution_semantic_writeback_skipped') is True for x in data), pre_adapter_skip_branch=sum(x.get('request_execution_pre_adapter_skips', 0) for x in data), discarded_late_HIT=sum(x.get('request_execution_discarded_lookup_hit') is True for x in data), discarded_late_panic=sum(x.get('request_execution_discarded_lookup_panic') is True for x in data), cleanup_ns=stats(x['request_execution_cleanup_ns'] for x in data), dispatch_wait_by_group={})
for cohort, path in [('NEW', 'MISS'), ('REPEAT', 'MISS'), ('REPEAT', 'HIT')]:
    group = [x for rid, x in access.items() if cohorts['gateway'][rid] == cohort and x['cache_status'] == path]
    coverage['dispatch_wait_by_group'][cohort + '/' + path] = dict(requests=len(group), verdicts=dict(collections.Counter(x['request_execution_stage1_verdict'] for x in group)), wait_ns=stats(x['request_execution_dispatch_wait_ns'] for x in group), Do_calls=sum(x['semantic_overlap_do_calls'] for x in group))

stable = []
final_stable = []
for path in sorted(RUN.glob('stable-headroom-*.json')):
    value = read(bind(path))
    if value['schema'] == 'B22_b2_stable_prearm_headroom_v1':
        samples = value['samples']
        okay = value['admitted'] is True and value['before_precharge_and_dependency_start'] is True and len(samples) == 7 and all(x['available_memory_bytes'] >= 16*1024**3 for x in samples) and samples[-1]['elapsed_seconds'] >= 30 and all(samples[i+1]['elapsed_seconds']-samples[i]['elapsed_seconds'] >= 5 for i in range(6))
        stable.append(dict(remaining_arms=value['remaining_arms'], seven_sample30s_pass=okay, minimum_RAM_bytes=min(x['available_memory_bytes'] for x in samples), span_seconds=samples[-1]['elapsed_seconds'], last_sample_at_utc=samples[-1]['at_utc'], path=str(path)))
    else:
        assert value['admitted'] is True and value['available_memory_bytes'] >= 16*1024**3 and value['required_memory_bytes'] == 16*1024**3 and value['after_original_identity_inventory_budget_deadline_checks'] is True and value['before_precharge_and_dependency_start'] is True and sha(value['stable_window_witness']['path']) == value['stable_window_witness']['sha256']
        final_stable.append(dict(at_utc=value['at_utc'], available_memory_bytes=value['available_memory_bytes'], witness=value['stable_window_witness']['path'], path=str(path)))
checks['both_independent16GiB_30s_precharge_windows_pass'] = len(stable) == len(final_stable) == 2 and {x['remaining_arms'] for x in stable} == {1, 2} and all(x['seven_sample30s_pass'] for x in stable)
for path in RUN.glob('admission-*.json'):
    value = read(bind(path))
    assert value['admitted'] is True and not value['failures'], path

current = []
for (pid, created), process in sorted(owned.items()):
    try:
        actual = psutil.Process(pid)
        state = 'PID_reused_original_exited' if abs(actual.create_time()-created) > .02 else ('original_alive' if actual.is_running() else 'original_exited')
    except psutil.NoSuchProcess:
        state = 'PID_absent_original_exited'
    except psutil.AccessDenied:
        state = 'unknown_access_denied'
    current.append(dict(pid=pid, create_time=created, state=state, observed_role=process.get('role', process.get('name'))))
checks['all_observed_owned_original_identities_currently_exited'] = all(x['state'] in ['PID_reused_original_exited', 'PID_absent_original_exited', 'original_exited'] for x in current)
ledger = list(rows(BASE / 'load-ledger.jsonl'))
all_charges = [x for x in ledger if x.get('event') == 'LOAD_CHARGED_BEFORE_ACTIVATION']
charges = [x for x in all_charges if Path(x.get('path', '')) == RUN]
opening = all_charges[0]['charged_total_seconds'] - all_charges[0]['charged_seconds']
running = opening
ledger_valid = True
for charge in all_charges:
    running += charge['charged_seconds']
    ledger_valid &= running == charge['charged_total_seconds']
checks['ledger_no_refund_continuous_total'] = ledger_valid and running == 41262
checks['pair500_total41262_original14640hold'] = len(charges) == 2 and {x['arm'] for x in charges} == {'direct', 'gateway'} and sum(x['charged_seconds'] for x in charges) == 500 and charges[0]['charged_total_seconds']-charges[0]['charged_seconds'] == 40762 and protocol['formal_hold_seconds'] == 14640
checks['no_charge_or_window_reuse_from_retained_b1_failure'] = all(Path(x.get('path', '')) != BASE / 't-01a1a6b3/b1' for x in all_charges) and (BASE / 't-01a1a6b3/b1/protocol-c064-route-b-staged-do-v24-v1.json').is_file() and not (BASE / 't-01a1a6b3/b1/batches').exists()
checks['fresh_arms_serial'] = windows['direct']['finished_at_utc'] < windows['gateway']['started_at_utc']
for remaining, role in [(2, 'direct'), (1, 'gateway')]:
    witness = next(x for x in stable if x['remaining_arms'] == remaining)
    final = next(x for x in final_stable if x['witness'] == witness['path'])
    charge = next(x for x in charges if x['arm'] == role)
    checks[role + '_own_stability_and_final16GiB_precedes_charge'] = witness['last_sample_at_utc'] <= final['at_utc'] <= charge['at_utc'] < windows[role]['started_at_utc']
checks['review_did_not_change_ledger'] = sha(BASE / 'load-ledger.jsonl') == ledger_sha
metric_gate = original_metrics.value_gate(metrics['direct'], metrics['gateway'])
checks['reparsed_metric_gate_matches_saved'] = metric_gate == decision['value_gate']

report = dict(schema='B24_b2_closed_pair_independent_review_v1', at_utc=dt.datetime.now(dt.timezone.utc).isoformat(), integrity_accepted_with_declared_scope=all(checks.values()), checks=checks, classification='COMPLETE_SAME_PAIR_DIAGNOSTIC_INTEGRITY_PASS_PERFORMANCE_TARGET_FAIL' if all(checks.values()) else 'INDEPENDENT_REVIEW_FAILED', valid_qualified_goal_pair=False, formal_pairs_added=0, qualified_independent_pairs_added=0, project_complete=False, metrics=metrics, three_metric_gate=metric_gate, core_coverage=coverage, resource_summary=resources, actual_precharge_stability=stable, actual_final16GiB_rechecks=final_stable, owned_process_current_identity_checks=current, cost_scope={role: {k: costs[role].get(k) for k in ['passed', 'count_complete', 'count_complete_scope', 'all_observed_Mock_records', 'all_executed_Mock_work_units', 'total_known_Do_calls_including_four_primes', 'Mock_status_counts', 'unknown_Do_only_or_stage_only_IDs', 'duplicate_backend_IDs', 'unexpected_backend_IDs', 'invalid_backend_records', 'conditional_no_channel_overflow', 'shutdown_flush_ACK', 'precise_remote_lifetime_complete']} for role in costs}, budget=dict(before=40762, pair_charge_seconds=500, after=running, formal_hold_seconds=14640, refund=False), evidence_sha256=sources, ledger_sha256=ledger_sha, limitations=['Complete-cost claim is the unchanged declared Do/stage/work-unit counting scope. Exact remote lifetimes and stop acknowledgements remain unknown; four anonymous direct primes have aggregate identity only.', 'Native reader-end markers precede full response/session context exit; full HTTP-call-return or connector-release time remains unknown.', 'Discrete seven-sample admission and live resource samples do not prove continuous memory or occupancy.', 'B24 is compared only with its fresh paired D arm; no B23-to-B24 causal performance claim.', 'Mock work units are not real model tokens. Client cache delivery TPOT does not measure backend generation acceleration.', 'All three performance requirements must pass before independent repeat admission. This60s local pair is not official600s/realPPU/long-term acceptance.', 'Original b1 CP936 pre-load failure and old negative evidence remain unchanged; no services, tests, compilation, load, MC operation or ledger update performed by reviewer.'])
report['supersedes_reviewer_only_error'] = {'report': 'b24-b2-pair-review-v1.json', 'reason': 'The direct ready endpoint includes the chat path while the native CLI --url is the base URL. v2 checks their exact documented path relation; no actual experiment gate changed.'}
with (OUT / 'b24-b2-pair-review-v2.json').open('x', encoding='utf-8') as stream:
    json.dump(report, stream, ensure_ascii=True, indent=2)
summary = {key: report[key] for key in ['classification', 'integrity_accepted_with_declared_scope', 'metrics', 'three_metric_gate', 'core_coverage', 'cost_scope', 'budget']}
summary['failed_checks'] = [key for key, value in checks.items() if not value]
with (OUT / 'b24-b2-summary-v2.json').open('x', encoding='utf-8') as stream:
    json.dump(summary, stream, ensure_ascii=True, indent=2)
print(json.dumps(summary, ensure_ascii=True))
if not report['integrity_accepted_with_declared_scope']:
    sys.exit(1)
