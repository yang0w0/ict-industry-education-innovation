"""Recompute closed native pairs without starting services or changing evidence."""
import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

from decision_report import compare, target

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='New output directory inside this task root')
    args = parser.parse_args()
    out = args.out.resolve()
    assert out.is_relative_to(ROOT) and out != ROOT
    out.mkdir(parents=True, exist_ok=False)
    batch = ROOT / 'runs/routing-v12-cap16-screen-02'
    result = dict(C500=compare(batch, [('01-G-R0', '02-G-R1'), ('04-G-R0', '03-G-R1')]),
                  C16=compare(batch, [('05-G-R0', '06-G-WC08C16')]))
    assert result['C500']['pairs'][0]['reduction_pct'] > 0
    assert result['C500']['pairs'][1]['reduction_pct'] < 0
    assert result['C16']['pairs'][0]['reduction_pct'] < 0
    result['C16']['reverse_pair'] = 'NOT_RUN; not stable benefit evidence'
    old = target(ROOT / 'runs/combination-target-01', ['05-B', '08-B'], ['06-R1', '07-R1'])
    assert old['n'] == 3376 and old['over_target'] == 741 and not old['achieved']
    result['old_same_build_contest_target'] = old
    result['current_888_contest_target'] = 'UNKNOWN: no cache-off RR B for this source; do not transfer historical target'
    result['decision'] = 'Keep R0; no adopted routing patch'
    result['basis'] = 'Pooled linear P99 recomputed from native per-request ms; never average round P99s'
    thresholds = {}
    for family in ('C500', 'C16'):
        for pair in result[family]['pairs']:
            thresholds[pair['control']] = pair['R0_p99']
            thresholds[pair['candidate']] = pair['R1_p99']
    groups = collections.defaultdict(list)
    with (batch / 'recomputed/requests.csv').open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            groups[(row['arm'], row['node'], row['cohort'], row['cache'])].append(float(row['native_ttft_ms']))
    cohorts = []
    for (arm, node, cohort, cache), values in groups.items():
        n = len(values)
        over = sum(v >= thresholds[arm] for v in values)
        cohorts.append(dict(arm=arm, node=node, cohort=cohort, cache=cache, n=n,
            own_arm_all_request_p99_ms=thresholds[arm], at_or_above_own_p99_n=over,
            at_or_above_own_p99_fraction=over/n, competition_threshold_ms=None,
            competition_over_fraction=None, competition_status='UNKNOWN_NO_CURRENT_B'))
    assert sum(r['n'] for r in cohorts) == 9949
    assert sum(r['at_or_above_own_p99_n'] for r in cohorts) == 101
    with (out / 'COHORT-TAIL-RATES.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(cohorts[0]))
        writer.writeheader()
        writer.writerows(cohorts)
    (out / 'COHORT-TAIL-RATES.json').write_text(json.dumps(cohorts, indent=2), encoding='utf-8')
    result['raw_native_exports_sha256'] = {}
    for base, arms in [(batch, ['01-G-R0', '02-G-R1', '03-G-R1', '04-G-R0', '05-G-R0', '06-G-WC08C16']),
                       (ROOT / 'runs/combination-target-01', ['05-B', '06-R1', '07-R1', '08-B'])]:
        for arm in arms:
            folder = base / arm
            face = 'baseline' if (folder / 'baseline').exists() else 'gateway'
            path = folder / face / 'aiperf/profile_export.jsonl'
            result['raw_native_exports_sha256'][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    (out / 'RECOMPUTED-DECISION.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(out=str(out), C500_pair_reduction_pct=[p['reduction_pct'] for p in result['C500']['pairs']],
        C16_pair_reduction_pct=result['C16']['pairs'][0]['reduction_pct'], old_same_build_40pct_pass=old['achieved'],
        current_888_40pct='UNKNOWN')))


if __name__ == '__main__':
    main()
