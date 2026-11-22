"""Actual selected routes and local/backend load evidence, never alternate picks."""
import collections
import json
import math
import statistics
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LEDGER = HERE.parents[1]
ROOT = LEDGER.parent.parent/'rc4030-perf/c64-r008'
sys.path.insert(0, str(LEDGER))
import handoff_control as hc


def main():
    assert hc.read(ROOT/'runtime-ended.json')['complete'] is True
    manifest = hc.read(ROOT/'manifest.json')
    windows = []
    for arm in manifest['arms']:
        folder = ROOT/'runs'/arm['name']
        ids = {r['request_id'] for r in hc.read(folder/'requests-audited.json')}
        cfg = hc.read(ROOT/'configs'/(arm['name']+'.json'))['routing']
        seen, epochs, counts = collections.Counter(), {}, collections.Counter()
        token_age, selected_load, local_minus_backend = [], [], []
        spreads = collections.defaultdict(list)
        for line in (folder/'gateway.log').open(encoding='utf-8'):
            if not line.startswith('{'):
                continue
            access = json.loads(line)
            if access.get('request_id') not in ids or not access.get('route_decision_evidence'):
                continue
            e = access['route_decision_evidence'][0]
            seen[access['request_id']] += 1
            f = {(v['candidate_backend_id'],v['field']):v for v in e['fields']}
            selected = e['selected_backend']
            for c in e['candidate_scores']:
                n = c['backend_id']
                inflight, scale = f[n,'effective_inflight'], f[n,'concurrency_scale']
                assert inflight['valid'] and scale['valid'] and scale['value']>0
                assert inflight['source']==scale['source']=='local_ledger'
                assert inflight['source_sample_timestamp'] and scale['source_sample_timestamp']
                expected = cfg['weights']['concurrency']*min(1,max(0,inflight['value']/scale['value']))
                assert abs(expected-c['contributions']['concurrency'])<1e-12
                counts['local_concurrency_arithmetic_checks'] += 1
                if n != selected:
                    continue
                token = f[n,'decoding_tokens']
                backend = f[n,'backend_running']
                token_age.append(token['age_at_decision_ms'])
                selected_load.append(inflight['value'])
                if backend['valid']:
                    local_minus_backend.append(inflight['value']-backend['value'])
                key = (n,token['source_sample_timestamp'])
                epoch = epochs.setdefault(key,dict(backend=n,source_timestamp=token['source_sample_timestamp'],
                    raw_decoding_tokens=token['value'],selected_requests=0,local_inflight_min=inflight['value'],local_inflight_max=inflight['value']))
                assert epoch['raw_decoding_tokens']==token['value']
                epoch['selected_requests'] += 1
                epoch['local_inflight_min']=min(epoch['local_inflight_min'],inflight['value'])
                epoch['local_inflight_max']=max(epoch['local_inflight_max'],inflight['value'])
            for factor in ['concurrency','ewma_ttft','gpu','queue','decode_tokens']:
                values = [c['contributions'][factor] for c in e['candidate_scores']]
                spreads[factor].append(max(values)-min(values))
        assert set(seen)==ids and all(n==1 for n in seen.values())
        windows.append(dict(window=arm['name'],arm=arm['arm'],requests=len(ids),counts=dict(counts),
            selected_token_age_ms=dict(mean=statistics.mean(token_age),maximum=max(token_age)),
            selected_effective_inflight=dict(mean=statistics.mean(selected_load),maximum=max(selected_load)),
            local_minus_backend_running=dict(mean=statistics.mean(local_minus_backend),minimum=min(local_minus_backend),maximum=max(local_minus_backend)),
            largest_selected_scrape_epochs=sorted(epochs.values(),key=lambda e:e['selected_requests'],reverse=True)[:3],
            mean_between_candidate_contribution_spread={k:statistics.mean(v) for k,v in spreads.items()},
            log_sha256=hc.sha(folder/'gateway.log')))
    hc.write_new(HERE/'load-feedback-audit.json',dict(schema='c64-r008-load-feedback-audit-v1',status='PASS_ACTUAL_REQUEST_BOUND',
        windows=windows,requests=sum(w['requests'] for w in windows),
        all_concurrency_source_arithmetic_verified=True,
        limits=['Same-scrape selected bursts are observations, not proof of exclusive causation.',
            'Backend counter is aggregate entry/return accounting, not exact continuously decremented remaining work.',
            'Fresh local concurrency is a count, not backend throughput or request cost.',
            'No alternate-weight ranking is presented as an actual Pick; next weight remains untested.'],task_complete=False))
    print(json.dumps(dict(status='PASS_ACTUAL_REQUEST_BOUND',windows=[dict(name=w['window'],selected_max=w['selected_effective_inflight']['maximum'],largest_scrape_epoch=w['largest_selected_scrape_epochs'][0]) for w in windows])))


if __name__=='__main__':
    main()
