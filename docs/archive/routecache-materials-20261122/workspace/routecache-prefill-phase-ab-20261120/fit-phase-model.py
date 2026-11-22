"""Fit and validate dispatch-time predictors from two archived C64 windows."""

from collections import defaultdict
from pathlib import Path
import gzip
import json
import math
import sys

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits


MS = 1_000_000
NODES = tuple(f'gpu{i}' for i in range(4))
FEATURES = ('replica', 'prompt', 'pending', 'decoding', 'pending_prompt_tokens',
            'youngest_prefill_ms', 'oldest_prefill_ms', 'mean_prefill_ms',
            'mean_decode_ms', 'decode_frames', 'burst_age_ms', 'burst_period_ms',
            'recent_first_ms', 'dispatch_age_ms')


def age(now, previous):
    return min(max((now - previous) / MS, 0), 500) if previous else 500


class Replica:
    def __init__(self):
        self.pending = {}
        self.decoding = {}
        self.last_dispatch = self.last_burst = self.last_frame = 0
        self.period_ms = self.first_ms = 0.0

    def frame(self, now):
        if not self.last_frame or now - self.last_frame >= 10 * MS:
            difference = age(now, self.last_burst)
            self.period_ms = .75 * self.period_ms + .25 * difference if self.period_ms and difference <= 180 else (
                difference if difference <= 180 else 0)
            self.last_burst = now
        self.last_frame = now

    def features(self, index, prompt, now):
        pending_age = [age(now, at) for at, _ in self.pending.values()]
        active = len(self.decoding)
        period = self.period_ms if age(now, self.last_burst) < 180 else 0
        return (index, prompt, len(pending_age), active, sum(n for _, n in self.pending.values()),
                min(pending_age, default=0), max(pending_age, default=0), sum(pending_age) / max(1, len(pending_age)),
                sum(age(now, at) for at, _ in self.decoding.values()) / max(1, active),
                sum(frames for _, frames in self.decoding.values()), age(now, self.last_burst), period,
                self.first_ms, age(now, self.last_dispatch))


def replay(path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        rows = [json.loads(line) for line in stream]
    assert len({row['session'] for row in rows}) == len(rows)
    events = []
    for index, row in enumerate(rows):
        assert row['sent'] < row['first'] < row['done']
        events.extend((row[key], phase, index) for phase, key in [(0, 'done'), (1, 'first'), (3, 'sent')])
        events.extend((stamp, 2, index) for stamp in row['decode_events'])
    snapshots = np.empty((len(rows), len(NODES), len(FEATURES)), dtype=np.float64)
    chosen = np.asarray([NODES.index(row['node']) for row in rows], dtype=int)
    states = [Replica() for _ in NODES]
    for now, phase, index in sorted(events):
        row = rows[index]
        state = states[chosen[index]]
        if phase == 0:
            del state.decoding[index]
        elif phase == 1:
            del state.pending[index]
            state.decoding[index] = now, 1
            service = (now - row['sent']) / MS
            state.first_ms = .8 * state.first_ms + .2 * service if state.first_ms else service
            state.frame(now)
        elif phase == 2:
            prior, frames = state.decoding[index]
            state.decoding[index] = prior, frames + 1
            state.frame(now)
        else:
            snapshots[index] = [peer.features(backend, row['prompt'], now) for backend, peer in enumerate(states)]
            state.pending[index] = now, row['prompt']
            state.last_dispatch = now
    assert all(not state.pending and not state.decoding for state in states)
    return {'x': snapshots, 'own': chosen, 'actual': np.asarray([r['service_ms'] for r in rows]),
            'client': np.asarray([r['client_ttft_ms'] for r in rows]), 'sent': np.asarray([r['sent'] for r in rows]),
            'first': np.asarray([r['first'] for r in rows])}


def own_features(data):
    return data['x'][np.arange(len(data['own'])), data['own']]


def fit(x, y, q=.5):
    return HistGradientBoostingRegressor(loss='quantile', quantile=q, max_iter=70, max_leaf_nodes=12,
        min_samples_leaf=85, l2_regularization=3, learning_rate=.09, early_stopping=False,
        random_state=20261120).fit(x, y)


def bucket(row):
    return int(row[0]), math.ceil(row[4] / 128), int(row[3]) // 2, math.ceil(row[1] / 32)


def old_curves(x, y):
    cells = defaultdict(list)
    for row, value in zip(x, y):
        cells[bucket(row)].append(value)
    return {key: float(np.quantile(rows, .5, method='inverted_cdf')) for key, rows in cells.items() if len(rows) >= 16}


def score(prediction, actual, mask):
    error = np.abs(prediction[mask] - actual[mask])
    return {'n': int(len(error)), 'p50_abs_error_ms': float(np.median(error)),
            'p90_abs_error_ms': float(np.quantile(error, .9)), 'mean_abs_error_ms': float(np.mean(error))}


def encode(model):
    trees = []
    for boosting_round in model._predictors:
        raw = boosting_round[0].nodes
        trees.append([[int(n['feature_idx']), float(n['num_threshold']), int(n['left']), int(n['right']),
                       float(n['value'])] if not n['is_leaf'] else [-1, 0, 0, 0, float(n['value'])] for n in raw])
    return {'bias': float(model._baseline_prediction[0, 0]), 'trees': trees}


def predict_encoded(model, row):
    result = model['bias']
    for tree in model['trees']:
        at = 0
        while True:
            feature, threshold, left, right, value = tree[at]
            if feature < 0:
                result += value
                break
            at = left if row[feature] <= threshold else right
    return result


def main(out):
    control, work = [replay(out / f'{name}-phase.safe.jsonl.gz') for name in ('control','work')]
    x, y = own_features(control), control['actual']
    start = control['sent'].min()
    train = control['first'] < start + 360_000 * MS
    valid = (control['sent'] >= start + 360_000 * MS) & (control['sent'] < start + 480_000 * MS)
    test = control['sent'] >= start + 480_000 * MS
    old = old_curves(x[train], y[train])
    models = {name: fit(x[train, :n], y[train]) for name, n in [('continuous_load',5),('request_timing',10),('token_timing',len(FEATURES))]}
    report = {'train_rows': int(sum(train)), 'features': FEATURES, 'holdouts': {}}
    dimensions = {'continuous_load':5, 'request_timing':10, 'token_timing':len(FEATURES)}
    for name, data, use in [('selection',control,valid),('control_holdout',control,test),
                            ('different_routing_window',work,np.ones(len(work['own']),dtype=bool))]:
        actual, rows = data['actual'], own_features(data)
        previous = np.asarray([old.get(bucket(row),np.nan) for row in rows])
        comparable = use & np.isfinite(previous)
        # The client TTFT thresholds are from the complete arm, including cache hits.
        tail = data['client'] >= (351.7905 if data is control else 357.368534)
        predicted = {'previous_buckets': previous, **{n: m.predict(rows[:,:dimensions[n]]) for n,m in models.items()}}
        report['holdouts'][name] = {n: {'all': score(p, actual, comparable), 'tail': score(p, actual, comparable & tail)}
                                     for n,p in predicted.items()}
    best = min(models, key=lambda n: report['holdouts']['selection'][n]['all']['mean_abs_error_ms'])
    report['selected'] = best
    n = dimensions[best]
    risk_ms = float(np.quantile(y[train], .9))
    min_gap_ms = 10.0
    validation_upper = fit(x[train,:n],y[train],q=.75)
    report['guard'] = {'base_p75_at_least_ms': risk_ms, 'peer_p75_advantage_ms': min_gap_ms, 'holdouts': {}}
    for name, data, use in [('control_holdout',control,test),
                            ('different_routing_window',work,np.ones(len(work['own']),dtype=bool))]:
        flat = data['x'][use,:,:n].reshape(-1,n)
        own = data['own'][use]
        medians = models[best].predict(flat).reshape(-1,len(NODES))
        upper = np.maximum(medians,validation_upper.predict(flat).reshape(-1,len(NODES)))
        i = np.arange(len(own))
        pending, decoded = data['x'][use,:,2], data['x'][use,:,3]
        room = (pending < 9) & (pending + decoded < 16)
        room[i,own] = False
        gap = medians[i,own,None] - upper
        select = (upper[i,own] >= risk_ms) & np.any(room & (gap >= min_gap_ms),axis=1)
        tail = data['client'][use] >= (351.7905 if data is control else 357.368534)
        report['guard']['holdouts'][name] = {'rows': int(len(own)), 'nominal_faster': int(sum(select)),
                                              'tail_rows': int(sum(tail)), 'tail_nominal_faster': int(sum(select & tail))}
    median = encode(fit(x[:,:n],y))
    p75 = encode(fit(x[:,:n],y,q=.75))
    check = encode(models[best])
    assert np.allclose([predict_encoded(check,row) for row in x[valid,:n][:256]],
                       models[best].predict(x[valid,:n][:256]), atol=1e-7)
    model = {'features': FEATURES[:n], 'p50': median, 'p75': p75, 'risk_ms': risk_ms, 'min_gap_ms': min_gap_ms,
             'prompt_min': int(x[:,1].min()), 'prompt_max': int(x[:,1].max())}
    (out/'phase-fit.safe.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (out/'phase-model.safe.json').write_text(json.dumps(model,separators=(',',':')),encoding='utf-8')
    print(json.dumps(report,separators=(',',':')),flush=True)


if __name__=='__main__':
    with threadpool_limits(limits=4):
        main(Path(sys.argv[1]).resolve(strict=True))
