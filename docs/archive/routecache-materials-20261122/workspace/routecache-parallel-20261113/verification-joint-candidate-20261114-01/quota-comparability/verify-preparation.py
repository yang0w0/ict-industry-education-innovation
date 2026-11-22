"""Read-only preparation verification; never opens live ledger or linked data banks."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def check(documents):
    b, f, c = documents['budget'], documents['freeze'], documents['candidate']
    assert b['C32_pure_issue_lower_bound_seconds'] == 3600
    assert b['C64_separate_pure_issue_lower_bound_seconds'] == 120
    assert b['C32_plus_C64_pure_issue_seconds'] == 3720
    assert b['issue_lower_bound_is_full_lifecycle_or_charge'] is False
    assert b['C32_conditional_historical_lifecycle']['six_arm_seconds'] == 6 * 1305 == 7830
    assert sum(b['C32_conditional_historical_lifecycle']['components_seconds_for_six'].values()) == 7830
    assert b['C64_conditional_historical_lifecycle']['two_arm_seconds'] == 2 * 505 == 1010
    assert b['combined_C32_C64_conditional_planned_lifecycle_seconds_excluding_outside_work'] == 8840
    assert b['C64_conditional_historical_lifecycle']['historical_protected_book_seconds'] == 1030
    assert b['C64_conditional_historical_lifecycle']['may_fund_C32'] is False
    for field in ['actual_total_lifecycle_budget_seconds', 'current_required_quota_seconds',
                  'current_proven_available_quota_seconds', 'funding_shortfall_seconds', 'monetary_amount', 'currency']:
        assert b[field] is None, field
    assert b['financial_signer'] == 'USER_ONLY'
    assert b['currency_unknown_blocks_authorized_engineering_preparation'] is False
    assert b['ledger_write_charge_transfer_refund_actions'] == 0
    assert c['actual_source_sha256'] is None and c['actual_complete_G_CFG_sha256'] is None
    assert c['prior_888_891_qualification_inherited'] is False
    assert c['formal_performance'] == 'NOT_RUN_UNKNOWN'
    assert c['this_document_issues_window_or_financial_grant'] is False
    assert len(f['arms']) == 8
    c32, c64 = f['arms'][:6], f['arms'][6:]
    assert ''.join(a['role'] for a in c32) == 'DGGDDG'
    assert ''.join(a['role'] for a in c64) == 'DG'
    assert all(a['concurrency'] == 32 and a['issue_seconds'] == 600 for a in c32)
    assert all(a['concurrency'] == 64 and a['issue_seconds'] == 60 for a in c64)
    assert all(a['final_effective_request_cap'] is None and a['actual_issue_request_count'] is None for a in f['arms'])
    assert all(a['source_sha256'] is None and a['runtime_ticket'] is None and a['session_nonce'] is None for a in f['arms'])
    assert f['C64_replaces_C32_pair'] is False
    assert f['each_pair_minimum'] == {'TTFT_P99_reduction': .4, 'all_request_mean_TPOT_reduction': .3}
    assert f['each_pair_stretch'] == {'TTFT_P99_reduction': .5, 'all_request_mean_TPOT_reduction': .4}
    m = documents['matrix']
    assert len(m['dimensions']) == len({x['dimension'] for x in m['dimensions']}) == 18
    assert m['realized_mix_acceptance_thresholds'] is None
    assert m['closed_loop_count_equality_required'] is False
    assert m['final_candidate_G_CFG_inherited_from_e657'] is False
    routing = documents['routing']
    assert routing['formal_binding_from_routing']['status'] == 'NOT_AVAILABLE_FROM_THIS_ROUTING_PACKET'
    assert routing['actual_joint_request_count'] is None and routing['actual_joint_request_hard_bound'] is None
    assert routing['referenced_input_labels_banks_not_opened_or_rehashed'] is True
    assert routing['old_public65536_C32x60_OFFONONOFF_is_current_formal_workload'] is False
    assert routing['handler8_draft_and_G0_different_full_CFG_may_cross_subtract_cost'] is False
    assert documents['feasibility']['40_30_and50_40_performance'] == 'UNKNOWN_NOT_RUN'
    assert documents['requests']['current_user_spend_or_transfer_decisions'] == []
    assert documents['requests']['missing_currency_is_engineering_preparation_gate'] is False


def documents():
    return {key: read(name) for key, name in {
        'budget': 'CONDITIONAL-BUDGET.json', 'freeze': 'FREEZE-TEMPLATE.json', 'candidate': 'CANDIDATE-BOUNDARY.json',
        'matrix': 'COMPARABILITY-MATRIX.json', 'routing': 'ROUTING-SOURCE-CONTEXT.json',
        'feasibility': 'FEASIBILITY.json', 'requests': 'REQUIRED-INPUTS.json'}.items()}


def main():
    check(documents())
    pins = read('SOURCE-PINS.json')
    assert pins['live_canonical_ledger_opened_or_replayed'] is False
    assert pins['raw_native_requests_or_private_792_read'] is False
    for path, digest in pins['pins'].items():
        assert 'load-ledger.jsonl' not in path.casefold()
        assert not path.casefold().endswith(('labels.jsonl', 'inputs.jsonl'))
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest, path
    sealed_count = None
    if (ROOT / 'DELIVERY.json').exists():
        manifest = read('FILES-SHA256.json')
        for name, digest in manifest.items():
            assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
        assert hashlib.sha256((ROOT / 'FILES-SHA256.json').read_bytes()).hexdigest() == read('DELIVERY.json')['manifest_sha256']
        sealed_count = len(manifest)
    print(json.dumps({'status': 'PASS', 'source_pins_verified': len(pins['pins']),
                      'sealed_payload_files_verified': sealed_count, 'performance': 'UNKNOWN_NOT_RUN',
                      'ledger_replay_or_new_collection': False}))


if __name__ == '__main__':
    main()
