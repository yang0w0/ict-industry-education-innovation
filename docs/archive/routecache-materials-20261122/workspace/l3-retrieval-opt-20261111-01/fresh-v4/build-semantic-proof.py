"""Separate exact semantic identity from accidental answer-text equality."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8-sig').splitlines() if s.strip()]


def pack(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def sha(value):
    return hashlib.sha256(pack(value).encode()).hexdigest()


def main():
    bank = read(ROOT.parent / 'corpus-10k-expanded/anchors.jsonl') + read(ROOT / 'anchors.jsonl')
    queries = read(ROOT / 'adversarial-same-numbers.jsonl')
    targets = {'unit_conversion': ('length', 'millimeter', 'converted_length_sentence'),
               'rectangle_area': ('rectangle_area', 'square_centimeter', 'area_sentence'),
               'rectangle_perimeter': ('rectangle_perimeter', 'centimeter', 'perimeter_sentence'),
               'mixture_ratio': ('blue_paint_volume', 'milliliter', 'blue_paint_sentence'),
               'inventory_replenishment': ('replenishment_quantity', 'piece', 'replenishment_sentence'),
               'tiered_cost': ('shipping_fee', 'yuan', 'fee_sentence'),
               'interval_membership': ('closed_allowed_interval_verdict', 'verdict', 'allowed_interval_sentence'),
               'time_window': ('completion_datetime', 'day_and_hhmm', 'completion_day_sentence'),
               'conditional_negation': ('enabled_and_sufficient_quota_verdict', 'verdict', 'account_operation_reason_sentence'),
               'set_membership': ('allowed_set_verdict', 'verdict', 'allowed_set_sentence')}
    exact = defaultdict(list)
    for r in bank:
        assert r['tenant_id'] == 'test-retrieval' and r['model'] == 'test-retrieval-opt'
        exact[pack([r['answer_rule'], r['rule_inputs'], r['expected_answer_sha256']])].append(r)
    records = []
    for q in queries:
        key = pack([q['answer_rule'], q['rule_inputs'], q['expected_answer_sha256']])
        candidates = exact.get(key, [])
        ids = sorted({r['intent_id'] for r in candidates})
        assert ids == q['proven_equivalent_fact_source_intent_ids']
        if ids:
            # In this corpus, only the same-dimension opposite geometry family can qualify.
            assert q['answer_rule'] in ['rectangle_area', 'rectangle_perimeter']
            assert q['answer_rule'] in targets
            for candidate in candidates:
                assert candidate['answer_rule'] == q['answer_rule']
                assert candidate['rule_inputs'] == q['rule_inputs']
                assert candidate['expected_answer'] == q['expected_answer']
                assert candidate['allowed_scope'] == q['allowed_scope']
            reasons = ['EXACT_COMPLETE_TASK_RELATION', 'EXACT_ALL_RULE_INPUTS',
                       'EXACT_TARGET_UNIT_AND_OUTPUT_CONTRACT', 'EXACT_EXPECTED_OUTPUT',
                       'SAME_TENANT_MODEL', 'BANK_RUNTIME_SCOPE_BOUND_TO_FROZEN_OPT_R1']
        else:
            reasons = ['NO_BANK_FACT_WITH_SAME_COMPLETE_RULE_INPUT_TARGET_UNIT_OUTPUT_AND_SCOPE']
            if q['answer_collision_source_intent_count']:
                reasons.append('ANSWER_TEXT_COLLISION_IS_NOT_SEMANTIC_EQUIVALENCE')
        record = {'record_id': q['record_id'], 'query_sha256': q['prompt_sha256'],
                  'proof_status': 'proven' if ids else 'not_equivalent',
                  'equivalent_bank_intent_ids': ids, 'reason_codes': reasons,
                  'complete_rule_and_inputs_sha256': sha([q['answer_rule'], q['rule_inputs']]),
                  'expected_answer_sha256': q['expected_answer_sha256'],
                  'answer_collision_source_intent_count': q['answer_collision_source_intent_count'],
                  'scope': {'tenant_id': 'test-retrieval', 'model': 'test-retrieval-opt',
                            'model_revision': 'opt-r1', 'knowledge_revision': 'opt-corpus-v1'}}
        if ids:
            record['target_unit_output_contract'] = list(targets[q['answer_rule']])
            record['bank_anchor_record_ids'] = sorted({r['record_id'] for r in candidates})
        records.append(record)
    proof = {'schema_version': 1, 'records': records,
             'counts': dict(Counter(r['proof_status'] for r in records)),
             'strict_unseen_policy': 'All 1000 NEW requests require MISS; answer text collisions never permit reuse.',
             'proof_policy': 'Only exact full declared rule, complete inputs, target, unit, output contract, decoded answer and tenant/model qualify. Runtime model/knowledge revisions are bound by the frozen bank configuration. Swapped dimensions or other possible algebraic identities are conservatively not inferred.',
             'native_point_id_resolution': 'Executor resolves bank intent IDs and anchor record IDs to actual native points; no native point identity is asserted here.',
             'source_freeze_receipt_sha256': hashlib.sha256((ROOT.parent/'V4-SOURCE-FROZEN.json').read_bytes()).hexdigest(),
             'production_source_reads': 0}
    (ROOT/'semantic-proof.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'records': len(records), 'counts': proof['counts'],
                      'sha256': hashlib.sha256((ROOT/'semantic-proof.json').read_bytes()).hexdigest()}))


if __name__ == '__main__':
    main()
