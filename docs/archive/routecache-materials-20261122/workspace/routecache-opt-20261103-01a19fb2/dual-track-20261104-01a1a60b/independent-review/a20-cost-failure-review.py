"""Closed A20 pair: six-ID cancellation evidence and unchanged metric parser."""
from pathlib import Path
import datetime as dt
import gzip
import hashlib
import json
import sys

BASE = Path(__file__).resolve().parents[2]
RUN = BASE / 't-01a1a60b/a1'
OUT = Path(__file__).resolve().parent
for p in (BASE, BASE / 'takeover-20261104-01a1a514/overlap-v19'):
    sys.path.insert(0, str(p))
import overlap_do_verifier_v1 as original

sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
read = lambda p: json.loads(Path(p).read_text('utf-8-sig'))
ledger_before = sha(BASE / 'load-ledger.jsonl')
gateway = RUN / 'batches/c064-gateway'
cost = read(gateway / 'overlap-cost-verification.json')
ids = set(cost['unknown_Do_only_or_stage_only_IDs'])
assert len(ids) == 6 and cost['passed'] is False and cost['count_complete'] is False
capture = read(gateway / 'matrix-integrity-verification.json')
scalar = {r['request_id']: r for r in capture['gateway_scalar_observations']['scalar_records'] if r['request_id'] in ids}

# Filter the two closed, source-bound logs. Decode only the six selected rows;
# no profile_export_raw content is scanned for this cancellation investigation.
selected = []
sources = {}
for relative in ('native/gateway.stdout.log.gz', 'artifacts/profile_export.jsonl.gz'):
    path = gateway / relative
    assert sha(path) == cost['source_sha256'][str(path)]
    sources[str(path)] = sha(path)
    rows = {}
    with gzip.open(path, 'rb') as stream:
        for line in stream:
            found = [rid for rid in ids if rid.encode() in line]
            if not found:
                continue
            value = json.loads(line)
            for rid in found:
                rows[rid] = value
            if len(rows) == len(ids):
                break
    assert set(rows) == ids
    selected.append(rows)
access, traces = selected
six = []
for rid in sorted(ids):
    row, trace, observation = access[rid], traces[rid]['trace_data'], scalar[rid]['gateway_observation']
    six.append({'request_id': rid,
        'delivery': row['cache_status'],
        'Do_calls': row['semantic_overlap_do_calls'],
        'lookup_done_elapsed_ns': row['semantic_overlap_lookup_done_elapsed_ns'],
        'cancel_requested_elapsed_ns': row['semantic_overlap_cancel_requested_elapsed_ns'],
        'Do_start_elapsed_ns': row['semantic_overlap_do_start_elapsed_ns'],
        'Do_return_elapsed_ns': row['semantic_overlap_do_return_elapsed_ns'],
        'Do_error': row['semantic_overlap_do_error'],
        'returned_upstream_status': row.get('semantic_overlap_returned_status'),
        'work_release_elapsed_ns': row['semantic_overlap_work_released_elapsed_ns'],
        'scalar_attempts': observation['attempts'],
        'native_HTTP_trace_scope': 'client to Gateway, not Gateway to Mock',
        'native_HTTP_response_status': trace['response_status_code'],
        'Mock_stage_records': 0,
        'remote_request_received': None,
        'actual_remote_work_units': None,
        'proved_not_sent_before_transport': False})

metrics, error_scope = {}, {}
metric_sources = [BASE / 'takeover-20261104-01a1a514/overlap-v19/overlap_do_verifier_v1.py', BASE / 'takeover-20261104-01a1a514/overlap-v19/overlap_oo_verifier_v2.py']
for role in ('direct', 'gateway'):
    batch = RUN / 'batches' / ('c064-' + role)
    result = read(batch / 'matrix-integrity-verification.json')
    # Exact existing parser/definitions; its normal current-pair NEW metric
    # extraction is reused, not a replacement raw-data analysis platform.
    metrics[role] = original.metrics(batch, result, RUN / 'data/c064/labels.jsonl')
    error_scope[role] = {'original_capture_gate_passed': result['passed'],
        'raw_HTTP_status_counts': result['raw_HTTP_status_counts'],
        'native_registered_counters': result['native_counters'],
        'native_error_request_count_export': result['native_error_request_count_export'],
        'raw_error_classification': result['all_raw_error_classification']}
    metric_sources += [batch / 'matrix-integrity-verification.json', batch / 'artifacts/profile_export_aiperf.json']
value_gate = original.value_gate(metrics['direct'], metrics['gateway'])
throughput_increase = metrics['gateway']['native_complete_throughput'] / metrics['direct']['native_complete_throughput'] - 1
checkpoint = read(RUN / 'checkpoint-c064-route-a-grace30-do-v20-v1.json')
ledger = [json.loads(line) for line in (BASE / 'load-ledger.jsonl').read_text('utf-8-sig').splitlines()]
charged = 22402 + sum(row['charged_seconds'] for row in ledger if row.get('event') == 'LOAD_CHARGED_BEFORE_ACTIVATION')
assert sha(BASE / 'load-ledger.jsonl') == ledger_before

report = {'schema': 'independent_A20_cost_invalid_closed_pair_review_v1',
    'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
    'classification': 'COST_INVALID_DIAGNOSTIC_ONLY',
    'valid_D_O_pair': False, 'formal_pairs_added': 0, 'project_complete': False,
    'checkpoint_state': checkpoint['state'], 'checkpoint_completed_windows': checkpoint['completed_windows'],
    'candidate_revision': 20, 'charged_seconds': charged, 'new_review_charge_seconds': 0,
    'original_failure_retained': True, 'refund_or_reclassification_to_valid': False,
    'cost_failure': {k: cost[k] for k in ('passed', 'count_complete', 'issues', 'all_observed_Mock_records', 'total_known_Do_calls_including_four_primes', 'all_Do_call_counts_observed', 'conditional_no_channel_overflow', 'channel_capacity', 'shutdown_flush_ACK', 'known_valid_Mock_work_units_partial', 'all_executed_Mock_work_units', 'Mock_status_counts', 'duplicate_backend_IDs', 'unexpected_backend_IDs', 'invalid_backend_records')},
    'six_attempts': six,
    'six_summary': {'HIT_Do_with_no_stage': 6, 'WroteRequest_count0': sum(r['scalar_attempts'][0]['wrote_request_count'] == 0 for r in six), 'WroteRequest_count1_without_error': sum(r['scalar_attempts'][0]['wrote_request_count'] == 1 and r['scalar_attempts'][0]['write_errors'] == 0 for r in six), 'proved_pre_transport_aborts': 0},
    'bound_Mock_quiescence': read(gateway / 'backend-quiescence.json'),
    'bound_Mock_status_before': read(gateway / 'native-snapshots/before/mock-status.txt'),
    'bound_Mock_status_after': read(gateway / 'native-snapshots/after/mock-status.txt'),
    'conclusions': [
        'All six are actual local Adapter.Do invocations with cache-winner cancellation errors and no returned upstream status; invocation is not evidence that a remote generation began.',
        'Three have no WroteRequest event; three have one success callback. Neither absence of the callback nor a successful local write is a remote receive/terminal acknowledgement.',
        'The retained native HTTP traces observe client-to-Gateway delivery only. They cannot prove Gateway-to-Mock send or receive status.',
        'Cancel-request, Do-start and return timestamps often coincide at observed clock resolution; no Do-entry context-state or pre-transport abort witness was recorded. Canceled-before-send cannot be backfilled.',
        'Aggregate zero occupancy and zero failed/rejected counters close quiescence but not six per-request costs. completed excludes the separately logged canceled requests and is not a total-received counter.',
        'The original cost failure and null all-executed-work remain. Existing observations do not justify reclassifying the six unknown remote costs as zero.'],
    'minimum_future_fix': [
        'Keep Adapter.Do invocation counts distinct from actual transport calls. If an adapter explicitly short-circuits on canceled context before invoking http.Client.Do, emit a source-bound per-attempt pre-transport-abort witness only in that branch.',
        'Reconcile invocations as explicit pre-transport aborts plus actual transport calls. A context snapshot or missing WroteRequest alone cannot certify an unsent branch.',
        'For attempts entering transport, retain unknown cost unless independent backend receive/terminal and complete drain evidence closes their population. Add only the minimal needed receipt/counter/flush witness; do not relax old gate or edit this run.',
        'A last pre-dispatch ready/cancel check can reduce avoidable calls but cannot retroactively classify the current six, and its remaining race still needs correct accounting.'],
    'diagnostic_metrics': metrics, 'diagnostic_three_metric_gate': value_gate,
    'native_complete_throughput_relative_increase': throughput_increase,
    'errors_and_capture': error_scope,
    'metric_interpretation': 'Both native capture gates passed, but O full-cost failed. Values are diagnostic only. TPOT benefits include cache delivery; Mock work units are not real model tokens. Native export missing error scalar stays null; registered native counters separately report errors0/cancelled0.',
    'source_sha256': {**sources, **{str(p): sha(p) for p in [*metric_sources, gateway / 'overlap-cost-verification.json', gateway / 'backend-quiescence.json', RUN / 'checkpoint-c064-route-a-grace30-do-v20-v1.json', RUN / 'data/c064/labels.jsonl']}},
    'ledger_sha256': ledger_before,
    'production_or_old_gate_modified': False, 'services_or_pressure_started': False}
output = OUT / 'a20-cost-failure-v1.json'
with output.open('x', encoding='utf-8') as stream:
    json.dump(report, stream, ensure_ascii=True, indent=2)
print(json.dumps({'path': str(output), 'classification': report['classification'], 'charged_seconds': charged, 'six_summary': report['six_summary'], 'metrics': metrics, 'reductions': value_gate['reductions'], 'throughput_relative_increase': throughput_increase}, ensure_ascii=True))
