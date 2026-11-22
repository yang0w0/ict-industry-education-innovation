"""Frozen R006 actual request signals; no counterfactual selection claims."""
import collections
import datetime
import json
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LEDGER = HERE.parents[1]
sys.path.insert(0, str(LEDGER))
import handoff_control as hc


def main():
    prior = hc.read(LEDGER/'rounds/C64-R007/decode-token-signal-audit.json')
    boundary = Path(prior['measured_boundary_path'])
    assert hc.sha(boundary) == prior['measured_boundary_sha256']
    measured = collections.defaultdict(set)
    for line in boundary.read_text('utf-8').splitlines():
        r = json.loads(line)
        measured[r['window']].add(r['request_id'])
    windows = []
    for w in prior['windows']:
        log = Path(w['input_log'])
        assert hc.sha(log) == w['input_log_sha256']
        seen = collections.Counter()
        counts, per_node, clipped_requests = collections.Counter(), collections.defaultdict(collections.Counter), collections.Counter()
        for line in log.open(encoding='utf-8'):
            if not line.lstrip().startswith('{'):
                counts['non_json_lines'] += 1
                continue
            access = json.loads(line)
            if access.get('request_id') not in measured[w['window']] or not access.get('route_decision_evidence'):
                continue
            assert len(access['route_decision_evidence']) == 1
            e = access['route_decision_evidence'][0]
            assert e['decision_backend_matches_scheduler_choice'] is True
            seen[access['request_id']] += 1
            fields = {(x['candidate_backend_id'], x['field']): x for x in e['fields']}
            values, norms = [], []
            for c in e['candidate_scores']:
                t = fields[c['backend_id'], 'decoding_tokens']
                assert t['valid'] is True and t['source'] == 'backend_scrape' and t['source_sample_timestamp']
                raw = t['value']
                assert math.isfinite(raw) and raw >= 0 and c['contributions']['decode_tokens'] == 0
                age = (datetime.datetime.fromisoformat(e['decision_timestamp']) - datetime.datetime.fromisoformat(t['source_sample_timestamp'])).total_seconds()*1000
                assert abs(age-t['age_at_decision_ms']) < 1.1 and 0 <= age < 5000
                norm = min(1, max(0, raw/2048))
                values.append(raw); norms.append(norm)
                counts['candidates'] += 1
                counts['at_or_above_2048'] += raw >= 2048
                counts['strictly_above_2048'] += raw > 2048
                per_node[c['backend_id']]['candidates'] += 1
                per_node[c['backend_id']]['at_or_above_2048'] += raw >= 2048
            counts['raw_varied_requests'] += len(set(values)) > 1
            counts['normalized_varied_requests'] += len(set(norms)) > 1
            counts['variation_lost_to_clipping'] += len(set(values)) > 1 and len(set(norms)) == 1
            clipped_requests[sum(v >= 2048 for v in values)] += 1
        assert set(seen) == measured[w['window']] and all(n == 1 for n in seen.values())
        windows.append(dict(window=w['window'], requests=len(seen), counts=dict(counts), per_node=dict(per_node),
            clipped_candidates_per_request=dict(clipped_requests), log_sha256=hc.sha(log)))
    counts = sum((collections.Counter(w['counts']) for w in windows), collections.Counter())
    live = hc.read(HERE/'live-signal-qualification.json')
    assert live['status'] == 'PASS_LIVE_CONSUMED_ARITHMETIC'
    hc.write_new(HERE/'decode-normalization-audit.json', dict(schema='c64-r008-normalization-qualification-v1',
        status='QUALIFIED_FOR_SINGLE_VARIABLE_ENGINEERING_TEST', requests=sum(w['requests'] for w in windows),
        windows=windows, totals=dict(counts),
        effective_normalizer=2048, raw_config='decode_tokens_normalize absent in frozen R006 config; M0 zero delegates to M7 default.',
        live_evidence_sha256=hc.sha(HERE/'live-signal-qualification.json'),
        arithmetic='decode_tokens contribution = weight * clamp(raw/2048,0,1); missing = weight*0.5. Positive weight sum changes 1.0 -> 1.2, scaling aggregate cost as specified by M7.',
        exact_remaining_work=False, scope='Backend aggregate Mock scrape counter; entry/return accounting is not exact continuously decremented remaining work.',
        counterfactual_ranks_as_actual_picks=False, performance_causality='NOT_ESTABLISHED', task_complete=False))
    print(json.dumps(dict(status='QUALIFIED_FOR_SINGLE_VARIABLE_ENGINEERING_TEST', requests=sum(w['requests'] for w in windows), totals=dict(counts))))


if __name__ == '__main__':
    main()
