"""Finalize already extracted small tables; never reread runtime evidence."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
path = ROOT / 'INDEPENDENT-DIAGNOSIS.json'
stats = json.loads(path.read_text(encoding='utf-8'))
assert stats['positive_count'] == stats['joined_positive_count'] == 3600
assert sum(stats['positive_reasons'].values()) == 3600
assert stats['positive_reasons']['HIT'] == 1101
assert not stats['missing_positive_request_ids']
assert not stats['duplicate_positive_request_ids']
stats.pop('positive_stage1_reasons_by_family', None)
stats.pop('positive_stage1_verdicts_by_family', None)
stats.pop('positive_failed_stages', None)
stats['per_stage_diagnostics'] = {
    'available': False,
    'slot_name_candidate_identity_and_scores': 'UNKNOWN',
    'note': 'Request execution stage-one verdict scalars exist for the retained examples; no diagnostic-stage attribution was inferred from their absence.',
}
stats['resource_rejections_positive'] = {
    'busy': 287, 'timeouts': 401, 'total': 688,
    'busy_nonpositive': 4,
    'note': 'These are observed positive-query resource failures, not proven per-item counterfactual safe hits.',
}
stats['c1_completed_repeat_parent_reported'] = {
    'source': 'Parent completion message; no C1 large files reread after AIPerf started',
    'request_count': 16400, 'positives': 3600, 'correct_hits': 1789,
    'positive_hit_rate': 1789 / 3600, 'wrong_hits': 0, 'http_errors': 0,
    'elapsed_seconds_approx': 180,
    'positive_l3_p95_ms': 35, 'positive_l3_p99_ms': 38,
    'correct_hit_l3_p95_ms': 36, 'correct_hit_l3_p99_ms': 40,
    'per_record_cross_run_join_performed': False,
    'mode': 'legacy quality mode; C64 selected mode is staged',
    'invalid_prior_run_excluded': True,
}
stats['c1_c64_correct_hit_count_gap'] = 1789 - 1101
assert stats['c1_c64_correct_hit_count_gap'] == stats['resource_rejections_positive']['total']
stats['frozen_binary_sha256_from_manifest'] = '935f9fba031c79e174eec41a7f33ae95afcc2dee4dd0cc2271afa2cb5bb2ba80'
stats['post_freeze_example_assessment'] = {
    'rectangle_unsupported_syntax': 'The retained two-sides/calculating-it examples are detected numeric tasks outside six complete grammars; ambiguous relation blocks reuse.',
    'inventory_ratio_set': 'Retained failed example syntax is already represented by complete relation grammars; missing_slot cannot be assigned to task_relation alone.',
    'quantity': 'Implicit coefficient one and literal quantity/unit/quantifier differences are possible boundaries, not proved terminal slot identities.',
    'target': 'Recorded target_mismatch is proven; quantifier versus nominal target and actual top candidate remain unknown.',
    'time_window': '205 timeout + 154 busy + 1 upstream selection; no parser rejection asserted from the zero hit rate.',
}
path.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'assertions': 'PASS', 'small_statistics_bytes': path.stat().st_size,
                  'positive_joined': stats['joined_positive_count'],
                  'positive_resource_failures': 688,
                  'large_files_reread': False}, ensure_ascii=False))
