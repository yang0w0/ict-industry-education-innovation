"""Supplementary source/contribution audit of actual R005 Pick logs."""
from collections import Counter
import datetime
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
IMPL = Path(__file__).resolve().parent.parent
ROOT = IMPL.parent / 'rc4030-perf/c64-r005-02'
ROUND = IMPL / 'handoff-c64/rounds/C64-R005'
sys.path.insert(0, str(IMPL / 'handoff-c64'))
from ledger_helper import sha


def read(p):
    return json.loads(p.read_text('utf-8'))


def main():
    assert read(ROOT/'runtime-ended.json')['complete'] is True
    manifest = read(ROOT/'manifest.json')
    windows = []
    for arm in manifest['arms']:
        folder = ROOT/'runs'/arm['name']
        cfg = read(ROOT/'configs'/(arm['name']+'.json'))['routing']
        weight = cfg['weights']['tpot']
        norm = cfg['tpot_normalize_ms']
        audited = {r['request_id']:r for r in read(folder/'requests-audited.json')}
        seen, sources, fallbacks = set(), Counter(), Counter()
        traces = origins = candidates = active_tokens = 0
        errors = []
        token_ages = []
        for line in (folder/'gateway.log').open(encoding='utf-8'):
            if not line.startswith('{'):
                continue
            v = json.loads(line)
            rid = v.get('request_id')
            if v.get('msg') != 'request' or rid not in audited:
                continue
            assert rid not in seen
            seen.add(rid)
            row = audited[rid]
            evidence = v.get('route_decision_evidence', [])
            if row['origin']:
                origins += 1
                assert evidence
                expected = {f'127.0.0.1:{19400+i}':f'mock-{i}' for i in range(1,5)}.get(row['backend'], row['backend'])
                assert evidence[-1]['selected_backend'] == expected
            for e in evidence:
                traces += 1
                assert e['decision_backend_matches_scheduler_choice'] is True
                fields = {(f['candidate_backend_id'], f['field']):f for f in e['fields']}
                for c in e['candidate_scores']:
                    candidates += 1
                    key = c['backend_id']
                    effective = fields[(key,'effective_tpot_ms')]
                    token = fields[(key,'instant_tpot_token_ms')]
                    sources[(effective['source'],effective['valid'],effective['fallback_used'])] += 1
                    if effective['fallback_reason']:
                        fallbacks[effective['fallback_reason']] += 1
                    factor = min(1,max(0,effective['value']/norm)) if effective['valid'] else .5
                    error = abs(c['contributions']['ewma_tpot']-weight*factor)
                    errors.append(error)
                    assert error < 1e-10
                    if weight > 0 and effective['source']=='request_path_ewma' and effective['valid'] and not effective['fallback_used']:
                        assert token['valid'] and token['participated']
                        assert effective['value']==token['value']
                        assert effective['source_sample_timestamp']==token['source_sample_timestamp']
                        sample = datetime.datetime.fromisoformat(effective['source_sample_timestamp'])
                        decision = datetime.datetime.fromisoformat(e['decision_timestamp'])
                        assert 0 <= (decision-sample).total_seconds()*1000 <= 20000.1
                        assert 0 <= effective['age_at_decision_ms'] <= 20000.1
                        token_ages.append(effective['age_at_decision_ms'])
                        active_tokens += 1
                assert len(e['candidate_scores']) > 0
        assert len(seen)==len(audited)
        if weight > 0:
            assert active_tokens > 0
        windows.append(dict(window=arm['name'],arm=arm['arm'],requests=len(audited),
            actual_pick_traces=traces,origin_exact_backend_checks=origins,
            candidate_scores=candidates,configured_tpot_weight=weight,
            configured_tpot_normalize_ms=norm,positive_weight_sum=sum(v for k,v in cfg['weights'].items() if k!='prefix_affinity'),
            contribution_checks=len(errors),max_contribution_error=max(errors),
            used_usage_token_sources=active_tokens,
            max_used_token_source_age_ms=max(token_ages) if token_ages else None,
            sources=[dict(source=k[0],valid=k[1],fallback_used=k[2],count=n) for k,n in sorted(sources.items())],
            fallback_reasons=dict(fallbacks),gateway_log_bytes=(folder/'gateway.log').stat().st_size,
            gateway_log_sha256=sha(folder/'gateway.log')))
    report = dict(schema='c64-r005-actual-pick-audit-v1',status='PASS',windows=windows,
        scope='All measured request IDs joined to real Pick logs; initialization requests excluded. Configured contribution, chosen source value/time and actual origin backend checked. No nil-body Explain substitution.',
        limitations=['Token-derived rejection is enforced/tested in M7; the existing M11 candidate projection does not independently expose InstantTPOTTokenDerived.',
            'Existing M11 weighted candidate cost_unit is blank and EtaSource/EtaImputed are not explicitly projected; no claim to those logged fields.',
            'Source timestamps denote request-path sample updates, not backend measurement clocks. No exact future prediction claim.',
            'Detailed logging and its I/O are included in both arms. Complete end-to-end logging ON/OFF overhead remains NOT_MEASURED.'],
        task_complete=False)
    with (ROUND/'actual-pick-evidence.json').open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps(dict(status='PASS',windows=len(windows),requests=sum(w['requests'] for w in windows),
        origin_exact_backend_checks=sum(w['origin_exact_backend_checks'] for w in windows),
        candidate_scores=sum(w['candidate_scores'] for w in windows),
        used_usage_token_sources=sum(w['used_usage_token_sources'] for w in windows),
        logging_bytes=sum(w['gateway_log_bytes'] for w in windows))))


if __name__ == '__main__':
    main()
