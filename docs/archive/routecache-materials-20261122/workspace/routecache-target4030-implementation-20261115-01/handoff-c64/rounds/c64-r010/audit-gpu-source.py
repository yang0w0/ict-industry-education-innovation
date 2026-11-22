"""Exploratory actual-Pick GPU-source audit after all predeclared windows."""
import datetime
import collections
import json
import math
import statistics
from pathlib import Path
from round_runtime import HERE, LEDGER, hc

ROOT = LEDGER.parent.parent / 'rc4030-perf/c64-r010'


def main():
    assert hc.read(ROOT/'runtime-ended.json')['complete'] is True
    windows = []
    for arm in hc.read(ROOT/'manifest.json')['arms']:
        folder = ROOT/'runs'/arm['name']
        ids = {r['request_id'] for r in hc.read(folder/'requests-audited.json')}
        cfg = hc.read(ROOT/'configs'/(arm['name']+'.json'))['routing']
        seen, count = collections.Counter(), collections.Counter()
        ages, values, spreads = [], [], []
        for line in (folder/'gateway.log').open(encoding='utf-8'):
            if not line.startswith('{'):
                continue
            row = json.loads(line)
            if row.get('request_id') not in ids or not row.get('route_decision_evidence'):
                continue
            seen[row['request_id']] += 1
            e = row['route_decision_evidence'][0]
            fields = {(f['candidate_backend_id'], f['field']): f for f in e['fields']}
            contributions = []
            for candidate in e['candidate_scores']:
                f = fields[candidate['backend_id'], 'gpu_usage']
                norm = min(1, max(0, f['value'])) if f['valid'] else .5
                actual = candidate['contributions']['gpu']
                assert abs(actual-cfg['weights']['gpu']*norm) < 1e-12
                count['contribution_checks'] += 1
                count['valid'] += f['valid'] is True
                count['fallback'] += f['fallback_used'] is True
                if f['valid']:
                    assert f['source']=='backend_scrape' and f['source_sample_timestamp']
                    assert math.isfinite(f['value']) and 0<=f['value']<=1
                    assert 0<=f['age_at_decision_ms']<5000
                    age=(datetime.datetime.fromisoformat(e['decision_timestamp'])-datetime.datetime.fromisoformat(f['source_sample_timestamp'])).total_seconds()*1000
                    assert abs(age-f['age_at_decision_ms'])<.02
                    ages.append(f['age_at_decision_ms'])
                    values.append(f['value'])
                contributions.append(actual)
            spreads.append(max(contributions)-min(contributions))
        assert set(seen)==ids and all(v==1 for v in seen.values())
        windows.append(dict(window=arm['name'],arm=arm['arm'],requests=len(ids),
            gpu_weight=cfg['weights']['gpu'],concurrency_weight=cfg['weights']['concurrency'],counts=dict(count),raw_range=[min(values),max(values)],
            max_source_age_ms=max(ages),mean_contribution_spread=statistics.mean(spreads)))
    hc.write_new(HERE/'secondary-source-audit.json',dict(schema='c64-r010-secondary-source-v1',
        status='PASS_ACTUAL_REQUEST_BOUND',windows=windows,exploratory=True,
        scope='Frozen Mock backend-reported gpu_usage ratio and current weight only; no GPU hardware performance, alternate-rank-as-Pick, causality or benefit claim.',
        task_complete=False))
    print(json.dumps(dict(status='PASS_ACTUAL_REQUEST_BOUND',windows=windows)))


if __name__=='__main__':
    main()
