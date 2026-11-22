"""Independent closed-loop audit and paired D/O evaluation — cl9 v3 build.

v3 changes over the sealed repo v2 (the repo copy is NOT modified):
  - fix3 (HTTP failure keeps identity/conservation): the per-phase audit is
    extracted into _audit_phase(); after _raw_conservation succeeds the CSV
    rows are immediately retained; the ONLY measured-arm gate that changes
    behaviour is "measured arm retained a failed or incomplete request",
    which now raises MeasuredGateError carrying a capacity report with an
    in-flight distribution recovered from the frozen CSV timestamps (marked
    recovered, not salvage). audit_batch merges the retained rows into
    all_rows and marks source_input_coverage=complete, so the source/native
    audits still run independently. Identity gates (unknown/duplicate raw
    identity, CSV missing a planned identity) are NEVER relaxed.
  - fix4 (population vs ID separation): business_chat_cap keeps its total
    registered population meaning; the measured population is the actual
    trace length (measured_population); ID bounds are separate fields
    (trace_id_min / trace_id_max_inclusive / trace_id_exclusive_upper, the
    exclusive upper bound is one past the largest included ID and is NOT a
    population count). Unstarted phases report failures=0 plus
    planned_unrun. Salvage k_max_capacity is explicitly labelled a trace
    index upper bound, not a population, and never proves in-flight capacity.
  - frozen dependencies: extreme_load_audit, audit_formal_raw and
    audit_native_sources are loaded from the cl9 controlled snapshot next to
    this file (audit/deps/); the snapshot manifest binds path + SHA256, the
    actually-loaded __file__ is asserted to live inside the snapshot with the
    bound hash, and the bytes at the registered judge root must equal the
    snapshot. No sys.path pointer into the shared repository.

Consumes frozen HTTP evidence; starts no service and changes no judge.
"""
import argparse
import base64
import csv
import gzip
import hashlib
import importlib.util
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

MIN_TOTAL = {'screen': 40, 'formal': 200}
MIN_NEW = {'screen': 20, 'formal': 100}
SEND_WINDOW_GRACE_NS = 5_000_000
# Client concurrency cap (frozen MAX_INFLIGHT); NOT a gateway queue capacity.
# Instance admission, queue capacity and wait times stay in their own frozen
# configurations and are not touched by this audit.
MAX_INFLIGHT = 300

# The snapshot directory is named 'c' so that the controller's judge root
# (protocol['v9_root'] / 'c') IS this controlled snapshot: load_judges then
# re-imports the very modules pre-registered below and its __file__ assertions
# bind the executed judges to the snapshot, never to the repo.
DEPS = Path(__file__).resolve().parent / 'c'
# audit_direct_raw is the shared decode/require substrate imported by BOTH
# judges; it must be pre-registered from the snapshot or the judges' own
# imports would silently fall back to sys.path (possibly into the repo).
DEPS_NAMES = ('audit_direct_raw', 'audit_formal_raw', 'audit_native_sources',
              'extreme_load_audit')


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _load_frozen_deps():
    """Load the controlled dependency snapshot; never point into the repo.

    Asserts: the snapshot manifest exists and lists every dependency with a
    SHA256; the snapshot file hashes match; the actually-executed module's
    __file__ is the snapshot path (not a repository or judge-root copy).
    """
    binding = json.loads((DEPS / 'frozen-deps.json').read_bytes())
    if binding.get('schema') != 'closed_loop_frozen_deps_v1':
        raise ValueError('wrong frozen dependency manifest schema')
    modules = {}
    for name in DEPS_NAMES:
        entry = binding.get(name) or {}
        path = DEPS / (name + '.py')
        if _sha256(path) != entry.get('sha256'):
            raise ValueError('frozen dependency snapshot hash differs: ' + name)
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        if Path(module.__file__).resolve() != path.resolve():
            raise ValueError('frozen dependency loaded from outside the cl9 snapshot: ' + name)
        modules[name] = module
    return binding, modules


DEPS_BINDING, _DEPS_MODULES = _load_frozen_deps()
A = _DEPS_MODULES['extreme_load_audit']


def _read(path):
    with Path(path).open('rb') as stream:
        return json.load(stream)


def _canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def _p99(values):
    return A.nearest_rank(list(values), .99)


def _reduce(o, d):
    if d is None or d <= 0 or o is None:
        return None
    return 1 - o / d


def _phase_rows(folder):
    with (folder / 'requests.csv').open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def _trace_bounds(trace):
    """Population/ID separation: IDs may be sparse and non-zero-based."""
    ids = [int(item['i']) for item in trace]
    return dict(trace_id_min=min(ids), trace_id_max_inclusive=max(ids),
                trace_id_exclusive_upper=max(ids) + 1,
                trace_id_note='IDs may be sparse and non-zero-based; the population is the '
                              'trace length; trace_id_exclusive_upper is one past the largest '
                              'included ID and is not a population count')


def _recovered_inflight(by_row):
    """In-flight distribution recovered from frozen CSV timestamps only.

    This is recovered evidence (the raw capture could not be cross-checked
    when the measured gate failed); it is marked recovered, never salvage,
    and never constitutes a capacity pass on its own.
    """
    intervals = []
    for row in by_row.values():
        if row.get('dispatch_granted') == 'true' and row.get('http_started_at') and row.get('terminal_at'):
            try:
                intervals.append((A.wall_ns(row['http_started_at']), A.wall_ns(row['terminal_at'])))
            except (ValueError, AssertionError):
                return None
    if not intervals:
        return None
    start = min(left for left, _ in intervals)
    end = max(right for _, right in intervals)
    if start >= end:
        return None
    try:
        distribution = A.inflight_distribution(intervals, start, end)
    except (ValueError, AssertionError):
        return None
    return dict(source='recovered-from-frozen-csv-http-timestamps-not-raw-verified',
                evidence_status='recovered_not_salvaged_not_a_capacity_pass',
                max=distribution['peak'], p50=distribution['p50'], p95=distribution['p95'],
                p99=distribution['p99'], mean=distribution['mean'],
                interval_count=len(intervals),
                observation_seconds=(end - start) / 1e9,
                distribution=[{'inflight': level, 'seconds': seconds / 1e9}
                              for level, seconds in distribution['duration_ns_by_inflight'].items()],
                intervals_sha256=hashlib.sha256(_canon(
                    [[left, right] for left, right in intervals])).hexdigest())


def _worker_prefix_from_csv(by_row, worker_count):
    """Best-effort per-worker last granted trace index, for capacity accounting."""
    last_by_worker, workers = {}, set()
    for row in by_row.values():
        if row.get('dispatch_granted') == 'true':
            try:
                worker = int(row.get('worker_index') or 0)
            except (TypeError, ValueError):
                continue
            workers.add(worker)
            last_by_worker[worker] = max(last_by_worker.get(worker, -1), int(row['trace_index']))
    k_max_capacity = None
    if last_by_worker and worker_count and len(last_by_worker) == worker_count:
        k_max_capacity = max(last_by_worker.values()) + 1
    return sorted(workers), k_max_capacity


class MeasuredGateError(Exception):
    """The measured arm retained a failed or incomplete request.

    Carries a full capacity report recovered from the frozen CSV so that
    operators keep complete success/failure/in-flight statistics while the
    retained identity set still feeds the independent source/native audits.
    """

    def __init__(self, reason, capacity_report):
        super().__init__(reason)
        self.capacity_report = capacity_report


def _raw_conservation(out, plan, phase, folder, by_i, by_row, raw_judge, measured):
    """Verify raw/index/CSV/control identity for one phase; return parsed successes."""
    raw_path = folder / 'responses.jsonl.gz'
    raw_index_path = Path(str(raw_path) + '.index.jsonl')
    close = _read(str(raw_path) + '.summary.json')
    A.require(close['valid'] and not close['error'] and all(close[key] for key in
              ('closed', 'gzip_closed', 'raw_file_closed', 'index_file_closed')), 'raw close invalid')
    A.require(close['compressed_sha256'] == A.sha(raw_path) and close['index_sha256'] == A.sha(raw_index_path),
              'raw/index closed hash differs')
    index_rows = [json.loads(line) for line in raw_index_path.read_bytes().splitlines() if line]
    index = {(row['run_id'], row['trace_index'], row['sequence']): row for row in index_rows}
    A.require(len(index) == len(index_rows), 'raw index duplicate')
    raw_ids, successes = set(), {}
    target = plan['targets'][0]
    with gzip.open(raw_path, 'rb') as stream:
        for line in stream:
            record = json.loads(line)
            key = (record['run_id'], record['trace_index'], record['sequence'])
            ident = int(record['trace_index'])
            A.require(key in index and ident in by_row and ident not in raw_ids,
                      'unknown or duplicate raw identity')
            row, ix = by_row[ident], index[key]
            A.require(record['run_id'] == row['run_id'] == ix['run_id'], 'raw actor identity mismatch')
            A.require(record['response_status'] == int(row['status_code']) == ix['response_status'],
                      'raw HTTP status mismatch')
            A.require(row['terminal_class'] == ix['terminal_class'], 'raw terminal class mismatch')
            A.require(row['target_url'] == ix['target_url'] == target and
                      record['target_url'] == target + '/v1/chat/completions', 'raw target mismatch')
            A.raw_request_check(record, by_i[ident], plan)
            if row['terminal_class'] == 'success':
                A.require(not record['capture_error'] and not record['response_close_error'],
                          'successful body capture error')
                A.require(int(row['status_code']) == 200 and row['response_complete'] == 'true' and
                          row['output_units_valid'] == 'true' and not row['error'] and
                          row['first_content_observed'] == 'true', 'false successful terminal')
                parsed = raw_judge.inspect_record(record, by_i[ident], plan['arm'])
                A.require(not parsed['new_reuse_forbidden'], 'definite forbidden NEW reuse')
                units = parsed['body']['usage']['completion_tokens']
                A.require(units == int(row['completion_tokens']) == ix['completion_tokens'],
                          'actual workunit count differs')
                first, last = int(row['first_content_elapsed_ns']), int(row['last_content_elapsed_ns'])
                A.require(first == ix['first_content_elapsed_ns'] and last == ix['last_content_elapsed_ns'] and
                          0 <= first <= last <= int(row['total_elapsed_ns']), 'body timing differs')
                successes[ident] = parsed
            else:
                A.require(row['dispatch_granted'] == 'true' and bool(row['http_started_at']),
                          'raw failed request was not started')
            raw_ids.add(ident)
    A.require(len(raw_ids) == len(index_rows) == close['records'] == close['terminal_records'],
              'raw/index conservation')
    control = _read(folder / 'requests_control.json')
    runner = _read(folder / 'runner-result.json')
    A.require(control['state'] == 'FINALIZED' and control['accounting_complete'] and
              control['outputs_flushed'] and control['granted_after_stop'] == 0 and not control['errors'],
              'stop/accounting close invalid')
    A.require(runner['client_finished'] and not runner['forced'] and not runner['fallback_used'] and
              not runner['evidence_may_be_missing'] and not runner['errors'], 'runner lifecycle invalid')
    A.require(control['planned'] == len(by_i) and
              control['not_dispatched'] == sum(1 for row in by_row.values()
                                               if row['dispatch_granted'] == 'false'),
              'control planned/undispatched mismatch')
    if measured:
        A.require(control.get('stop_acknowledged') is None or
                  all(int(row['dispatch_granted_elapsed_ns']) <= control['stop_acknowledged']['elapsed_ns']
                      for row in by_row.values() if row['dispatch_granted'] == 'true'),
                  'dispatch qualification after stop acknowledgment')
    return control, runner, successes


def _measured_failure_capacity(plan, phase, by_row, trace):
    """Full capacity accounting for a measured HTTP failure, from the CSV only."""
    terminals = Counter(row['terminal_class'] for row in by_row.values())
    granted = [row for row in by_row.values() if row['dispatch_granted'] == 'true']
    undispatched = [row for row in by_row.values() if row['dispatch_granted'] == 'false']
    successes = terminals.get('success', 0)
    status_codes = Counter(row['status_code'] for row in by_row.values() if row.get('status_code'))
    workers, k_max_capacity = _worker_prefix_from_csv(by_row, plan.get('concurrency'))
    return dict(planned=len(trace), population=len(trace), started=True,
                recovered=True, salvaged=False,
                gate='measured arm retained a failed or incomplete request',
                granted=len(granted), actual_HTTP_started=None,
                complete_success=successes, failures=len(granted) - successes,
                undispatched=len(undispatched), terminal_counts=dict(terminals),
                status_code_counts=dict(status_codes),
                workers_with_granted=workers, k_max_capacity=k_max_capacity,
                trace_index_upper_bound_not_population=True,
                recovered_http_inflight=_recovered_inflight(by_row),
                **_trace_bounds(trace),
                note='recovered from the frozen CSV after the measured HTTP gate; these '
                     'statistics are recovered accounting, not a valid measured population '
                     'for the registered reductions, and never feed pair_receipts()')


def _metrics(out, plan, phase, folder, by_i, by_row, position_by_id, measured, raw_judge,
             retained=None):
    trace = [json.loads(line) for line in Path(phase['trace_path']).read_bytes().splitlines() if line]
    A.require(len(trace) == phase['count'] == len(by_i), 'trace count differs')
    if not (folder / 'requests.csv').exists():
        A.require(not folder.exists() or not any(folder.iterdir()), 'missing CSV after phase activity')
        # fix4: an unstarted phase has zero observed failures and a planned-unrun
        # population; len(trace) is the phase population, not a failure count.
        return dict(planned=len(trace), population=len(trace), started=False, granted=0,
                    complete_success=0, failures=0, planned_unrun=len(trace),
                    terminal_counts={}, **_trace_bounds(trace)), None
    control, runner, successes = _raw_conservation(out, plan, phase, folder, by_i, by_row,
                                                   raw_judge, measured)
    if retained is not None:
        # fix3: the full verified identity set is retained the moment raw
        # conservation closes, so the source/native audits can run even when a
        # later measured gate raises.
        retained.update(rows=dict(by_row), complete=True)
    worker_count = plan['concurrency']
    terminals = Counter(row['terminal_class'] for row in by_row.values())
    granted = [row for row in by_row.values() if row['dispatch_granted'] == 'true']
    undispatched = [row for row in by_row.values() if row['dispatch_granted'] == 'false']
    A.require(all(row['terminal_class'] == 'not_dispatched' for row in undispatched),
              'undispatched identity has a terminal')
    A.require(control['granted'] == len(granted) and control['terminal_count'] == len(granted),
              'control granted/terminal mismatch')
    successes_count = terminals.get('success', 0)
    report = dict(planned=len(trace), population=len(trace), granted=len(granted),
                  actual_HTTP_started=len(successes),
                  complete_success=successes_count, failures=len(granted) - successes_count,
                  undispatched=len(undispatched), terminal_counts=dict(terminals),
                  started=True, control=dict(outcome=control['outcome'],
                                             drain_timed_out=control['drain_timed_out'],
                                             child_returncode=runner['child_returncode']),
                  **_trace_bounds(trace))
    if not measured:
        A.require(len(granted) == len(trace) and len(undispatched) == 0,
                  'source/warmup phase did not dispatch every frozen record')
        A.require(successes_count == len(granted), 'source/warmup request failed')
        return report, dict(trace=trace, by_i=by_i, by_row=by_row, successes=successes)
    if successes_count != len(granted):
        # fix3: this and only this measured gate raises MeasuredGateError with
        # recovered capacity accounting; every other gate still fails closed.
        raise MeasuredGateError('measured arm retained a failed or incomplete request',
                                _measured_failure_capacity(plan, phase, by_row, trace))
    A.require(len(granted) > 0, 'measured arm dispatched nothing')
    # Worker shard membership and per-worker prefix.
    last_by_worker = {}
    seen_gap = set()
    for position, ident in position_by_id.items():
        row = by_row[ident]
        worker = int(row.get('worker_index') or 0)
        A.require(worker == position % worker_count + 1, 'worker_index is not the frozen modulo shard')
        if row['dispatch_granted'] == 'true':
            A.require(worker not in seen_gap, 'granted record follows an undispatched record of the same worker')
            last_by_worker[worker] = position
        else:
            seen_gap.add(worker)
    A.require(len(last_by_worker) == worker_count,
              'not every registered worker received a request: ' + repr(sorted(last_by_worker)))
    k_max = min(last + 1 for last in last_by_worker.values())
    A.require(k_max >= 1, 'empty measured prefix')
    epoch = min(A.wall_ns(row['scheduled_at']) for row in by_row.values())
    overshoot = max(A.wall_ns(row['dispatch_granted_at']) - epoch for row in granted) - phase['send_window_seconds'] * 10**9
    A.require(overshoot <= SEND_WINDOW_GRACE_NS, 'dispatch exceeded the send window beyond the frozen grace')
    cohort, ttft, new_window, intervals = [], [], [], []
    for position, ident in position_by_id.items():
        row, original = by_row[ident], by_i[ident]
        kind = original['kind']
        A.require(kind in ('novel', 'semantic_rewrite'), 'unknown frozen cohort kind')
        if row['dispatch_granted'] != 'true':
            A.require(position >= k_max, 'measured prefix contains an undispatched record')
            continue
        start, finish = A.wall_ns(row['http_started_at']), A.wall_ns(row['terminal_at'])
        A.require(finish >= start, 'negative HTTP duration')
        intervals.append((start, finish))
        if position >= k_max:
            continue
        cohort.append('NEW' if kind == 'novel' else 'REPEAT')
        units = int(row['completion_tokens'])
        first, last = int(row['first_content_elapsed_ns']), int(row['last_content_elapsed_ns'])
        ttft.append(first / 1e6)
        if kind == 'novel':
            A.require(row['client_tpot_state'] == 'valid' and units >= 2 and last >= first,
                      'NEW generation window invalid')
            new_window.append((last - first) / 1e6 / (units - 1))
    A.require(len(intervals) == len(granted), 'HTTP interval count differs from grants')
    A.require(len(cohort) == k_max, 'measured prefix arrays do not close')
    equal_k, counts = 0, Counter()
    for k, category in enumerate(cohort, 1):
        counts[category] += 1
        if counts['REPEAT'] == counts['NEW']:
            equal_k = k
    A.require(equal_k >= 2 and equal_k % 2 == 0, 'no equal REPEAT/NEW measured prefix')
    A.require(equal_k >= MIN_TOTAL[plan['stage']],
              'measured population below the registered sample floor: ' + str(equal_k))
    equal_counts = Counter(cohort[:equal_k])
    A.require(equal_counts['NEW'] >= MIN_NEW[plan['stage']],
              'NEW population below the registered floor')
    observation_start = min(left for left, _ in intervals)
    observation_end = max(right for _, right in intervals)
    distribution = A.inflight_distribution(intervals, observation_start, observation_end)
    A.require(distribution['peak'] <= worker_count and distribution['peak'] <= MAX_INFLIGHT,
              'actual HTTP in-flight exceeds the registered worker/client-concurrency limit')
    A.require(distribution['peak'] >= 1, 'no actual HTTP in-flight observed')
    A.require(0 < (observation_end - observation_start) / 1e9 <= plan['formal_seconds'] + plan['drain_seconds'] + 2,
              'HTTP observation window outside the registered window plus drain')
    report.update(
        worker_shards=True, worker_count=worker_count, k_max=k_max, k_measured=equal_k,
        cohort_counts=dict(equal_counts), cohort_sha256=hashlib.sha256(_canon(cohort[:equal_k])).hexdigest(),
        ttft_ms=[round(value, 6) for value in ttft[:equal_k]],
        new_window_ms_per_work_unit=[round(value, 9) for value in new_window[:equal_k // 2]],
        actual_http=dict(source='actual-http-request-intervals', max=distribution['peak'],
                         p50=distribution['p50'], p95=distribution['p95'], p99=distribution['p99'],
                         mean=distribution['mean'], interval_count=len(intervals),
                         observation_seconds=(observation_end - observation_start) / 1e9,
                         distribution=[{'inflight': level, 'seconds': seconds / 1e9}
                                       for level, seconds in distribution['duration_ns_by_inflight'].items()],
                         intervals_sha256=hashlib.sha256(_canon(
                             [[left, right] for left, right in intervals])).hexdigest()),
        send_window_seconds=phase['send_window_seconds'],
        dispatch_overshoot_ms=overshoot / 1e6,
        ttft_p99_ms=_p99(ttft[:equal_k]),
        new_p99_ms_per_work_unit=_p99(new_window),
        unique_for_all_cohorts=len(cohort[:equal_k]) == equal_k)
    return report, dict(trace=trace, by_i=by_i, by_row=by_row, successes=successes)


def _salvage_capacity(plan, phase, folder):
    """Best-effort capacity accounting that never raises.

    When an audit gate fails mid-phase, this preserves the observed success and
    failure statistics (granted, undispatched, terminal and status-code counts)
    so operators can size capacity, while clearly marking the population as
    salvaged: it is not a valid measured population for the registered
    reductions and never feeds pair_receipts(). The k_max_capacity value is a
    trace index upper bound, explicitly NOT a population and NOT an in-flight
    capacity proof; a CSV-timestamp in-flight distribution is attached as
    recovered (non-salvage) evidence where computable.
    """
    report = dict(planned=phase.get('count', 0), started=False, granted=0,
                  complete_success=0, failures=0, undispatched=0,
                  terminal_counts={}, status_code_counts={},
                  workers_with_granted=[], k_max_capacity=None,
                  trace_index_upper_bound_not_population=True,
                  salvaged=True,
                  salvage_note='an audit gate failed for this phase; these statistics are '
                               'salvage accounting only and not a valid measured population '
                               'for the registered reductions')
    salvage_errors = []
    try:
        trace = [json.loads(line) for line in Path(phase['trace_path']).read_bytes().splitlines() if line]
        report['planned'] = len(trace)
        report['population'] = len(trace)
        report.update(_trace_bounds(trace))
        csv_path = folder / 'requests.csv'
        if not csv_path.exists():
            return report
        report['started'] = True
        by_row = {}
        for row in _phase_rows(folder):
            try:
                by_row[int(row['trace_index'])] = row
            except (KeyError, TypeError, ValueError):
                salvage_errors.append('unparsable CSV row identity')
        granted = [row for row in by_row.values() if row.get('dispatch_granted') == 'true']
        undispatched = [row for row in by_row.values() if row.get('dispatch_granted') == 'false']
        terminals = Counter(row.get('terminal_class') for row in by_row.values())
        successes = terminals.get('success', 0)
        status_codes = Counter(row.get('status_code') for row in by_row.values()
                               if row.get('status_code'))
        workers, k_max_capacity = _worker_prefix_from_csv(by_row, plan.get('concurrency'))
        report.update(
            granted=len(granted), undispatched=len(undispatched),
            complete_success=successes, failures=len(granted) - successes,
            terminal_counts=dict(terminals), status_code_counts=dict(status_codes),
            workers_with_granted=workers, k_max_capacity=k_max_capacity,
            recovered_http_inflight=_recovered_inflight(by_row))
    except Exception as exc:  # salvage accounting must never mask its gate error
        salvage_errors.append('salvage incomplete: ' + repr(exc))
    if salvage_errors:
        report['salvage_errors'] = salvage_errors
    return report


def audit_batch(out, judge_root=None):
    started = time.monotonic_ns()
    out = Path(out).resolve()
    plan = _read(out / 'frozen-plan.json')
    result = dict(schema='closed_loop_independent_audit_v3', run_id=plan.get('run_id'),
                  arm=plan.get('arm'), concurrency=plan.get('concurrency'),
                  formal_seconds=plan.get('formal_seconds'), stage=plan.get('stage'),
                  round=plan.get('round'), rng_seed=plan.get('rng_seed'),
                  auditor_sha256=A.sha(Path(__file__)), plan_sha256=A.sha(out / 'frozen-plan.json'),
                  frozen_deps=dict(
                      schema='closed_loop_frozen_deps_v1',
                      loaded_from=str(DEPS),
                      modules={name: dict(path=str(DEPS / (name + '.py')),
                                          sha256=DEPS_BINDING[name]['sha256'],
                                          loaded_file=str(Path(_DEPS_MODULES[name].__file__).resolve()))
                               for name in DEPS_NAMES}),
                  receipt_compat=('v1/v2 receipts are never rewritten by this v3 build; v3 changes '
                                  'only future audits: HTTP-failed measured phases keep the full '
                                  'retained identity set so source/native audits run independently, '
                                  'population and ID bounds are reported separately, and all '
                                  'dependencies load from the cl9 frozen snapshot'),
                  errors=[], phases={}, source_input_coverage={}, experiment_valid=False,
                  dual_metric_pass=None, created_unix_ns=time.time_ns())
    try:
        A.require(plan['schema'] == 'closed_loop_batch_v1' and plan['arm'] in ('D', 'O'),
                  'wrong closed-loop plan schema/arm')
        A.require(type(plan['concurrency']) is int and 1 <= plan['concurrency'] <= MAX_INFLIGHT,
                  'concurrency outside 1..300')
        A.require(plan['load_model'] == 'closed_loop_client_workers' and plan['worker_shards'] is True,
                  'plan is not the frozen closed-loop load model')
        A.require(plan['scenario'] == 'half-repeat-half-new' and plan['repeat_fraction'] == 0.5,
                  'plan cohort is not the frozen 50/50 scenario')
        A.require(plan['stage'] in ('screen', 'formal') and plan['formal_seconds'] in (60, 600),
                  'unregistered stage/seconds')
        A.require(plan['max_tokens'] == 512 and plan['request_timeout_seconds'] == 30 and
                  plan['drain_seconds'] == 30, 'frozen output/deadline/drain changed')
        master = Path(plan['master_root'])
        A.require(master.is_absolute(), 'absolute experiment root required')
        A.require(A.sha(master / 'protocol.json') == plan['protocol_sha256'], 'frozen protocol changed')
        protocol = _read(master / 'protocol.json')
        A.require(protocol.get('ordinary_performance_entry_enabled') is False,
                  'ordinary entry unexpectedly open')
        A.require(protocol['source_manifest_sha256'] == A.sha(master / 'source-manifest.json'),
                  'frozen source manifest changed')
        manifest = _read(master / 'source-manifest.json')
        identity = _read(master / 'controller-identity-v1.json')
        A.require(identity['source_manifest_sha256'] == A.sha(master / 'source-manifest.json'),
                  'controller identity binding differs')
        for name, digest in identity['files'].items():
            A.require(A.sha(name) == digest, 'controller source drift: ' + name)
        A.require(set(identity['files']) <= {row['path'] for row in manifest['sources']},
                  'controller identity is not covered by the source manifest')
        for row in manifest['sources']:
            A.require(A.sha(row['path']) == row['sha256'], 'source drift: ' + row['path'])
        A.require(all(A.sha(item['path']) == item['sha256'] for item in plan['assets'].values()),
                  'frozen binary/model identity drift')
        package = _read(plan['candidate_package']['path'])
        A.require(A.sha(plan['candidate_package']['path']) == plan['candidate_package']['sha256'],
                  'candidate package changed')
        A.require(package['binary']['path'] == plan['assets']['gateway_binary']['path'] and
                  package['binary']['sha256'] == plan['assets']['gateway_binary']['sha256'] and
                  package['binary']['bytes'] == plan['assets']['gateway_binary']['bytes'],
                  'candidate binary binding differs')
        A.require(package['loadgen_binary'] == plan['assets']['loadgen_binary'],
                  'candidate loadgen binding differs')
        for item in package.get('overlay_files', []):
            A.require(A.sha(item['path']) == item['sha256'], 'candidate overlay changed')
        window_path = Path(plan['window']['path'])
        A.require(A.sha(window_path) == plan['window']['sha256'], 'admitted window changed')
        resource_path = Path(plan['resource_model']['path'])
        A.require(A.sha(resource_path) == plan['resource_model']['sha256'], 'resource model changed')
        workload_path = Path(plan['workload_manifest'])
        A.require(A.sha(workload_path) == plan['workload_manifest_sha256'], 'workload manifest changed')
        workload = _read(workload_path)
        A.require(workload['concurrency'] == plan['concurrency'] and
                  workload['formal_seconds'] == plan['formal_seconds'] and
                  workload['seed'] == plan['input_seed'], 'workload scope differs from the plan')
        for item in workload['files'].values():
            A.require(A.sha(item['path']) == item['sha256'], 'input file drift: ' + item['path'])
        result['input_identity'] = dict(
            workload_manifest_sha256=A.sha(workload_path), input_seed=workload['seed'],
            formal_cap=workload['formal_cap'], cohort=workload['cohort'],
            trace_sha256=workload['files']['formal-trace.jsonl']['sha256'],
            source_trace_sha256=workload['files']['source-trace.jsonl']['sha256'],
            warmup_trace_sha256=workload['files']['warmup-trace.jsonl']['sha256'])
    except (ValueError, KeyError, TypeError, OSError) as exc:
        result['errors'].append(dict(gate='frozen_identity', reason=str(exc)))
    judge_root = judge_root or plan.get('judge_root')
    raw_judge = native_judge = None
    all_rows = {}
    try:
        A.require(judge_root is not None, 'explicit frozen judge root required')
        judge_dir = Path(judge_root).resolve()
        # Frozen judges: the bytes at the registered judge root must equal the
        # cl9 snapshot; the modules actually used ARE the snapshot modules
        # (loaded and hash-checked at import time, never via repo sys.path).
        for name in ('audit_formal_raw', 'audit_native_sources'):
            frozen = judge_dir / (name + '.py')
            A.require(frozen.exists() and A.sha(frozen) == DEPS_BINDING[name]['sha256'],
                      'frozen judge at the registered judge root differs from the cl9 snapshot: ' + name)
        raw_judge, native_judge = _DEPS_MODULES['audit_formal_raw'], _DEPS_MODULES['audit_native_sources']
        result['judge_binding'] = dict(
            judge_root=str(judge_dir),
            raw_judge=dict(path=str(DEPS / 'audit_formal_raw.py'),
                           sha256=DEPS_BINDING['audit_formal_raw']['sha256'],
                           source_binding=DEPS_BINDING['audit_formal_raw'].get('source_path'),
                           loaded_file=str(Path(raw_judge.__file__).resolve())),
            native_judge=dict(path=str(DEPS / 'audit_native_sources.py'),
                              sha256=DEPS_BINDING['audit_native_sources']['sha256'],
                              source_binding=DEPS_BINDING['audit_native_sources'].get('source_path'),
                              loaded_file=str(Path(native_judge.__file__).resolve())))
        seen_ids = set()
        position_by_id = {}
        for phase in plan['phases']:
            folder = out / phase['name']
            retained = {}
            try:
                trace = [json.loads(line) for line in Path(phase['trace_path']).read_bytes().splitlines() if line]
                A.require(A.digest(Path(phase['trace_path']).read_bytes()) == phase['trace_sha256'],
                          'trace hash changed')
                by_i = {int(item['i']): item for item in trace}
                A.require(len(by_i) == len(trace) == phase['count'] and not seen_ids.intersection(by_i),
                          'planned identity/count overlap')
                seen_ids.update(by_i)
                position_by_id = {position: int(item['i']) for position, item in enumerate(trace)}
                measured = phase['name'] == 'measured'
                A.require(phase['dispatch'] == ('worker_shards' if measured else 'fifo'),
                          'phase dispatch differs')
                if measured:
                    A.require(phase['send_window_seconds'] == plan['formal_seconds'] and
                              phase['concurrency'] == plan['concurrency'], 'measured window differs')
                else:
                    A.require(phase['send_window_seconds'] is None, 'setup phase has a send window')
                if not (folder / 'requests.csv').exists():
                    report = dict(planned=len(trace), population=len(trace), started=False, granted=0,
                                  complete_success=0, failures=0, planned_unrun=len(trace),
                                  terminal_counts={}, **_trace_bounds(trace))
                    result['source_input_coverage'][phase['name']] = 'complete'
                else:
                    by_row = {int(row['trace_index']): row for row in _phase_rows(folder)}
                    A.require(len(by_row) == len(trace) and set(by_row) == set(by_i),
                              'CSV does not preserve every planned identity')
                    command = _read(folder / 'client-command.json')['argv']
                    A.require(command.count('-url') == 1, 'client target argument ambiguous')
                    target = command[command.index('-url') + 1]
                    A.require(plan['targets'] == [target], 'actual client target differs')
                    A.require(command.count('-rps') == 1 and command[command.index('-rps') + 1] == '0',
                              'client was not closed loop')
                    if measured:
                        A.require('-trace-worker-shards' in command and '-trace-send-for' in command,
                                  'measured client lacks the frozen shard send window')
                        A.require(command[command.index('-trace-send-for') + 1] ==
                                  str(plan['formal_seconds']) + 's', 'send window argument differs')
                    report, evidence = _metrics(out, plan, phase, folder, by_i, by_row,
                                                position_by_id, measured, raw_judge,
                                                retained=retained)
                    if evidence:
                        all_rows.update({(phase['name'], ident): row for ident, row in by_row.items()})
                    result['source_input_coverage'][phase['name']] = 'complete'
                result['phases'][phase['name']] = report
            except MeasuredGateError as exc:
                # fix3: keep the full recovered capacity accounting AND merge the
                # retained verified rows into all_rows so the source/native audits
                # below still run independently. Identity gates are NOT relaxed:
                # the rows were already conserved against the raw/index/control
                # evidence by _raw_conservation before this gate could fire.
                result['errors'].append(dict(gate='measured_http_failure', phase=phase['name'],
                                             reason=str(exc)))
                result['phases'][phase['name']] = exc.capacity_report
                result['source_input_coverage'][phase['name']] = \
                    'complete' if retained.get('complete') else 'incomplete'
                if retained.get('complete'):
                    all_rows.update({(phase['name'], ident): row
                                     for ident, row in retained['rows'].items()})
            except (ValueError, KeyError, TypeError, OSError, UnicodeError, AssertionError) as exc:
                result['errors'].append(dict(gate='raw_or_control', phase=phase['name'], reason=str(exc)))
                result['phases'][phase['name']] = _salvage_capacity(plan, phase, folder)
                result['source_input_coverage'][phase['name']] = 'incomplete'
        A.require(len(seen_ids) == plan['business_chat_cap'], 'planned denominator does not close')
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, AssertionError) as exc:
        result['errors'].append(dict(gate='raw_or_control', reason=str(exc)))
    try:
        if raw_judge is not None:
            result['source_ledger'] = A.audit_source_ledger(out, plan, all_rows)
            if plan['arm'] == 'O':
                result['native_sources'] = A.audit_native_successes(out, plan, all_rows, native_judge)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, AssertionError) as exc:
        result['errors'].append(dict(gate='source_ledger', reason=str(exc)))
    try:
        runtime = _read(out / 'runtime-receipt.json')
        required = ('source_hashes_stable', 'asset_hashes_stable', 'all_original_instances_exited',
                    'unforced', 'resources_valid')
        A.require(all(runtime.get(gate) is True for gate in required),
                  'runtime gates not proven: ' + repr([gate for gate in required
                                                       if runtime.get(gate) is not True]))
        result['runtime_receipt_sha256'] = A.sha(out / 'runtime-receipt.json')
        result['runtime_gates'] = {key: runtime[key] for key in required}
    except (ValueError, KeyError, TypeError, OSError) as exc:
        result['errors'].append(dict(gate='runtime', reason=str(exc)))
    try:
        A.require(A.sha(out / 'frozen-plan.json') == result['plan_sha256'], 'frozen plan mutated during audit')
    except (ValueError, OSError, AssertionError) as exc:
        result['errors'].append(dict(gate='frozen_plan_mutated', reason=str(exc)))
    measured = result['phases'].get('measured', {})
    # fix4: keep business_chat_cap as the total registered population; report the
    # measured population (actual trace length) and the ID bounds separately.
    result['business_chat_cap'] = plan['business_chat_cap']
    result['planned'] = plan['business_chat_cap']
    result['measured_population'] = measured.get('population', measured.get('planned'))
    result['trace_id_min'] = measured.get('trace_id_min')
    result['trace_id_max_inclusive'] = measured.get('trace_id_max_inclusive')
    result['trace_id_exclusive_upper'] = measured.get('trace_id_exclusive_upper')
    def _population(rep):
        if not isinstance(rep, dict):
            return None
        return rep['population'] if 'population' in rep else rep.get('planned')
    result['population_table'] = dict(
        business_chat_cap_total_registered_population=plan['business_chat_cap'],
        note='population is the per-phase trace length; IDs may be sparse and non-zero-based; '
             'trace_id_exclusive_upper is one past the largest included ID and is not a count',
        phases={name: dict(role='measured' if name == 'measured' else 'source_or_warmup',
                           population=_population(rep))
                for name, rep in result['phases'].items()})
    result['complete_success'] = measured.get('complete_success', 0)
    # Separate the verdict dimensions: evidence validity, capacity and metrics.
    result['evidence'] = dict(
        schema='closed_loop_evidence_validity_v1',
        frozen_identity=not any(e['gate'] == 'frozen_identity' for e in result['errors']),
        raw_or_control=not any(e['gate'] == 'raw_or_control' for e in result['errors']),
        measured_http_conservation=not any(e['gate'] == 'measured_http_failure' for e in result['errors']),
        source_ledger=not any(e['gate'] == 'source_ledger' for e in result['errors']),
        runtime=not any(e['gate'] == 'runtime' for e in result['errors']),
        frozen_plan_stable=not any(e['gate'] == 'frozen_plan_mutated' for e in result['errors']),
        all_gates_clean=not result['errors'])
    result['capacity'] = dict(
        schema='closed_loop_capacity_result_v1', planned=result['planned'],
        measured_population=result['measured_population'],
        source_input_coverage=dict(result['source_input_coverage']),
        granted=measured.get('granted', 0), complete_success=measured.get('complete_success', 0),
        failures=measured.get('failures', 0), undispatched=measured.get('undispatched', 0),
        terminal_counts=measured.get('terminal_counts', {}),
        status_code_counts=measured.get('status_code_counts', {}),
        k_max_capacity=measured.get('k_max_capacity'),
        trace_index_upper_bound_not_population=measured.get(
            'trace_index_upper_bound_not_population',
            'k_max_capacity absent: no per-worker granted prefix was recoverable'),
        recovered=bool(measured.get('recovered')), salvaged=bool(measured.get('salvaged')),
        computed=bool(measured.get('started')))
    computed = not result['errors'] and measured.get('k_measured') is not None
    result['metrics'] = dict(
        schema='closed_loop_metrics_v1', computed=computed,
        k_measured=measured.get('k_measured'),
        ttft_p99_ms=measured.get('ttft_p99_ms'),
        new_p99_ms_per_work_unit=measured.get('new_p99_ms_per_work_unit'),
        cohort_counts=measured.get('cohort_counts'),
        semantics='computed only means the registered reductions were calculated; evidence '
                  'validity and capacity remain separate verdict dimensions',
        note=None if computed else 'salvaged, recovered or incomplete evidence: registered '
                                   'reductions not computed')
    result['experiment_valid'] = not result['errors'] and 'measured' in result['phases']
    result['audit_wall_ns'] = time.monotonic_ns() - started
    result['interpretation'] = ('Mock work units only. A per-arm receipt is not a paired verdict; '
                                'pair_receipts() applies the registered TTFT 50 percent and NEW 30 percent gates.')
    return result


def pair_receipts(direct, optimized, stage=None):
    """Apply the preregistered paired gates to two valid per-arm receipts."""
    errors = []
    if not isinstance(direct, dict) or not isinstance(optimized, dict):
        return dict(status='INVALID', errors=['receipt must be an object'])
    for name, receipt in (('D', direct), ('O', optimized)):
        if receipt.get('experiment_valid') is not True or receipt.get('errors'):
            errors.append(name + ' arm evidence invalid: ' + repr(receipt.get('errors')))
    common = ('run_id_input', 'concurrency', 'stage', 'round', 'formal_seconds', 'input_identity')
    for key in ('concurrency', 'stage', 'round', 'formal_seconds'):
        if direct.get(key) != optimized.get(key):
            errors.append('paired ' + key + ' differs')
    if direct.get('input_identity') != optimized.get('input_identity'):
        errors.append('paired input identity differs')
    if errors:
        return dict(status='INVALID', errors=errors)
    stage = stage or direct['stage']
    k = min(direct['phases']['measured']['k_measured'], optimized['phases']['measured']['k_measured'])
    d_rows = direct['phases']['measured']
    o_rows = optimized['phases']['measured']
    cohort = None
    for receipt in (direct, optimized):
        if receipt['phases']['measured']['worker_count'] != direct['concurrency']:
            return dict(status='INVALID', errors=['worker count differs from concurrency'])
    d_ttft, o_ttft = d_rows['ttft_ms'][:k], o_rows['ttft_ms'][:k]
    d_new = d_rows['new_window_ms_per_work_unit'][:k // 2]
    o_new = o_rows['new_window_ms_per_work_unit'][:k // 2]
    if len(d_ttft) != k or len(o_ttft) != k:
        return dict(status='INVALID', errors=['measured prefix shorter than the common length'])
    if len(d_new) != k // 2 or len(o_new) != k // 2:
        return dict(status='INVALID', errors=['NEW array does not match the equal cohort prefix'])
    if k < MIN_TOTAL[stage] or k // 2 < MIN_NEW[stage]:
        return dict(status='INSUFFICIENT', errors=['common measured population below the sample floor'])
    ttft_d, ttft_o = _p99(d_ttft), _p99(o_ttft)
    new_d, new_o = _p99(d_new), _p99(o_new)
    ttft_reduction = _reduce(ttft_o, ttft_d)
    new_reduction = _reduce(new_o, new_d)
    passed = (ttft_reduction is not None and ttft_reduction >= 0.5 and
              new_reduction is not None and new_reduction >= 0.3)
    return dict(status='PASS' if passed else 'FAIL', concurrency=direct['concurrency'],
                stage=stage, round=direct['round'], common_prefix=k,
                ttft_p99_ms=dict(D=ttft_d, O=ttft_o), ttft_p99_reduction=ttft_reduction,
                new_p99_ms_per_work_unit=dict(D=new_d, O=new_o),
                new_p99_reduction=new_reduction,
                actual_http_max=dict(D=d_rows['actual_http']['max'], O=o_rows['actual_http']['max']),
                thresholds=dict(ttft_p99_reduction=0.5, new_p99_reduction=0.3),
                new_unit='mock-work-unit', coverage='all granted requests in the common equal-cohort prefix')


def _load_receipt(path):
    review = _read(path)
    return review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    audit = commands.add_parser('audit')
    audit.add_argument('--batch', type=Path, required=True)
    audit.add_argument('--judge-root', type=Path, required=True)
    audit.add_argument('--out', type=Path, required=True)
    pair = commands.add_parser('pair')
    pair.add_argument('--direct', type=Path, required=True)
    pair.add_argument('--optimized', type=Path, required=True)
    pair.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'audit':
        result = audit_batch(args.batch, args.judge_root)
    else:
        result = pair_receipts(_load_receipt(args.direct), _load_receipt(args.optimized))
    if args.out.exists():
        raise SystemExit('output exists')
    args.out.write_bytes(_canon(result) + b'\n')
    print(json.dumps({key: result.get(key) for key in
                      ('status', 'run_id', 'concurrency', 'experiment_valid', 'errors')},
                     ensure_ascii=False))
    return 0 if result.get('experiment_valid') or result.get('status') == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
