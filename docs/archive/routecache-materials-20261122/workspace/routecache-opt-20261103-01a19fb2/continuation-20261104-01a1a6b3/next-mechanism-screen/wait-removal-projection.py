"""One bounded fixed-trajectory subtraction; no load or policy simulation."""
from pathlib import Path
import collections
import datetime as dt
import hashlib
import json
import math

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / 'b24-group-analysis'
INPUT = DATA / 'requests.jsonl'
SUMMARY = DATA / 'summary.json'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
hashes = {str(path): sha(path) for path in (INPUT, SUMMARY)}
rows = [json.loads(line) for line in INPUT.read_text('utf-8').splitlines() if line.strip()]
summary = json.loads(SUMMARY.read_text('utf-8'))
head = summary['headline_metrics_original_paired_helper_unchanged']
assert len(rows) == len({row['request_id'] for row in rows}) == head['gateway']['issued']

def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0

def linear99(values):
    values = sorted(values)
    if not values:
        return None
    position = (len(values)-1)*.99
    lower = math.floor(position)
    return values[lower] + (position-lower)*(values[min(lower+1, len(values)-1)]-values[lower])

def nearest99(values):
    values = sorted(values)
    return values[math.ceil(.99*len(values))-1] if values else None

def group(selected):
    known = [row for row in selected if number(row.get('native_ttft_ms')) and number(row.get('dispatch_wait_ns'))]
    before = [row['native_ttft_ms'] for row in known]
    projected = [max(0., row['native_ttft_ms']-row['dispatch_wait_ns']/1e6) for row in known]
    complete = len(known) == len(selected) and bool(selected)
    return {'n': len(selected), 'known_TTFT': sum(number(row.get('native_ttft_ms')) for row in selected),
            'known_wait': sum(number(row.get('dispatch_wait_ns')) for row in selected),
            'paired_known': len(known), 'population_complete': complete,
            'unknown_TTFT_or_wait': len(selected)-len(known),
            'original_TTFT_P99_nearest_rank_ms': nearest99(before) if complete else None,
            'projected_TTFT_P99_nearest_rank_ms': nearest99(projected) if complete else None,
            'mathematical_clipping_count': sum(row['native_ttft_ms'] < row['dispatch_wait_ns']/1e6 for row in known)}

overall = group(rows)
complete = overall['population_complete']
original_p99 = linear99([row['native_ttft_ms'] for row in rows]) if complete else None
projected_p99 = linear99([max(0., row['native_ttft_ms']-row['dispatch_wait_ns']/1e6) for row in rows]) if complete else None
assert original_p99 is None or math.isclose(original_p99, head['gateway']['TTFT_P99_ms'], rel_tol=0, abs_tol=1e-9)
direct = head['direct']['TTFT_P99_ms']
projected_reduction = (direct-projected_p99)/direct if complete else None
target = direct*.5
groups = {}
for kind, key in [('cohort_path', lambda row: row['cohort_path']),
                  ('actual_Stage1', lambda row: row['group_stage1']),
                  ('cohort_path_cross_actual_Stage1', lambda row: row['cohort_path']+' | '+row['group_stage1'])]:
    buckets = collections.defaultdict(list)
    for row in rows:
        buckets[key(row)].append(row)
    groups[kind] = {name: group(selected) for name, selected in sorted(buckets.items())}
new = [row['native_delivery_tpot_ms_per_Mock_unit'] for row in rows if row['cohort'] == 'NEW']
assert all(number(value) for value in new) and math.isclose(nearest99(new), head['gateway']['NEW_window_P99_ms'], rel_tol=0, abs_tol=1e-12)
new_d, new_o = head['direct']['NEW_window_P99_ms'], head['gateway']['NEW_window_P99_ms']
new_reduction = (new_d-new_o)/new_d
result = {
    'schema': 'B24_all_dispatch_wait_removal_fixed_trajectory_projection_v1',
    'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
    'scope': 'Only the complete1990 B24 b2 business requests; same fresh D1534 control. No deletion, equalization, reordering or new requests.',
    'formula': 'projected_native_TTFT_ms=max(0, observed_native_TTFT_ms-observed_dispatch_wait_ns/1e6)',
    'primary_quantile': 'Linear interpolation at h=(n-1)*0.99; original recomputation agrees with the unchanged native headline P99 within1e-9ms.',
    'group_quantile': 'Nearest rank: sorted[ceil(n*0.99)-1]; only complete groups receive projected P99, missing measurements remain unknown.',
    'overall': overall,
    'TTFT_primary_ms': {
        'D_original_P99': direct, 'O_original_native_P99': head['gateway']['TTFT_P99_ms'],
        'O_original_linear_recomputation': original_p99, 'O_projected_linear_P99': projected_p99,
        'P99_decrease_from_observed_O_ms': original_p99-projected_p99 if complete else None,
        'P99_decrease_fraction_of_observed_O': (original_p99-projected_p99)/original_p99 if complete else None,
        'projected_improvement_vs_fresh_D': projected_reduction,
        'required_improvement': .5, 'target_O_P99': target,
        'projected_P99_above_target_ms': projected_p99-target if complete else None,
        'improvement_shortfall_percentage_points': (.5-projected_reduction)*100 if complete else None,
        'projection_passes_TTFT_target': projected_reduction >= .5 if complete else None},
    'NEW_window_unchanged': {
        'unit': 'ms/Mock output work unit; no real-model token claim', 'population': len(new),
        'D_P99': new_d, 'O_original_and_projected_P99': new_o,
        'improvement_vs_D': new_reduction, 'required_improvement': .3,
        'target_O_P99': new_d*.7, 'O_P99_above_target': new_o-new_d*.7,
        'improvement_shortfall_percentage_points': (.3-new_reduction)*100,
        'projection_passes_NEW_target': new_reduction >= .3},
    'observed_groups_nearest_rank': groups,
    'invariants': ['All request identities, populations and recorded backend trajectories remain fixed.',
                   'Observed all-request delivery TPOT, throughput, errors, cancellation, safety and resources are not modified or newly measured.',
                   'NEW generation-window P99 is the original observed value; dispatch wait is not subtracted from generation.'],
    'interpretation': 'Under this explicit fixed-other-trajectories subtraction model, removing all measured dispatch wait still cannot satisfy TTFT50% or NEW30%. Merely eliminating this recorded waiting component has insufficient demonstrated score space to justify another native trial without a new mechanism premise.',
    'limitations': ['This is an optimistic algebraic projection, not a feasible policy, measured strategy benefit or prediction of changed backend/closed-loop dynamics.',
                    'Clamping23 negative differences to0 is explicitly mathematical clipping of the projection, never missing-data imputation or a change to actual results.',
                    'Removing a real wait can alter dispatch order, cache lookup/learning, backend occupancy, arrival/replenishment and output. None is simulated or claimed unchanged in an actual implementation.',
                    'This conditional bound concerns only B24 recorded dispatch waiting on this fixed trace. It does not establish that every scheduling or gateway strategy is impossible.',
                    'No source, sealed candidate, original evidence or ledger writes; no new load, tests, services, MC action or budget charge.'],
    'input_sha256': hashes, 'script_sha256': sha(Path(__file__).resolve()),
    'new_load_charge_seconds': 0, 'performance_or_formal_acceptance': False}
assert all(sha(Path(path)) == digest for path, digest in hashes.items())
with (HERE/'wait-removal-projection.json').open('x', encoding='utf-8') as stream:
    json.dump(result, stream, ensure_ascii=True, indent=2)
print(json.dumps({'complete': complete, 'TTFT': result['TTFT_primary_ms'], 'NEW': result['NEW_window_unchanged']}, ensure_ascii=True))
