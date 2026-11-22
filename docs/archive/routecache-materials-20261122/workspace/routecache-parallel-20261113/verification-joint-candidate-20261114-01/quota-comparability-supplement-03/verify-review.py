"""Verify offline evidence transport, full denominators and refusal of null-to-zero."""
import collections
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def main():
    review = read('SAME-ID-FIELD-REVIEW.json')
    with (ROOT / 'REQUEST-FIELD-MAPPING.csv').open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len({(r['arm'], r['client_request_id']) for r in rows}) == 5012
    assert not {'gold_answer', 'answer', 'prompt'} & set(rows[0])
    classes = collections.Counter(r['category_as_audited'] for r in rows)
    assert classes == {'AUDITED_CORRECT_L3_REPLAY': 1725, 'AUDITED_ORIGIN': 3287}
    replay = [r for r in rows if r['category_as_audited'] == 'AUDITED_CORRECT_L3_REPLAY']
    assert all(r['audit_receive_tpot_ms'] == '' and r['audit_receive_tpot_state'] == 'NULL_OR_MISSING' for r in replay)
    assert all(float(r['native_inter_token_latency_value']) == 0 and r['native_inter_token_latency_unit'] == 'ms' for r in replay)
    assert all(int(r['content_events']) == 1 and int(r['audit_output_units']) == 16 for r in replay)
    assert all(r['formal_TPOT_normalized_value'] == '' for r in rows)
    assert all(float(r['recomputed_itl_ms']) == 0 and r['recomputed_mapping_state'] == 'EXACT_ID_JOINED' for r in replay)
    assert review['formal_PASS'] is False
    assert review['totals']['audit_failed'] == review['totals']['audit_wrong_reuse'] == 0
    assert review['totals']['receive_tpot_NULL_OR_MISSING'] == 1725
    assert review['totals']['receive_tpot_VALID_NONNEGATIVE'] == 3287
    assert review['totals']['native_itl_VALID_NONNEGATIVE'] == 5012
    assert review['totals']['receive_tpot_INVALID'] == 0
    assert review['totals']['native_itl_INVALID'] == review['totals']['native_itl_NULL_OR_MISSING'] == 0
    assert review['totals']['recomputed_matched'] == review['totals']['recomputed_itl_equals_native_itl'] == 5012
    assert review['recomputed_claim_is_verified_here'] is True
    assert review['merged_CSV_population'] == 9949
    rules = read('CONDITIONAL-NORMALIZATION-RULES.json')
    assert rules['formal_PASS'] is False
    assert rules['population_policy']['drop_replay_denominator_allowed'] is False
    assert rules['population_policy']['qualified_formal_native_TPOT_rows'] is None
    contract = read('ORIGINAL-CONTRACT-BINDING.json')
    assert contract['locked_rule_pointers']['/gates/percentile'] == 'native per-request linear p50/p95/p99'
    assert contract['locked_rule_pointers']['/gates/TPOT'] == 'all-request arithmetic mean in ms per Mock unit; replay zeros retained'
    assert contract['old_888_source_workload_or_resource_binding_transferred_to_joint'] is False
    pins = read('SOURCE-PINS.json')['pins']
    for path, info in pins.items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == info['sha256'], path
    sealed_files = None
    if (ROOT / 'DELIVERY.json').exists():
        manifest = read('FILES-SHA256.json')
        assert all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == h for name, h in manifest.items())
        assert hashlib.sha256((ROOT / 'FILES-SHA256.json').read_bytes()).hexdigest() == read('DELIVERY.json')['manifest_sha256']
        sealed_files = len(manifest)
    print(json.dumps({'status': 'PASS', 'exact_same_ID_rows': 5012, 'replay_nulls_preserved': 1725,
        'native_ITL_explicit_replay_zeros': 1725, 'origin_rows': 3287,
        'source_hashes_verified': len(pins), 'sealed_payloads_verified': sealed_files,
        'formal_native_TPOT': 'UNKNOWN', 'formal_PASS': False}))


if __name__ == '__main__':
    main()
