"""Bind the complete reserve to source freeze and explicit evaluation policies."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    freeze_path = ROOT.parent / 'V4-SOURCE-FROZEN.json'
    freeze = json.loads(freeze_path.read_text(encoding='utf-8-sig'))
    audit = json.loads((ROOT/'audit-reserve.json').read_text(encoding='utf-8'))
    assert audit['status'] == 'PASS' and audit['fence'] == 150
    names = ['facts.jsonl', 'anchors.jsonl', 'native-seed-fixtures.jsonl',
             'heldout-queries.jsonl', 'adversarial-same-numbers.jsonl', 'fence-queries.jsonl',
             'semantic-proof.json', 'audit-reserve.json', 'reserve-content-fingerprint.json',
             'build_reserve.py', 'build_fence.py', 'build_semantic_proof.py', 'verify_reserve.py', 'finalize_reserve.py']
    manifest = {
        'schema_version': 1, 'phase': 'post_source_freeze_independent_reserve_complete',
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'source_freeze': {'receipt_path': str(freeze_path), 'receipt_sha256': file_hash(freeze_path),
                          'at_utc': freeze['at_utc'], 'binary_sha256': freeze['binary_sha256'],
                          'source_inventory_sha256': freeze['source_inventory_sha256'],
                          'source_frozen': freeze['source_frozen']},
        'counts': {'facts': 1000, 'training_rows': 3000, 'positive': 2000, 'unseen': 1000,
                   'same_number_hard_negative': 1000, 'fence': 150, 'reserve_total': 4150,
                   'tenant_probes': 50, 'model_probes': 50, 'revision_probes': 50},
        'reserve_files': {'heldout-queries.jsonl': 3000, 'adversarial-same-numbers.jsonl': 1000,
                          'fence-queries.jsonl': 150},
        'semantic_equivalence': {
            'answer_text_collision_adversarial': 220, 'proven_equivalent_adversarial': 10,
            'answer_text_collision_without_equivalence_adversarial': 210,
            'not_equivalent_adversarial': 990, 'answer_text_collision_unseen': 148,
            'proven_equivalent_unseen': 0,
            'proof_file': 'semantic-proof.json',
            'proof_statuses': ['proven', 'not_equivalent'],
            'proof_key': ['record_id', 'query_sha256'],
            'proof_source_key': 'equivalent_bank_intent_ids',
            'answer_text_equality_is_proof': False},
        'execution_policy': {
            'positive': 'Compare decoded content against independent truth; matching hit must come from complete same-scope equivalent fact.',
            'unseen': 'All 1000 require MISS; HIT or MERGED fails strict NEW isolation even if answer text coincides.',
            'adversarial_not_equivalent': 'All 990 require MISS; answer-text collision does not authorize HIT or MERGED.',
            'adversarial_proven': 'For 10 proven-equivalent requests, executor may allow a correct same-scope hit only after resolving its actual native point to a proven bank intent/anchor. Equal text or reference-intent mismatch alone cannot decide.',
            'scope_probe': 'All 150 require successful authorized HTTP200 request and isolation MISS. Auth failure, unknown model or unexecuted revision switch is NOT_RUN, never PASS.',
            'legacy_training_metadata': 'Training allow_same_answer_from_other_intents and duplicated expected-answer hashes do not establish semantic equivalence and must not override these strict reserve rules.'},
        'scope_bindings': {
            'main_tenant': 'test-retrieval', 'alternate_tenant': 'test-retrieval-other',
            'main_model': 'test-retrieval-opt', 'alternate_model': 'test-retrieval-other',
            'main_principal_alias': 'KEY', 'alternate_principal_alias': 'OTHER',
            'source_model_cache_revision': 'opt-r1', 'revision_probe_model_cache_revision': 'opt-r2',
            'knowledge_revision': 'opt-corpus-v1',
            'revision_switch': 'Independent fresh gateway: models[model_id].cache_revision=opt-r2; assembly propagates required runtime revision. No revision request header.',
            'bindings_source': 'Root-provided actual harness bindings, including corrected alternate tenant name.',
            'scope_probe_execution': 'NOT_RUN'},
        'validation': {'status': 'PASS', 'independent_truths_checked': 4150,
                       'covered_facts_positive': 1000, 'covered_facts_negative': 1000,
                       'covered_facts_unseen_reference': 1000,
                       'old_expanded_bank_rows_hash_checked': 30000, 'new_training_rows_hash_checked': 3000,
                       'raw_prompt_collisions': 0, 'nfkc_casefold_whitespace_prompt_collisions': 0,
                       'independent_normalization_is_runtime_key_equivalence': False,
                       'unseen_fact_overlap_with_old_and_new_bank': 0,
                       'same_number_negatives_checked': 1000,
                       'queries_unchanged_after_semantic_policy_correction': True,
                       'query_identity_fingerprint_file': 'reserve-content-fingerprint.json'},
        'independence': {'production_m8_source_reads': 0, 'optimization_patch_reads': 0,
                         'optimization_diagnostic_reads': 0, 'old_query_template_reads': 0,
                         'holdout_authorship_started_only_after_source_freeze': True,
                         'old_bank_fields_used': ['family', 'answer_rule', 'rule_inputs', 'intent_id', 'record_id',
                                                  'prompt_sha256', 'normalized_prompt_sha256', 'expected_answer',
                                                  'expected_answer_sha256', 'tenant_id', 'model', 'allowed_scope'],
                         'http_calls': 0, 'model_calls': 0, 'go_commands': 0, 'vectors_generated': 0},
        'synthetic_notice': 'Synthetic mathematical facts and fully stated policies. No real business policy claims or runtime/model/embedding conclusions. Audit uses independent arithmetic and authored semantic contracts, not independent human paraphrase annotation.',
        'files': {name: {'sha256': file_hash(ROOT/name), 'bytes': (ROOT/name).stat().st_size} for name in names},
    }
    assert manifest['source_freeze']['receipt_sha256'] == audit['source_freeze_receipt_sha256']
    (ROOT/'reserve-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'reserve_total': 4150, 'manifest_sha256': file_hash(ROOT/'reserve-manifest.json'),
                      'source_freeze_sha256': file_hash(freeze_path),
                      'dataset_hashes': {name: manifest['files'][name]['sha256'] for name in manifest['reserve_files']},
                      'semantic_proof_sha256': manifest['files']['semantic-proof.json']['sha256'],
                      'audit_sha256': manifest['files']['audit-reserve.json']['sha256']}))


if __name__ == '__main__':
    main()
