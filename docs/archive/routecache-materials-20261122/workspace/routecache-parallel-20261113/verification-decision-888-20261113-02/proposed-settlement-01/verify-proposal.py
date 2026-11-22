"""Independent read-only coverage, attribution and no-authority checks."""
import collections
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIN = ROOT.parent / 'finance'
BOOK = {'CANONICAL', 'BOOK-unreserved', 'BOOK-protected', 'BOOK-C64_reserved', 'BOOK-active_reserved'}


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def check(data):
    rows = data['table']['rows']
    orig = data['original']['cases']
    assert [r['decision_key'] for r in rows] == [r['decision_key'] for r in orig]
    assert len(rows) == len({r['decision_key'] for r in rows}) == 34
    by_key = {r['decision_key']: r for r in rows}
    alignment = data['index']['alignment']
    assert len(alignment) == 34
    assert [r['decision_key'] for r in alignment] == [r['decision_key'] for r in rows]
    gaps = data['old_gaps']
    assert len(gaps) == 29
    assert {r['original_gap_row'] for r in alignment if r['original_gap_row']} == set(range(1, 30))
    for row in alignment:
        n = row['original_gap_row']
        assert (n is None) == (row['decision_key'] in BOOK)
        if n:
            assert gaps[n - 1]['decision_key'] == row['decision_key'] == row['gap_key']
    for key in BOOK:
        row = by_key[key]
        assert row['measurement_clock_definition'] == 'NOT_APPLICABLE_BOOK_FACT'
        assert row['recorded_measurement_spans'] == []
        assert row['accounting_class'] in ['ALREADY_POSTED_CANONICAL', 'HISTORICAL_BOOK_BUCKET_NOT_NEW_LIABILITY']
    assert by_key['OLD-FINITE']['recorded_measurement_spans'] == []
    assert by_key['OLD-FINITE']['accounting_class'] == 'HISTORICAL_PLAN_RULE_ONLY_NO_ACTUAL_RUN'

    assert all(r['status'] == 'PROPOSED_SETTLEMENT_NOT_EXECUTED' for r in rows)
    assert all(r['proposed_new_charge_quota_seconds'] is None and r['proposed_monetary_amount'] is None and r['currency'] is None for r in rows)
    assert all(not r['ledger_write_performed'] and not r['refund_performed'] and not r['funding_transfer_performed'] for r in rows)
    assert data['table']['new_charge_total'] is None and data['table']['new_monetary_total'] is None
    assert all(r['settlement_measurement_start'] is None and r['settlement_measurement_end'] is None for r in rows)
    assert all(s['complete_billing_interval'] is False for r in rows for s in r['recorded_measurement_spans'])

    commands = data['commands']
    old_commands = data['old_commands']
    assert len(commands) == len({r['event_key'] for r in commands}) == 80
    assert {r['event_key'] for r in commands} == {r['event_key'] for r in old_commands}
    assert collections.Counter(r['primary_decision_key'] for r in commands) == {
        'FINAL-BUILD': 3, 'ROOT01': 8, 'MOCK03': 3, 'MEMO-01': 11, 'MEMO-02': 1, 'ROOT-OTHER-GO': 54}
    refs = [key for r in rows for key in r['actual_event_or_run_references']['command_audit_keys']]
    assert collections.Counter(refs) == collections.Counter(r['event_key'] for r in commands)
    old_c = {r['event_key']: r for r in old_commands}
    for c in commands:
        prior = old_c[c['event_key']]
        assert c['measurement_start'] == prior['actual_started_unix']
        assert c['measurement_end'] == prior['actual_finished_unix']
        assert c['actual_event_id'] is None
        assert c['proposal_delta_quota_seconds'] is None
    reuse = data['reuse']
    assert reuse['new_command_records'] == 1 and reuse['prior_checks_referenced_not_executed_again'] == 10
    assert len(reuse['reused_records']) == 10
    assert reuse['prior_owner'] == 'MEMO-01'

    arms = data['arms']
    assert len(arms) == len({a['event_key'] for a in arms}) == 55
    assert sum(a['native_export_complete'] for a in arms) == 54
    assert sum(a['actual_client_requests_exported'] or 0 for a in arms) == 84872
    refs = [key for r in rows for key in r['actual_event_or_run_references']['native_arm_audit_keys']]
    assert collections.Counter(refs) == collections.Counter(a['event_key'] for a in arms)
    old_a = {r['event_key']: r for r in data['old_arms']['arms']}
    for arm in arms:
        prior = old_a[arm['event_key']]
        assert arm['measurement_start'] == prior['started_unix']
        assert arm['measurement_end'] == prior['receipt_finished_unix']
        assert arm['full_lifecycle_wall_seconds'] is None
        assert arm['actual_event_id'] is None
        assert arm['settlement_measurement_start'] is None and arm['settlement_measurement_end'] is None
    warm = [a for a in arms if a['primary_decision_key'] == 'RUN-routing_warm_failure']
    assert len(warm) == 1 and warm[0]['actual_client_requests_exported'] is None
    assert by_key['RUN-routing_warm_failure']['original_facts']['actual_all_HTTP_requests'] is None
    assert len([a for a in arms if a['primary_decision_key'] == 'RUN-routing_cap16_05']) == 1
    assert len([a for a in arms if a['primary_decision_key'] == 'RUN-routing_cap16_06_snapshot']) == 6

    signals = data['signals']
    assert len(signals) == len({s['event_key'] for s in signals}) == 12
    assert collections.Counter(s['primary_decision_key'] for s in signals) == {'ROOT01': 8, 'E2E888': 4}
    assert all(s['accounting_class'] == 'INCLUDED_IN_PARENT_NONADDITIVE' and not s['separate_charge_requested'] for s in signals)
    assert all(s['proposal_delta_quota_seconds'] is None for s in signals)
    assert by_key['SIGNAL-CHILDREN']['accounting_class'] == 'NONADDITIVE_PARENT_REFERENCE'
    roots = {r['event_key'] for r in commands if r['primary_decision_key'] == 'ROOT01'}
    assert all(set(s['parent_command_audit_keys']) <= roots for s in signals)
    assert all(len(s['parent_command_audit_keys']) == 1 for s in signals if s['primary_decision_key'] == 'ROOT01')

    shared = data['shared']
    assert len(shared['process_identity_records']) == 335 and len(shared['scope_nodes']) == 27
    assert shared['not_additive'] is True
    assert sum(p['measurement_start'] is not None for p in shared['process_identity_records']) == 15
    assert all(p['measurement_end'] is None and p['actual_exit_timestamp'] is None for p in shared['process_identity_records'])
    assert all(not s['separate_charge_requested'] and s['full_scope_end'] is None for s in shared['scope_nodes'])
    nodes = {s['proposal_scope_id']: s for s in shared['scope_nodes']}
    for p in shared['process_identity_records']:
        assert p['execution_scope'] == nodes[p['proposal_parent_scope_id']]['original_execution_scope']
        assert p['proposal_delta_quota_seconds'] is None

    pending = data['pending']['rows']
    assert len(pending) == 29
    assert [r['decision_key'] for r in pending] == [r['decision_key'] for r in gaps]
    resource = next(r for r in pending if r['decision_key'] == 'RESOURCE-READ01')
    assert len(resource['resolved_in_new_view_only']) == 1 and len(resource['needed']) >= 1
    assert not any(s.startswith('原始完整资源票内容的可审阅路径') for s in resource['needed'])
    assert resource['resource_ticket_evidence']['ticket']['sha256'] == 'e94ffda5b63a6c6aad46c73ff6e562fe08ad7bb91a0727e61f518808930d8152'
    for r, prior in zip(pending, gaps):
        if r['decision_key'] != 'RESOURCE-READ01':
            assert r['needed'] == prior['needed'] and not r['resolved_in_new_view_only']

    posted = data['posted']
    assert len(posted['events']) == 267 and len(posted['charge_rows_as_frozen']) == 121
    assert len([e for e in posted['events'] if e['actual_event_id'] is not None]) == 32
    assert posted['cached_accepted_total_quota_seconds'] == 66072 and posted['new_charge'] is None
    assert all(e['actual_event_id'] is None for e in posted['events'] if e['key_kind'] == 'DERIVED_AUDIT_LINE_KEY')

    future = data['future']
    c32 = [a for a in future['arms'] if a['concurrency'] == 32]
    c64 = [a for a in future['arms'] if a['concurrency'] == 64]
    assert len(c32) == 6 and len(c64) == 2
    assert ''.join(a['role'] for a in c32) == 'DGGDDG'
    assert all(a['issue_seconds'] == 600 for a in c32)
    assert all(a['issue_seconds'] == 60 for a in c64)
    assert future['C32_each_pair_gate']['per_pair_minimum'] == {'TTFT_P99_reduction': .4, 'all_request_mean_TPOT_reduction': .3}
    assert future['C32_each_pair_gate']['per_pair_stretch'] == {'TTFT_P99_reduction': .5, 'all_request_mean_TPOT_reduction': .4}
    assert future['C64_original_obligation']['protected_book_quota_seconds'] == 1030
    assert future['C64_original_obligation']['cannot_transfer_to_C32'] is True
    assert all(a['actual_start'] is None and a['actual_end'] is None and a['proposed_current_charge_quota_seconds'] is None for a in future['arms'])
    assert future['missing_money_rate_blocks_891_preparation'] is False
    assert future['this_proposal_grants_runtime_or_purchase'] is False
    assert not data['requests']['current_actual_user_financial_decisions_required']
    assert data['owner']['compiler_has_posting_or_signing_authority'] is False
    assert data['owner']['financial_signer'] == 'USER_ONLY'
    assert data['owner']['owning_modules']['host_controller']['sha256'] == '1164b87f455f1f542486cd656fea9dbae3e05cb3a78fd4036fc66d3cd99f1f39'
    assert data['owner']['historical_R13_binding']['session_nonce'] == 'b7e4c0a95d31f2687ac40e1b93d5f726'


def main():
    files = {'table': 'PROPOSED-SETTLEMENT-TABLE.json', 'index': 'DECISION-GAP-INDEX.json',
             'commands': 'COMMAND-PRIMARY-OWNERSHIP.json', 'arms': 'NATIVE-ATTEMPT-EVIDENCE.json',
             'signals': 'SIGNAL-PARENT-OWNERSHIP.json', 'shared': 'SHARED-SCOPE-OWNERSHIP.json',
             'reuse': 'REUSED-CHECK-EXCLUSIONS.json', 'pending': 'PENDING-ITEM-VIEW.json',
             'posted': 'POSTED-EVENT-REFERENCES.json', 'future': 'FUTURE-MEASUREMENT-PLAN.json',
             'requests': 'CONSOLIDATED-SOURCE-REQUESTS.json', 'owner': 'OWNING-AUTHORITY.json'}
    data = {key: load(ROOT / name) for key, name in files.items()}
    for key, name in [('original', 'FINAL-DECISION-TABLE.json'), ('old_gaps', 'PRECISE-GAPS-AND-OWNERS.json'),
                      ('old_commands', 'COMMAND-REGISTER.json'), ('old_arms', 'ATTEMPT-RUN-REGISTER.json')]:
        data[key] = load(FIN / name)
    check(data)
    controls = [
        ('drop_decision', lambda d: d['table']['rows'].pop()),
        ('duplicate_gap_key', lambda d: d['index']['alignment'][6].update(original_gap_row=1)),
        ('double_add_command', lambda d: d['table']['rows'][30]['actual_event_or_run_references']['command_audit_keys'].append(d['commands'][0]['event_key'])),
        ('promote_signal_to_charge', lambda d: d['signals'][0].update(separate_charge_requested=True)),
        ('invent_process_exit', lambda d: d['shared']['process_identity_records'][0].update(measurement_end=123)),
        ('convert_receipt_to_billing_clock', lambda d: d['arms'][0].update(full_lifecycle_wall_seconds=99)),
        ('zero_fill_failed_http', lambda d: next(a for a in d['arms'] if a['primary_decision_key'] == 'RUN-routing_warm_failure').update(actual_client_requests_exported=0)),
        ('reuse_old9800_as_charge', lambda d: next(r for r in d['table']['rows'] if r['decision_key'] == 'OLD-FINITE').update(proposed_new_charge_quota_seconds=9800)),
        ('turn_book_bucket_into_clock', lambda d: d['table']['rows'][1].update(measurement_clock_definition='BILLABLE')),
        ('reopen_resource_ticket_gap', lambda d: next(r for r in d['pending']['rows'] if r['decision_key'] == 'RESOURCE-READ01')['needed'].append('原始完整资源票内容的可审阅路径')),
        ('copy_600s_to_C64', lambda d: d['future']['arms'][-1].update(issue_seconds=600)),
        ('make_money_block_891', lambda d: d['future'].update(missing_money_rate_blocks_891_preparation=True)),
        ('new_approval_by_compiler', lambda d: d['owner'].update(compiler_has_posting_or_signing_authority=True)),
        ('fabricate_financial_event_id', lambda d: d['posted']['events'][0].update(actual_event_id='invented')),
        ('count_reused_checks_as_new', lambda d: d['reuse'].update(new_command_records=11)),
    ]
    for name, mutate in controls:
        changed = copy.deepcopy(data)
        mutate(changed)
        try:
            check(changed)
        except AssertionError:
            continue
        raise AssertionError('Negative control escaped: ' + name)
    pins = load(ROOT / 'INPUT-PINS.json')
    assert not pins['live_ledger_opened_or_replayed'] and not pins['private_questions_or_GT_read']
    for path, digest in pins['pins'].items():
        assert not path.lower().endswith('load-ledger.jsonl')
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest, path
    manifest_path = ROOT / 'FILES-SHA256.json'
    output_files_verified = None
    if manifest_path.exists():
        manifest = load(manifest_path)
        for path, digest in manifest.items():
            assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
        output_files_verified = len(manifest)
        delivery = load(ROOT / 'DELIVERY.json')
        assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == delivery['manifest_sha256']
    print(json.dumps({'status': 'PASS', 'independent_invariants': 'PASS',
                      'negative_controls_rejected': len(controls), 'negative_control_names': [n for n, _ in controls],
                      'sealed_input_pins_verified': len(pins['pins']),
                      'sealed_output_files_verified': output_files_verified,
                      'canonical_replayed': False, 'new_runtime': False}, ensure_ascii=True))


if __name__ == '__main__':
    main()
