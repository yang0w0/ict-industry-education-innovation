"""Read-only, request-bound qualification of an unused public routing signal."""
import collections
import json
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from round_runtime import HERE, LEDGER, hc

CAMPAIGN = LEDGER.parent.parent/'rc4030-perf/c64-r006'
BOUNDARIES = LEDGER/'rounds/C64-R006/budget-request-boundaries.jsonl'


def main():
    measured = collections.defaultdict(set)
    for line in BOUNDARIES.read_text('utf-8').splitlines():
        row = json.loads(line)
        measured[row['window']].add(row['request_id'])
    windows = []
    for window, ids in measured.items():
        log = CAMPAIGN/'runs'/window/'gateway.log'
        seen = collections.Counter()
        counts = collections.Counter()
        sources = collections.Counter()
        values = []
        ages = []
        ratios = []
        varying = 0
        for line in log.open(encoding='utf-8'):
            if not line.lstrip().startswith('{'):
                counts['non_json_log_lines'] += 1
                continue
            row = json.loads(line)
            rid = row.get('request_id')
            if rid not in ids or not row.get('route_decision_evidence'):
                continue
            decisions = row['route_decision_evidence']
            assert len(decisions)==1
            decision = decisions[0]
            assert decision['request_id']==rid
            seen[rid] += 1
            raw = []
            by_backend = collections.defaultdict(dict)
            for field in decision['fields']:
                by_backend[field['candidate_backend_id']][field['field']] = field
            for candidate in decision['candidate_scores']:
                token = by_backend[candidate['backend_id']]['decoding_tokens']
                running = by_backend[candidate['backend_id']]['backend_running']
                value = token['value']
                age = token['age_at_decision_ms']
                counts['candidates'] += 1
                counts['valid'] += token['valid'] is True
                counts['nonzero'] += value>0
                counts['finite_nonnegative'] += isinstance(value,(int,float)) and math.isfinite(value) and value>=0
                counts['nonzero_source_timestamp'] += bool(token['source_sample_timestamp'])
                counts['zero_effective_contribution'] += candidate['contributions']['decode_tokens']==0
                counts['at_or_above_default_normalizer2048'] += value>=2048
                sources[token['source']] += 1
                values.append(value)
                ages.append(age)
                raw.append(value)
                if running['valid'] and running['value']>0:
                    ratios.append(value/running['value'])
            varying += len(set(raw))>1
        assert set(seen)==ids and all(n==1 for n in seen.values())
        assert counts['candidates']==4*len(ids)
        windows.append(dict(window=window, requests=len(ids), counts=dict(counts), sources=dict(sources),
            raw_min=min(values), raw_max=max(values), age_min_ms=min(ages), age_max_ms=max(ages),
            between_candidate_variation_requests=varying, raw_to_backend_running_ratio_min=min(ratios) if ratios else None,
            raw_to_backend_running_ratio_max=max(ratios) if ratios else None, input_log=str(log), input_log_sha256=hc.sha(log)))
    report = dict(schema='c64-r007-decode-token-qualification-v1', status='PASS_REQUEST_BOUND_AUDIT', windows=windows,
        requests=sum(w['requests'] for w in windows), candidates=sum(w['counts']['candidates'] for w in windows),
        source='Actual R006 Pick telemetry bound by measured request ID; no Explain or nearest-request substitution',
        selected_next_variable='routing.weights.decode_tokens', proposed_levels=[0,0.20],
        normalization='Keep existing effective decode_tokens_normalize; 2048 shown only as documented default, not silently applied',
        limits=['Backend scrape signal is a heuristic; not proven exact remaining work or pure native generated tokens.',
            'Observed raw-to-running ratio does not prove causal benefit; weight remains zero in all R006 windows.',
            'No R007 performance windows; no adoption or cumulative performance claim.',
            'Before any R008 run, verify M0/M7/M13 source units, actual normalization, sampling age and effective contribution.'],
        public_contracts=['docs/interfaces/config.md:350-367','docs/interfaces/routing.md:219-258','docs/interfaces/routing.md:438-448'],
        measured_boundary_path=str(BOUNDARIES), measured_boundary_sha256=hc.sha(BOUNDARIES), task_complete=False)
    hc.write_new(HERE/'decode-token-signal-audit.json', report)
    print(json.dumps(dict(status=report['status'],requests=report['requests'],candidates=report['candidates'],
        valid=sum(w['counts']['valid'] for w in windows),nonzero=sum(w['counts']['nonzero'] for w in windows),
        varying_requests=sum(w['between_candidate_variation_requests'] for w in windows),
        age_max_ms=max(w['age_max_ms'] for w in windows),raw_max=max(w['raw_max'] for w in windows))))


if __name__=='__main__':
    main()
