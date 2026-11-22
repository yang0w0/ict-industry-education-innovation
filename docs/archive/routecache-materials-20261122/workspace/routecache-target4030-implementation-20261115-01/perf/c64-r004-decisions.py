"""Supplementary audit of actual Pick evidence, separate from frozen primary inference."""
from collections import Counter
import json
import math
from pathlib import Path
import statistics
import sys

sys.dont_write_bytecode = True
IMPL = Path(__file__).resolve().parent.parent
ROOT = IMPL.parent / 'rc4030-perf/c64-r004'
ROUND = IMPL / 'handoff-c64/rounds/C64-R004'
sys.path.insert(0, str(IMPL / 'handoff-c64'))
from ledger_helper import sha


def read(path):
    return json.loads(path.read_text('utf-8'))


def main():
    manifest = read(ROOT / 'manifest.json')
    assert read(ROOT / 'runtime-ended.json')['complete'] is True
    windows = []
    for arm in manifest['arms']:
        folder = ROOT / 'runs' / arm['name']
        cfg = read(ROOT / 'configs' / (arm['name'] + '.json'))
        norm = cfg['routing']['ttft_normalize_ms']
        weight = cfg['routing']['weights']['ewma_ttft']
        audited = {r['request_id']: r for r in read(folder / 'requests-audited.json')}
        seen = set()
        origins = 0
        mismatches = []
        comparisons, errors, ratios = 0, [], []
        sources, units, strategies, available = Counter(), Counter(), Counter(), Counter()
        candidates = traces = prefill_valid = 0
        for line in (folder / 'gateway.log').open(encoding='utf-8'):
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
                assert evidence, 'Origin request has no actual Pick evidence'
                expected = {f'127.0.0.1:{19400+i}': f'mock-{i}' for i in range(1, 5)}.get(row['backend'], row['backend'])
                origins += 1
                if evidence[-1]['selected_backend'] != expected:
                    mismatches.append(rid)
            for e in evidence:
                traces += 1
                assert e['decision_backend_matches_scheduler_choice'] is True
                fields = {(f['candidate_backend_id'], f['field']): f for f in e['fields']}
                for f in e['fields']:
                    sources[(f['field'], f['source'], f['valid'], f['fallback_used'])] += 1
                    if f['field'] == 'prefill_ms_per_token':
                        prefill_valid += bool(f['valid'])
                for c in e['candidate_scores']:
                    candidates += 1
                    available.update(c.keys())
                    units[c.get('cost_unit', 'MISSING')] += 1
                    strategies[c.get('selection_strategy', 'MISSING')] += 1
                    field = fields.get((c['backend_id'], 'ewma_ttft_ms'))
                    # The field explicitly states its provenance; no Explain substitution.
                    if field and field['valid'] and not field['fallback_used']:
                        observed = c['contributions']['ewma_ttft']
                        expected = weight * min(1, max(0, field['value'] / norm))
                        comparisons += 1
                        errors.append(abs(observed - expected))
                        if 0 < observed < weight and field['value'] > 0:
                            ratios.append(weight * field['value'] / observed)
        assert len(seen) == len(audited) and not mismatches
        assert comparisons and max(errors) < 1e-9, 'Actual normalized TTFT contribution differs from config'
        windows.append(dict(name=arm['name'], arm=arm['arm'], requests=len(audited),
            joined_request_logs=len(seen), origin_exact_backend_checks=origins,
            origin_backend_mismatches=len(mismatches), actual_pick_traces=traces,
            candidate_scores=candidates, configured_ttft_normalize_ms=norm,
            effective_normalization_checks=comparisons, max_contribution_error=max(errors),
            inferred_normalizer_median=statistics.median(ratios),
            prefill_valid_candidate_fields=prefill_valid,
            logged_candidate_cost_units=dict(units), selection_strategies=dict(strategies),
            eta_source_explicitly_logged='eta_source' in available,
            eta_imputation_explicitly_logged='eta_imputed' in available,
            signal_sources=[dict(field=k[0],source=k[1],valid=k[2],fallback_used=k[3],count=n) for k,n in sorted(sources.items())],
            gateway_log_bytes=(folder/'gateway.log').stat().st_size,
            gateway_log_sha256=sha(folder/'gateway.log')))
    out = dict(schema='c64-r004-actual-pick-evidence-v1', status='PASS', windows=windows,
        scope='All measured request IDs joined to actual request/Pick logs. Four warmups excluded. Supplementary diagnostic audit; frozen primary inference unchanged.',
        limitations=['Per-candidate logged cost_unit is blank on the weighted path; strategy and normalized contributions establish the scoring path, not an invented logged unit.',
            'Existing M11 projection omits explicit EtaSource/EtaImputed. log_decisions=true alone would not provide those values for a live ETA trial.',
            'Source-field fallback_used is not equivalent to scheduling-admission fallback.',
            'The ETA exclusion uses separate M7 capability tests and public signal contracts, not an unmeasured live ETA performance claim.',
            'No continuous queue or full descendant lifecycle claim.'],
        task_complete=False)
    with (ROUND/'actual-pick-evidence.json').open('x',encoding='utf-8') as f:
        json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps(dict(status='PASS',windows=len(windows),requests=sum(w['requests'] for w in windows),
        actual_pick_traces=sum(w['actual_pick_traces'] for w in windows),
        effective_normalization_checks=sum(w['effective_normalization_checks'] for w in windows)),ensure_ascii=False))


if __name__ == '__main__':
    main()
