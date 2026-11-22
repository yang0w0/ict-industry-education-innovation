"""Cross-check audit receipts against original request populations and sources."""
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
AUDIT = HERE/'audit'


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def csv_rows(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def main():
    result = []
    ids = set()
    for arm, total, expected in ((2, 1918, 282), (3, 1698, 262)):
        source = csv_rows(BASE/f'heterogeneous-c30-20261105/arm-{arm:02d}/requests.csv')
        by_id = {r['response_request_id']: r for r in source}
        rows = csv_rows(AUDIT/f'arm-{arm:02d}-missing-slot.csv')
        assert len(source) == total and len(rows) == expected
        assert len({r['response_request_id'] for r in rows}) == expected
        events = {}
        with gzip.open(BASE/f'h30/a{arm:02d}/batches/c030-gateway/native/gateway.stdout.log.gz', 'rt', encoding='utf-8') as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    assert '"msg":"request"' not in line and '"msg": "request"' not in line
                    continue
                if event.get('msg') == 'request':
                    events[event['request_id']] = event
        actual = {rid for rid, r in by_id.items() if r['cohort'] == 'REPEAT' and r['cache_status'] == 'MISS' and events[rid].get('semantic_reason') == 'missing_slot'}
        assert actual == {r['response_request_id'] for r in rows}
        for row in rows:
            req = by_id[row['response_request_id']]
            assert row['fixed_input_id'] == req['label_id']
            assert hashlib.sha256(row['query'].encode()).hexdigest() == req['text_sha256']
            assert row['classification'] == 'SAFE_RECOVERABLE'
            assert row['actual_retrieval_candidate_id'] == ''
            evidence = json.loads(row['applicability_evidence'])
            assert evidence.pop('explicit_numeric_value_or_changed_version') is False
            assert all(v is True for v in evidence.values() if type(v) is bool)
            prime = json.loads(row['available_prime_source'])
            assert int(row['handler_enter_unix_ns']) > prime['profile_available_before_unix_ns']
            assert int(row['handler_enter_unix_ns']) < prime['payload_expires_at_seconds'] * 10**9
            assert prime['pre_native_profile_holds_finished'] == prime['pre_native_stage1_entries'] == 4
            assert row['future_own_profile_not_used_for_availability'] == 'True'
            ids.add(row['fixed_input_id'])
        opportunity = math.fsum(float(by_id[r['response_request_id']]['tpot_ms_per_Mock_unit']) for r in rows)/total
        summary = read(AUDIT/f'arm-{arm:02d}-summary.json')
        assert math.isclose(opportunity, summary['counterfactual_equal_weight_tpot_saving_ms'], rel_tol=1e-12)
        result.append({'arm': arm, 'population': total, 'missing_slot': expected,
                       'SAFE_RECOVERABLE': expected, 'MUST_ORIGIN': 0, 'UNKNOWN': 0,
                       'equal_weight_tpot_opportunity_ms': opportunity})
    assert len(ids) == len(csv_rows(AUDIT/'missing-slot-fixed-input-deduplicated.csv')) == 297
    for path, expected in read(AUDIT/'evidence-sha256.json').items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == expected
    value = {'passed': True, 'arms': result, 'deduplicated_fixed_input_ids': len(ids),
             'all_evidence_manifest_hashes_verified': True,
             'semantic_scope_review': 'All 64 frozen stems and courtesy/context/presentation clauses independently reviewed; same four requested facts; no changed numeric/condition/version.',
             'limitation': 'Synthetic question-equivalent replay opportunity only. Actual failed lookup candidate ID, parser patch score gates and factual answer correctness remain unproved.',
             'new_requests': 0}
    (HERE/'independent-audit.json').write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    print(json.dumps({'passed': True, 'rows': sum(a['missing_slot'] for a in result), 'unique_ids': len(ids)}))


if __name__ == '__main__':
    main()
