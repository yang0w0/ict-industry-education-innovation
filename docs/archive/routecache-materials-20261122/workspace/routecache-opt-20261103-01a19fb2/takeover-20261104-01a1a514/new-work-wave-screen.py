"""Small offline falsification of completion-gated waves; no service or source reads."""
from collections import Counter, deque
from pathlib import Path
import csv
import hashlib
import heapq
import itertools
import json
import math
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MS = 1_000_000


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quantile(values, linear=False):
    values = sorted(values)
    if not values:
        return None
    if not linear:
        return values[math.ceil(len(values) * .99) - 1]
    x = .99 * (len(values) - 1)
    lo, hi = math.floor(x), math.ceil(x)
    return values[lo] + (values[hi] - values[lo]) * (x - lo)


def simulate(pop, C, policy, ideal_repeat):
    assert policy in ('immediate', 'drain_zero_wave')
    rows = [None] * len(pop)
    pending, events = deque(), []
    next_i = serial = whole_i = last = peak = waves = 0
    occupancy = Counter()

    def emit(at, index, step):
        nonlocal serial
        serial += 1
        heapq.heappush(events, (at, serial, index, step))

    def issue(at):
        nonlocal next_i
        while next_i < len(pop):
            index = next_i
            next_i += 1
            hit = ideal_repeat and pop[index]['cohort'] == 'REPEAT'
            rows[index] = {'start': at, 'entry': None, 'first': None,
                           'last': None, 'done': None, 'hit': hit}
            if hit:
                rows[index].update(first=at, last=at, done=at)
                continue
            pending.append(index)
            break

    def admit(at):
        nonlocal whole_i, peak, waves
        if policy == 'drain_zero_wave' and whole_i:
            return
        if pending:
            waves += 1
        while pending and whole_i < C:
            index = pending.popleft()
            whole_i += 1
            peak = max(peak, whole_i)
            queue = 0 if whole_i <= 16 else min(800, 30 * (whole_i - 16) + 15)
            rows[index]['entry'] = at
            emit(at + int((queue + 120) * MS), index, 0)

    for _ in range(min(C, len(pop))):
        issue(0)
    admit(0)
    processed = 0
    while events:
        at, _, index, step = heapq.heappop(events)
        processed += 1
        occupancy[whole_i] += at - last
        last = at
        row, N = rows[index], pop[index]['N']
        if step and (step % 8 == 0 or step == N):
            if row['first'] is None:
                row['first'] = at
            row['last'] = at
        if step == N:
            # Release only after ALL N work units and final body/DONE.
            row['done'] = at
            whole_i -= 1
            issue(at)
            admit(at)
        else:
            delay = int(8 * MS * min(4, 1 + .08 * max(0, whole_i - 6)))
            emit(at + delay, index, step + 1)
    assert next_i == len(pop) and not pending and whole_i == 0
    assert all(r is not None and r['done'] is not None for r in rows)
    groups = {}
    for cohort in ('ALL', 'NEW', 'REPEAT'):
        indices = [i for i, p in enumerate(pop) if cohort == 'ALL' or p['cohort'] == cohort]
        ttft = [(rows[i]['first'] - rows[i]['start']) / MS for i in indices]
        tpot = [(rows[i]['last'] - rows[i]['first']) / MS / (pop[i]['N'] - 1) for i in indices]
        wait = [0 if rows[i]['hit'] else (rows[i]['entry'] - rows[i]['start']) / MS for i in indices]
        groups[cohort] = {'n': len(indices), 'TTFT_P99_linear_ms': quantile(ttft, True),
                          'TPOT_mean_ms_per_Mock_unit': sum(tpot) / len(tpot) if tpot else None,
                          'TPOT_P99_nearest_ms_per_Mock_unit': quantile(tpot),
                          'gateway_wait_P99_linear_ms': quantile(wait, True)}
    return {'policy': policy, 'ideal_REPEAT_instant': ideal_repeat, 'C': C,
            'groups': groups, 'whole_work_peak': peak, 'dispatch_waves': waves,
            'whole_work_time_mean_over_finite_horizon': sum(k * v for k, v in occupancy.items()) / last,
            'finite_horizon_seconds': last / 1e9, 'complete_client_requests': len(pop),
            'finite_request_completion_rate': len(pop) / (last / 1e9),
            'backend_generated_units': sum(p['N'] for p, r in zip(pop, rows) if not r['hit']),
            'backend_generations': sum(not r['hit'] for r in rows),
            'events': processed, 'rows': rows}


def main():
    began = time.perf_counter()
    n_path = ROOT / 'mock-single-whole-cap-projection-v1.json'
    frozen = json.loads(n_path.read_text('utf-8'))
    label_path = ROOT / 'matrix-001/data/c008/labels.jsonl'
    with label_path.open(encoding='utf-8') as handle:
        labels = [json.loads(line) for line in itertools.islice(handle, 784)]
    assert len(labels) == len(frozen['population']['N_sequence']) == 784
    pop = []
    for (ordinal, N), label in zip(frozen['population']['N_sequence'], labels):
        assert ordinal == label['sequence_index']
        pop.append({'N': N, 'cohort': label['cohort']})
    assert Counter(p['cohort'] for p in pop) == {'NEW': 392, 'REPEAT': 392}
    fixture = [{'N': N, 'cohort': 'NEW'} for N in (20, 80, 20, 20)]
    check = simulate(fixture, 2, 'drain_zero_wave', False)
    assert check['rows'][0]['done'] / MS == 280
    assert check['rows'][1]['done'] / MS == 760
    assert check['rows'][2]['entry'] / MS == 760
    assert (check['rows'][2]['first'] - check['rows'][2]['start']) / MS == 664
    cases = [simulate(pop, 64, 'immediate', False),
             simulate(pop, 64, 'immediate', True),
             simulate(pop, 64, 'drain_zero_wave', True)]
    direct, _, wave = cases
    d, w = direct['groups'], wave['groups']
    improve = lambda a, b: (a - b) / a
    comparisons = {
        'TTFT_P99_reduction': improve(d['ALL']['TTFT_P99_linear_ms'], w['ALL']['TTFT_P99_linear_ms']),
        'all_TPOT_mean_reduction': improve(d['ALL']['TPOT_mean_ms_per_Mock_unit'], w['ALL']['TPOT_mean_ms_per_Mock_unit']),
        'NEW_window_P99_reduction': improve(d['NEW']['TPOT_P99_nearest_ms_per_Mock_unit'], w['NEW']['TPOT_P99_nearest_ms_per_Mock_unit']),
        'finite_completion_rate_ratio_wave_to_direct': wave['finite_request_completion_rate'] / direct['finite_request_completion_rate']}
    for case in cases:
        del case['rows']
    csv_path = ROOT / 'c64-first-body-attribution-001.csv'
    with csv_path.open(encoding='utf-8-sig', newline='') as handle:
        new = [r for r in csv.DictReader(handle) if r['cohort'] == 'NEW']
    flush = [float(r['upstream_body_to_flush_ms']) for r in new if r['upstream_body_to_flush_ms'] != '']
    assert len(new) == len(flush) == 991
    result = {'kind': 'offline_completion_gated_wave_falsification_not_load_or_score',
        'policy_difference': 'Fixed caps refill after each completion. This policy keeps the same high-water64, forbids refill while ANY admitted work exists, and releases pending requests only after actual full-wave completion. It alters the entire backend I(t), entry queue and subsequent dynamic decode; no work is released at first content.',
        'population': {'requests': 784, 'NEW': 392, 'REPEAT': 392, 'one_pass_no_loop': True,
                       'source_is_historical_C8_observed_N_not_C64_runtime': True},
        'assumptions': ['Jitter fixed15ms; short single-user prefill120ms; exact frozen curve from prior evidence, not a source/code change.',
            'Ideal instantaneous REPEAT is favorable side information for conditional screening only, never a production label router or claimed real cache hit rate.',
            'Whole work remains counted until final unit/DONE. ALL gateway wait, startup and drain retained. No output truncation, dropped requests or early resource release.',
            'Zero network/lookup/flush overhead. Observed per-request N frozen across schedules; legacy shared RNG would assign N differently in reality.',
            'Only one distinct completion-gated wave policy, one immediate direct and one ideal-hit immediate control; no fixed-cap or threshold sweep.'],
        'validation': {'fixture_C2_N20_80_20_20': 'first completion280ms; second760ms; third admitted760ms after480msGWwait; thirdTTFT664ms; complete lifecycle asserted',
                       'all_cases_closed': True, 'NEW_flush_rows': len(flush)},
        'cases': cases, 'comparisons_wave_to_conditional_direct': comparisons,
        'backpressure_evidence': {'population': 'all991 current C64 NEW',
            'upstream_first_body_to_downstream_flush_return_ms': {'mean': sum(flush) / len(flush), 'P99_nearest': quantile(flush), 'max': max(flush)},
            'scope': 'First content only. No same-event last-content arrival/flush pair and no full per-write blocking measurement; cannot infer full decode-window backpressure is zero or subtract physical decode/N from delivered window/(N-1).'},
        'decision': 'STOP this drain-zero wave hypothesis: even ideal cache/zero transport does not meet TTFT50% or NEWwindow30%. No native load or production implementation justified by this screen. Does not reject every feedback/adaptive schedule.',
        'elapsed_seconds': time.perf_counter() - began,
        'source_sha256': {str(p.relative_to(ROOT)): sha(p) for p in (n_path, label_path, csv_path, Path(__file__))}}
    assert result['elapsed_seconds'] < 5
    assert sum(c['events'] for c in cases) < 150000
    out = HERE / 'new-work-wave-screen.json'
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'comparisons': comparisons, 'cases': cases,
                      'backpressure_evidence': result['backpressure_evidence'],
                      'elapsed_seconds': result['elapsed_seconds']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
