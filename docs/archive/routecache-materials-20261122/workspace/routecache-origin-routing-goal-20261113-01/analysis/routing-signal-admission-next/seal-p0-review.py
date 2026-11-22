"""Seal existing offline evidence; no builds, services or benchmark activity."""
import hashlib
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / 'minimal-v12-source'
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
baseline = read(HERE / 'BASELINE.json')
for relative, expected in baseline['source_files_sha256'].items():
    assert sha(SOURCE / relative) == expected, relative
ranges = {
    'internal/routing/output_pool.go': [(162, 177), (237, 274)],
    'internal/routing/scheduler.go': [(153, 156), (397, 413), (1703, 1719),
        (4240, 4311), (4464, 4465), (4610, 4613)],
    'cmd/gateway/main.go': [(617, 629), (651, 669), (740, 771)],
}
source_rules = {}
for relative, blocks in ranges.items():
    path = SOURCE / relative
    lines = path.read_text(encoding='utf-8-sig').splitlines()
    source_rules[relative] = dict(path=str(path), sha256=sha(path),
        excerpts=[dict(first=a, last=b, source='\n'.join(f'{i+1}: {lines[i]}' for i in range(a-1, b))) for a, b in blocks])
fits = read(HERE / 'phase02-sixarm-v04/SIGNAL-AND-COST.json')
configs = []
for arm, fit in fits.items():
    path = ROOT / 'runs/routing-v12-cap16-screen-02' / arm / 'gateway/instance/config.json'
    cfg = read(path)['routing']
    assert cfg == fit['routing_config']
    assert cfg['output_pools']['enabled']
    assert cfg['output_pools']['short_max_tokens'] == 128
    assert cfg['hysteresis_bonus'] == 0
    assert fit['counts']['affinity_contribution_nonzero'] == 0
    configs.append(dict(arm=arm, path=str(path), sha256=sha(path), routing=cfg,
        effective_medium_weight_sum=fit['weight_sum'], fresh_weight_fit=fit['observed_fresh_ttft_weight'],
        earliest_decision_anchor=fit['phase_anchor']))
assert sum(v['n'] for v in fits.values()) == 9949
assert sum(v['counts']['eligible_candidate_scores'] for v in fits.values()) == 39633
summary = read(HERE / 'tail-phase-01/SUMMARY.json')
assert (summary['timeout_shared_review_reused'], summary['other_tail'], summary['accepted_L3_with_headers_before_lookup']) == (33, 68, 24)
tail = read(HERE / 'tail-phase-01/TAIL-101-SAME-ID.json')
assert all(r['timeout_ID_from_shared_review'] == bool(r['outcome_offline_only']['semantic_timeout']) for r in tail)
returned = ROOT / 'analysis/window-return-routing-cap16-06.json'
assert sha(returned) == '882bda3bcffa276845500b56309d00d354652ec1cef3e6dd3eb80545128c9e99'
rules = HERE / 'SOURCE-RULES.json'
assert not rules.exists()
rules.write_text(json.dumps(dict(source_zip_sha256=baseline['source_zip_sha256'],
    baseline_13_source_files_unchanged=True, rules=source_rules, actual_configs=configs,
    clarification='Sum always excludes prefix reward; actual affinity contribution zero, not a claim prefix configuration was disabled.'), ensure_ascii=False, indent=2), encoding='utf-8')
files = [HERE / 'P0-合并结论-v02.txt', rules, HERE / 'fit_sixarm_v04.py',
         HERE / 'tail_phase_review.py', HERE / 'tail_routing_cost.py', Path(__file__)]
files += sorted((HERE / 'phase02-sixarm-v04').glob('*.json'))
files += sorted((HERE / 'tail-phase-01').glob('*.json'))
receipt = dict(stage='P0-OFFLINE-02', created_unix=time.time(),
    status='OFFLINE_REVIEW_COMPLETE_KEEP_R0_NO_NEW_PERFORMANCE_CANDIDATE_PASS',
    frozen_source_zip_sha256=baseline['source_zip_sha256'],
    no_Go_native_or_new_service=True, applied_production_changes=[],
    scope=dict(arms=6, requests=9949, eligible_candidate_rows=39633, own_arm_p99_tail=101,
        semantic_timeout_distinct_requests=33, other_tail=68, correct_HIT_with_headers_before_lookup=24),
    clock_fix='All six minimum profiled decision timestamps; old output and two preparation failures retained',
    decision='Keep R0. Reject repeated weight/cap changes and header-only origin win. Independent O is an interface/measurement requirement, not performance PASS.',
    narrow_next_request='Offline M11/unit/identity/sample eligibility review; only after contract freeze request narrow correctness/cancellation/backpressure ticket; no C32 requested.',
    preserved_return=dict(path=str(returned), sha256=sha(returned)),
    files=[dict(path=str(p.relative_to(ROOT)), sha256=sha(p), bytes=p.stat().st_size) for p in files])
target = HERE / 'P0-COMBINED-RECEIPT-v02.json'
assert not target.exists()
target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(dict(path=str(target), sha256=sha(target), artifacts=len(files), status=receipt['status'])))
