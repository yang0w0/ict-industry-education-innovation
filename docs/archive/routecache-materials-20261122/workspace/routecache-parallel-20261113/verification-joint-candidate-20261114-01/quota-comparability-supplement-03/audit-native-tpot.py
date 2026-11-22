"""Offline same-ID audit. Never fill a null or promote ITL to formal TPOT."""
import collections
import csv
import hashlib
import io
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {}


def raw(path, expected=None):
    data = path.read_bytes()
    h = hashlib.sha256(data).hexdigest()
    if expected is not None:
        assert h == expected, str(path)
    PINS[str(path)] = {'sha256': h, 'bytes': len(data)}
    return data


def read(path, expected=None):
    return json.loads(raw(path, expected).decode('utf-8-sig'))


def write(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def valid(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def metric(record, key):
    m = record.get('metrics', {}).get(key, {})
    return m.get('value'), m.get('unit')


def metric_state(value):
    return 'NULL_OR_MISSING' if value is None else 'VALID_NONNEGATIVE' if valid(value) else 'INVALID'


def main():
    assert not (ROOT / 'DELIVERY.json').exists(), 'Published evidence is immutable'
    inputs = read(ROOT / 'INPUT-SOURCES.json')
    register_path = ROOT.parent.parent / 'verification-decision-888-20261113-02/finance/ATTEMPT-RUN-REGISTER.json'
    register = read(register_path, '62cf851ef3600b80a2f3b166f8aac18349408c355a380e77ddd7f2ee139d783e')
    by_receipt = {str(Path(a['receipt_path'])): a for a in register['arms']}
    contract = inputs['original_adjudication_contract']
    if contract:
        raw(Path(contract['path']), contract['sha256'])
    plan_ref, binding_ref = inputs['original_plan'], inputs['original_binding']
    plan = read(Path(plan_ref['path']), plan_ref['sha256'])
    binding = read(Path(binding_ref['path']), binding_ref['sha256'])
    assert plan['gates']['percentile'] == 'native per-request linear p50/p95/p99'
    assert plan['gates']['TPOT'] == 'all-request arithmetic mean in ms per Mock unit; replay zeros retained'
    assert plan['C32']['request_cap'] == 48000 and plan['C32']['prime_requests_per_arm'] == 4
    assert plan['C32']['primes_outside_measured_denominator'] is True
    assert len(binding['native']['initialization_steps']) == 4
    write('ORIGINAL-CONTRACT-BINDING.json', {
        'status': 'ACTUAL_ORIGINAL_RULE_SOURCES_HASH_VERIFIED_NOT_A_NEW_JOINT_RUNTIME_GRANT',
        'adjudication_markdown': contract, 'plan': plan_ref, 'binding': binding_ref,
        'original_plan_status': plan['status'],
        'locked_rule_pointers': {'/gates/percentile': plan['gates']['percentile'],
            '/gates/TPOT': plan['gates']['TPOT'], '/gates/per_pair_minimum': plan['gates']['per_pair_minimum'],
            '/gates/per_pair_stretch': plan['gates']['per_pair_stretch'], '/reporting/secondary': plan['reporting']['secondary'],
            '/C32/request_cap': plan['C32']['request_cap'], '/C32/prime_requests_per_arm': 4,
            '/C32/primes_outside_measured_denominator': True},
        'rules_no_longer_classified_as_free_arithmetic_proposals': ['native per-request linear p50/p95/p99',
            'all-request equally weighted mean TPOT in ms per Mock unit with compliant replay zeros',
            'separate replay share and origin-only TPOT reporting'],
        'remaining_UNKNOWN': 'Final joint source/native schema adapter and actual records/units/witness mapping; not the existence of the original percentile/population/unit rule.',
        'old_888_source_workload_or_resource_binding_transferred_to_joint': False,
        'bank_input_or_labels_file_opened': False, 'formal_runtime_or_financial_grant': False})
    all_rows = []
    summaries = []
    field_keys = set()
    csv_cache = {}
    for arm_input in inputs['arms']:
        arm = arm_input['arm']
        gateway = Path(inputs['batch_root']) / arm / 'gateway'
        registered = by_receipt[str(gateway / 'receipt.json')]
        assert registered['actual_client_requests_exported'] == arm_input['expected_count']
        receipt = read(gateway / 'receipt.json', registered['receipt_sha256'])
        assert receipt['concurrency'] == 32 and receipt['dispatch_seconds'] == 60
        audit_path = gateway / 'requests-audited.json'
        native_path = gateway / 'aiperf/profile_export.jsonl'
        aggregate_path = gateway / 'aiperf/profile_export_aiperf.json'
        audited = read(audit_path, arm_input.get('audit_sha256'))
        aggregate = read(aggregate_path, registered['aggregate_sha256'])
        native_bytes = raw(native_path)
        native = {}
        for line in native_bytes.decode('utf-8-sig').splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            identity = row['metadata']['x_request_id']
            assert identity and identity not in native, (arm, 'duplicate native ID')
            # Keep only metadata/metric fields; raw content/answers are never exported.
            native[identity] = {'metadata': row['metadata'], 'metrics': row['metrics'],
                                'http_status': row.get('trace_data', {}).get('response_status_code')}
            field_keys.update(row['metrics'])
        audit_by_id = {row['client_request_id']: row for row in audited}
        assert len(audit_by_id) == len(audited) == len(native) == arm_input['expected_count']
        assert set(audit_by_id) == set(native)
        recomputed_ref = arm_input['recomputed_csv']
        recomputed = {}
        if recomputed_ref:
            csv_path = recomputed_ref['path']
            if csv_path not in csv_cache:
                text = raw(Path(csv_path), recomputed_ref.get('sha256')).decode('utf-8-sig')
                csv_cache[csv_path] = list(csv.DictReader(io.StringIO(text)))
            for row in csv_cache[csv_path]:
                if row[recomputed_ref['arm_column']] != arm:
                    continue
                identity = row[recomputed_ref['id_column']]
                assert identity not in recomputed, (arm, 'duplicate recomputed ID')
                recomputed[identity] = row
            assert set(recomputed) == set(native), (arm, 'recomputed population differs')
        counts = collections.Counter({prefix + state: 0
            for prefix in ['receive_tpot_', 'native_itl_', 'recomputed_itl_']
            for state in ['VALID_NONNEGATIVE', 'NULL_OR_MISSING', 'INVALID']})
        units = collections.defaultdict(collections.Counter)
        for identity, row in audit_by_id.items():
            n = native[identity]
            m = n['metrics']
            hit = row.get('correct_l3_hit') is True
            origin = row.get('generated_origin') is True
            category = 'AUDITED_CORRECT_L3_REPLAY' if hit else 'AUDITED_ORIGIN' if origin else 'UNCLASSIFIED'
            counts['all_requests'] += 1
            counts[category] += 1
            counts['overlap_replay_origin_flags'] += hit and origin
            failed = row.get('success') is not True or row.get('http_status') != 200
            counts['audit_failed'] += failed
            counts['audit_cancelled'] += row.get('cancelled') is True
            counts['audit_nonempty_error'] += bool(row.get('error'))
            counts['audit_wrong_reuse'] += row.get('wrong_reuse') is True
            counts['audit_incomplete_done'] += row.get('done') is not True
            counts['audit_invalid_sse_rows'] += bool(row.get('invalid_sse_packets'))
            counts['audit_invalid_delta_role_rows'] += bool(row.get('invalid_delta_role_packets'))
            counts['native_cancelled'] += n['metadata'].get('was_cancelled') is True
            counts['native_non200'] += n['http_status'] != 200
            receive = row.get('receive_tpot_ms')
            state = metric_state(receive)
            counts['receive_tpot_' + state] += 1
            counts[category + '_receive_tpot_' + state] += 1
            itl, itl_unit = metric(n, 'inter_token_latency')
            decode, decode_unit = metric(n, 'decode_duration')
            output, output_unit = metric(n, 'output_token_count')
            counts['native_itl_' + metric_state(itl)] += 1
            counts[category + '_native_itl_zero'] += itl == 0
            counts[category + '_native_decode_zero'] += decode == 0
            counts[category + '_single_content_event'] += row.get('content_events') == 1
            counts[category + '_output_units_16'] += row.get('output_units') == 16
            counts['native_output_matches_audit_units_value'] += output == row.get('output_units')
            units['native_inter_token_latency'][str(itl_unit)] += 1
            units['native_decode_duration'][str(decode_unit)] += 1
            units['native_output_token_count'][str(output_unit)] += 1
            formula_match = (valid(decode) and valid(output) and output > 1 and valid(itl)
                             and math.isclose(itl, decode / (output - 1), rel_tol=1e-9, abs_tol=1e-12))
            counts['native_itl_equals_decode_over_output_minus_one_observed_not_contract'] += formula_match
            recomputed_itl = None
            if recomputed_ref:
                cell = recomputed[identity][recomputed_ref['itl_column']]
                recomputed_itl = float(cell) if cell not in ['', 'null', 'None'] else None
                counts['recomputed_matched'] += 1
                counts[category + '_recomputed_itl_zero'] += recomputed_itl == 0
                counts['recomputed_itl_' + metric_state(recomputed_itl)] += 1
                counts['recomputed_itl_equals_native_itl'] += (valid(itl) and valid(recomputed_itl)
                    and math.isclose(itl, recomputed_itl, rel_tol=1e-9, abs_tol=1e-12))
            all_rows.append({'arm': arm, 'client_request_id': identity,
                'gateway_request_id': row.get('gateway_request_id'), 'category_as_audited': category,
                'audit_http_status': row.get('http_status'), 'audit_success': row.get('success'),
                'audit_cancelled': row.get('cancelled'), 'audit_nonempty_error': bool(row.get('error')),
                'audit_correct_l3_hit': hit, 'audit_wrong_reuse': row.get('wrong_reuse'),
                'content_events': row.get('content_events'), 'audit_output_units': row.get('output_units'),
                'audit_receive_tpot_ms': receive, 'audit_receive_tpot_state': state,
                'native_inter_token_latency_value': itl, 'native_inter_token_latency_unit': itl_unit,
                'native_decode_duration_value': decode, 'native_decode_duration_unit': decode_unit,
                'native_output_token_count_value': output, 'native_output_token_count_unit': output_unit,
                'native_formula_equality_observed': formula_match,
                'recomputed_itl_ms': recomputed_itl,
                'recomputed_mapping_state': 'EXACT_ID_JOINED' if recomputed_ref else 'EXACT_CSV_SOURCE_PENDING',
                'formal_TPOT_normalized_value': None,
                'formal_TPOT_state': 'UNKNOWN_FINAL_NATIVE_SCHEMA_ADAPTER_NOT_BOUND_TO_LOCKED_RULE'})
        summaries.append({'arm': arm, 'actual_old_engineering_profile': {'concurrency': 32, 'issue_seconds': 60},
            'same_ID_population_bijection': True, 'counts': dict(counts),
            'native_export_identity': {'schema_version': aggregate.get('schema_version'),
                'aiperf_version': aggregate.get('aiperf_version')},
            'actual_source_refs': [{'path': str(p), **PINS[str(p)]}
                for p in [gateway / 'receipt.json', audit_path, native_path, aggregate_path]] + (
                [{'path': recomputed_ref['path'], **PINS[recomputed_ref['path']]}] if recomputed_ref else []),
            'native_field_units_as_exported': {key: dict(c) for key, c in units.items()},
            'aggregate_request_count': aggregate['request_count'],
            'aggregate_inter_token_latency_count': aggregate['inter_token_latency']['count'],
            'aggregate_is_complete': aggregate['is_complete'],
            'recomputed_csv_verification': 'EXACT_ID_JOINED' if recomputed_ref else 'PENDING_EXACT_SOURCE',
            'formal_TPOT_valid_row_count': None, 'formal_TPOT_status': 'UNKNOWN_NO_FORMAL_MAPPING_FROZEN'})
    totals = collections.Counter()
    for summary in summaries:
        totals.update(summary['counts'])
    assert totals['all_requests'] == 5012 and totals['AUDITED_CORRECT_L3_REPLAY'] == 1725 and totals['AUDITED_ORIGIN'] == 3287
    assert totals['AUDITED_CORRECT_L3_REPLAY_receive_tpot_NULL_OR_MISSING'] == 1725
    assert totals['AUDITED_CORRECT_L3_REPLAY_native_itl_zero'] == 1725
    write('SAME-ID-FIELD-REVIEW.json', {'status': 'OBSERVED_NATIVE_FIELDS_VERIFIED_FORMAL_TPOT_UNKNOWN',
        'arms': summaries, 'totals': dict(totals),
        'observed_native_metric_keys': sorted(field_keys),
        'explicit_TPOT_named_native_keys': sorted(k for k in field_keys if 'tpot' in k.lower() or 'per_output_token' in k.lower()),
        'reuse_correctness_scope': 'Existing auditor flags only; no new semantic answer/gold or private-label verification.',
        'recomputed_claim_is_verified_here': all(a['recomputed_csv'] for a in inputs['arms']),
        'merged_CSV_population': sum(len(v) for v in csv_cache.values()),
        'CSV_selection': 'Only the three preregistered R0 arms; other arms are outside this audit, not filtered failures.',
        'original_rule_source_status': 'SUPPLIED_AND_VERIFIED; see ORIGINAL-CONTRACT-BINDING.json',
        'formal_metric_coverage': {'qualified_rows': None, 'missing_rows': None, 'invalid_rows': None,
            'reason': 'Formal source-field mapping is unbound; do not mislabel all observed ITL values as formal TPOT or all 5012 rows as failed.'},
        'formal_TPOT': 'UNKNOWN; neither audited null nor native ITL by name alone establishes the formally adjudicated metric',
        'formal_PASS': False})
    with (ROOT / 'REQUEST-FIELD-MAPPING.csv').open('w', encoding='utf-8', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    write('SOURCE-PINS.json', {'pins': PINS,
        'source_hash_check': 'Before parsing and after audit; old raw files are not rewritten',
        'content_use': 'Allowlisted request IDs, flags, terminals, counts, metrics/units only. answer/gold_answer/prompt content neither used nor exported.',
        'bank_private_labels_792_live_ledger_or_service_read_or_started': False})
    for path, info in PINS.items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == info['sha256'], path
    print(json.dumps({'status': 'PASS_OFFLINE_FIELD_AUDIT_ONLY', 'totals': dict(totals),
        'source_pins': len(PINS), 'formal_TPOT': 'UNKNOWN',
        'recomputed_CSV_verified': all(a['recomputed_csv'] for a in inputs['arms']),
        'original_contract_supplied': contract is not None}, ensure_ascii=True))


if __name__ == '__main__':
    main()
