"""Read sealed metadata only; write an unexecuted proposal in this directory."""
import collections
import hashlib
import json
import re
from pathlib import Path

OUT = Path(__file__).resolve().parent
BASE = OUT.parent
FIN = BASE / 'finance'
SUP = BASE / 'finance-resource-ticket-supplement-01'
STATUS = 'PROPOSED_SETTLEMENT_NOT_EXECUTED'
PINS = {}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, expected=None):
    raw = path.read_bytes()
    digest = sha(raw)
    if expected is not None:
        assert digest == expected, str(path)
    PINS[str(path)] = digest
    return json.loads(raw.decode('utf-8-sig'))


def write(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def norm(value):
    return re.sub('/+', '/', str(value).replace('\\', '/')).casefold()


def uid(*parts):
    # Reproduce only the old register's derived identity, never replay its ledger.
    return sha(json.dumps(parts, ensure_ascii=True, sort_keys=True).encode())[:24]


def command_owner(row):
    path = norm(row['source_path'])
    for token, owner in [('/build-minimal-v12/', 'FINAL-BUILD'),
                         ('/memo/checks-01/', 'MEMO-01'),
                         ('/memo/checks-02/', 'MEMO-02'),
                         ('/development-drain-v12/', 'ROOT01'),
                         ('/analysis/mock-stream-go-01/', 'MOCK03')]:
        if token in path:
            return owner
    return 'ROOT-OTHER-GO'


SKIP = {'source_files', 'source_sha256', 'files_sha256', 'source_map', 'rows',
        'observations', 'observations_sha256', 'commands', 'command', 'args',
        'reused_passed_checks', 'ticket', 'grant', 'source'}
CLOCK = re.compile(r'(^|_)(unix|unix_ns|at_utc|started|finished|ended|begin|end|released|returned|elapsed|duration|seconds|signal_start|exit_time)($|_)', re.I)
IDENTITY = {'run', 'run_id', 'request', 'session_id', 'session_nonce', 'event_id',
            'driver_pid', 'pid', 'aiperf_pid', 'mock_pid', 'state', 'status'}


def observations(value, pointer='', depth=0):
    """Field-level observations, not invented intervals or billable seconds."""
    if depth > 8:
        return []
    out = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in SKIP:
                continue
            ptr = pointer + '/' + key.replace('~', '~0').replace('/', '~1')
            if isinstance(child, (dict, list)):
                out.extend(observations(child, ptr, depth + 1))
            elif key in IDENTITY or CLOCK.search(key):
                if key in IDENTITY:
                    kind = 'RECORDED_IDENTITY_OR_STATE_NOT_FINANCIAL_EVENT'
                elif any(s in key.lower() for s in ['budget', 'limit', 'timeout', 'max_', 'issue', 'cap', 'grace', 'not_before', 'expires']):
                    kind = 'CONFIGURED_BOUND_NOT_ACTUAL_BILLING_CLOCK'
                elif key.endswith('unix_ns'):
                    kind = 'RECORDED_UNIX_NANOSECONDS'
                elif key.endswith('unix') or key in ['begin_unix', 'end_unix']:
                    kind = 'RECORDED_UNIX_SECONDS_OBSERVATION'
                elif key in ['signal_start', 'exit_time', 'at_utc']:
                    kind = 'RECORDED_TIMESTAMP_WITH_SOURCE_CLOCK_DOMAIN'
                else:
                    kind = 'REPORTED_SCOPED_DURATION_OR_CLOCK_FIELD_NOT_FEE'
                out.append({'pointer': ptr, 'value': child, 'interpretation': kind})
    elif isinstance(value, list):
        for i, child in enumerate(value):
            out.extend(observations(child, pointer + '/' + str(i), depth + 1))
    return out


def recorded_spans(obs):
    grouped = collections.defaultdict(dict)
    for field in obs:
        parent, key = field['pointer'].rsplit('/', 1)
        if field['interpretation'] == 'RECORDED_UNIX_SECONDS_OBSERVATION':
            grouped[(field['source_id'], parent)][key] = field['value']
    out = []
    for (source_id, parent), fields in grouped.items():
        start_key = next((k for k in ['started_unix', 'begin_unix'] if k in fields), None)
        end_key = next((k for k in ['finished_unix', 'ended_unix', 'end_unix'] if k in fields), None)
        if start_key or end_key:
            out.append({'source_id': source_id, 'source_object_pointer': parent or '/',
                        'recorded_start_field': start_key, 'recorded_start': fields.get(start_key),
                        'recorded_end_field': end_key, 'recorded_end': fields.get(end_key),
                        'clock_definition': 'Exact exported object endpoints; source-scope work observation only. Missing endpoint remains UNKNOWN.',
                        'complete_billing_interval': False})
        for key in ['released_unix', 'returned_unix', 'finished_observation_unix']:
            if key in fields:
                out.append({'source_id': source_id, 'source_object_pointer': parent or '/',
                            'recorded_start': None, 'recorded_end_field': key, 'recorded_end': fields[key],
                            'clock_definition': 'Reported return/observation point only; not inferred full-window start or exact process-exit clock.',
                            'complete_billing_interval': False})
    return out


def compile_all():
    assert not (OUT / 'DELIVERY.json').exists(), 'Published proposal is immutable; create a separate supplement.'
    delivery = read(FIN / 'DELIVERY.json', '028073609d5ee026cbea0e56f266d23d18610b350b5a4969707d3d8166a0d164')
    manifest = read(FIN / 'FILES-SHA256.json', delivery['manifest_sha256'])
    supplement_delivery = read(SUP / 'DELIVERY.json', '6496fe3a56efcf95c6944a47fa0072c0c126abcefcc4c724d6cf73adff83b422')
    supplement_manifest = read(SUP / 'FILES-SHA256.json', supplement_delivery['manifest_sha256'])
    load = lambda name: read(FIN / name, manifest[name])
    indexes = [load(name) for name in sorted(manifest) if re.fullmatch(r'SOURCE-INDEX.*\.json', name)]
    sources = {row['source_id']: row for index in indexes for row in index['sources']}
    cache = {}

    def source_data(source_id):
        if source_id not in cache:
            src = sources[source_id]
            assert src['private_per_question_data'] is False
            rel = src['snapshot']
            assert manifest[rel] == src['sha256']
            cache[source_id] = read(FIN / rel, src['sha256'])
        return cache[source_id]

    def ref(source_id):
        row = sources[source_id]
        return {**{k: row[k] for k in ['source_id', 'path', 'sha256']},
                'sealed_snapshot': str(FIN / row['snapshot']),
                'snapshot_read_at': row['read_at_asia_shanghai']}

    table = load('FINAL-DECISION-TABLE.json')
    original = table['cases']
    gaps = load('PRECISE-GAPS-AND-OWNERS.json')
    arms_register = load('ATTEMPT-RUN-REGISTER.json')
    commands = load('COMMAND-REGISTER.json')
    signals = load('NESTED-SIGNAL-ATTRIBUTION.json')
    processes = load('SHARED-PROCESS-OWNERSHIP.json')
    canonical = load('CANONICAL-REPLAY.json')
    finance = load('FINANCIAL-DECISION.json')
    tickets = load('TICKET-WORK-LINKS.json')['links']
    supplement = read(SUP / 'SUPPLEMENT.json', supplement_manifest['SUPPLEMENT.json'])
    for name in ['sources/window-readonly-inventory-888-02.json', 'sources/RETURN.json', 'sources/DECISION-ENVELOPE.json']:
        read(SUP / name, supplement_manifest[name])
    gap_by_key = {g['decision_key']: (i, g) for i, g in enumerate(gaps, 1)}
    case_by_key = {c['decision_key']: c for c in original}
    assert len(case_by_key) == len(original) == 34
    assert len(gap_by_key) == len(gaps) == 29
    book_keys = {'CANONICAL', 'BOOK-unreserved', 'BOOK-protected', 'BOOK-C64_reserved', 'BOOK-active_reserved'}
    assert set(case_by_key) - set(gap_by_key) == book_keys

    # Original owning R13 files and actual user decision, without replacing ownership.
    bundle = source_data('source-0001')
    plan = source_data('source-0002')
    budget = source_data('source-0016')
    grant = source_data('machine-source-0006')
    actual_reply = source_data('machine-source-0008')
    actual_decision = source_data('machine-source-0009')
    approval_receipt = source_data('machine-source-0012')
    authority_graph = source_data('authority-source-0001')
    provider = sources['source-0018']
    # Python source is pinned by the sealed manifest; no imported owning controller.
    provider_bytes = (FIN / provider['snapshot']).read_bytes()
    assert sha(provider_bytes) == provider['sha256'] == grant['provider_sha256']
    PINS[str(FIN / provider['snapshot'])] = provider['sha256']
    assert grant['budget_plan_sha256'] == sources['source-0016']['sha256']
    assert grant['initial_ledger_sha256'] == canonical['source_sha256']
    assert grant['session_nonce'] == actual_reply['session_nonce'] == actual_decision['session_nonce']
    assert grant['is_template'] is False and grant['test_only'] is False
    bundle_root = Path(sources['source-0001']['path']).parent
    sealed_modules = {}
    for name in ['host_controller', 'financial_provider', 'profiles', 'restart_entry']:
        entry = bundle['legacy_sources'][name]
        copied = bundle_root / entry['copy']
        assert sha(copied.read_bytes()) == entry['sha256']
        PINS[str(copied)] = entry['sha256']
        sealed_modules[name] = {**entry, 'sealed_copy': str(copied)}
    owner = {'status': 'HISTORICAL_OWNING_CHAIN_PINNED_NOT_CURRENT_APPROVAL',
             'financial_signer': 'USER_ONLY', 'compiler_has_posting_or_signing_authority': False,
             'canonical_ledger_original': str(Path(budget['ledger']['path'])),
             'canonical_ledger_sha256': canonical['source_sha256'],
             'canonical_access_this_task': 'NOT_OPENED_NOT_REPLAYED; accepted cached register only',
             'owning_modules': sealed_modules,
             'actual_user_decision_refs': [ref(k) for k in ['machine-source-0006', 'machine-source-0008', 'machine-source-0009', 'machine-source-0012']],
             'historical_R13_binding': {k: grant[k] for k in ['session_nonce', 'package_sha256', 'provider_sha256', 'budget_plan_sha256', 'initial_ledger_sha256', 'decisions', 'execution_terms']},
             'historical_R13_state': 'CONSUMED_NOT_REUSABLE_AS_CURRENT_GRANT; no R13 debit inferred from old base ledger',
             'R14': finance['R14'], 'graph_ref': ref('authority-source-0001'),
             'historical_approval_receipt_status': approval_receipt['status'],
             'current_rule_status': 'UNKNOWN_UNBOUND; old grant covers its exact historical package only',
             'rules_as_frozen': finance['rules']}
    write('OWNING-AUTHORITY.json', owner)

    # Identify real explicit canonical IDs using the sealed line hash, not live ledger bytes.
    event_rows = []
    for event in canonical['event_index']:
        derived = uid('canonical-line', event['line'], event['line_sha256'])
        explicit = event['event_key'] != derived
        event_rows.append({**event,
                           'key_kind': 'ACTUAL_LEDGER_EVENT_ID' if explicit else 'DERIVED_AUDIT_LINE_KEY',
                           'actual_event_id': event['event_key'] if explicit else None,
                           'actual_event_locator': {'ledger_sha256': canonical['source_sha256'], 'line': event['line'], 'line_sha256': event['line_sha256']},
                           'clock_definition': 'ledger record timestamp; neither runtime start/end nor a billing-duration proof',
                           'settlement_status': 'HISTORICAL_LEDGER_FACT_ALREADY_ACCOUNTED_NOT_NEW'} )
    assert sum(x['actual_event_id'] is not None for x in event_rows) == 32
    write('POSTED-EVENT-REFERENCES.json', {'status': 'ACCEPTED_CACHE_REFERENCED_NOT_REPLAYED',
        'events': event_rows, 'charge_rows_as_frozen': canonical['charge_rows'],
        'cached_accepted_total_quota_seconds': canonical['charged_total_quota_seconds'],
        'new_charge': None, 'source': 'finance/CANONICAL-REPLAY.json',
        'charge_row_key_warning': 'Old charge_rows/event_index may use different derived keys for the same ledger line. Join on ledger SHA + line + line SHA, never add them as two charges.'})

    command_rows = []
    for c in commands:
        command_rows.append({**c, 'primary_decision_key': command_owner(c),
            'key_kind': 'DERIVED_AUDIT_COMMAND_KEY_NOT_FINANCIAL_EVENT_ID',
            'actual_event_id': None,
            'actual_execution_locator': {'source_path': c['source_path'], 'source_sha256': c['source_sha256'], 'command_index': c['command_index'], 'name': c['name']},
            'measurement_start': c['actual_started_unix'], 'measurement_end': c['actual_finished_unix'],
            'clock_definition': 'Recorded command start/finish if present, plus separately reported command elapsed. Missing endpoint stays null; start+elapsed is not exported finish.',
            'full_lifecycle_billing_clock': None, 'accounting_class': 'UNPOSTED_RULE_SCOPE_UNPROVEN',
            'parent_elapsed_includes_helpers': True, 'proposal_delta_quota_seconds': None})
    write('COMMAND-PRIMARY-OWNERSHIP.json', command_rows)
    memo02 = source_data('delta-source-0131')
    memo01 = source_data('delta-source-0130')
    assert len(memo02['results']) == 1 and len(memo02['reused_passed_checks']) == 10
    assert memo02['reused_receipt_sha256'] == sources['delta-source-0130']['sha256']
    assert all(row in memo01['results'] for row in memo02['reused_passed_checks'])
    write('REUSED-CHECK-EXCLUSIONS.json', {'decision_key': 'MEMO-02', 'new_command_records': 1,
        'prior_checks_referenced_not_executed_again': 10,
        'reused_records': memo02['reused_passed_checks'], 'prior_owner': 'MEMO-01',
        'prior_source': ref('delta-source-0130'), 'current_source': ref('delta-source-0131'),
        'extra_charge_for_references': 'NOT_APPLICABLE_REFERENCE_ONLY; not a financial refund'})

    arm_owner = {key: 'RUN-' + group for group, d in arms_register['groups'].items() for key in d['event_keys']}
    arm_rows = []
    for a in arms_register['arms']:
        arm_rows.append({**a, 'primary_decision_key': arm_owner[a['event_key']],
            'key_kind': 'DERIVED_AUDIT_ARM_KEY_NOT_FINANCIAL_EVENT_ID', 'actual_event_id': None,
            'actual_run_locator': {'artifact_directory': a['actual_artifact_directory'], 'receipt_path': a['receipt_path'], 'started_unix': a['started_unix'], 'aiperf_pid': a['aiperf_pid']},
            'measurement_start': a['started_unix'], 'measurement_end': a['receipt_finished_unix'],
            'clock_definition': a['wall_limit'],
            'settlement_measurement_start': None, 'settlement_measurement_end': None,
            'accounting_class': 'UNPOSTED_RULE_SCOPE_UNPROVEN', 'proposal_delta_quota_seconds': None})
    write('NATIVE-ATTEMPT-EVIDENCE.json', arm_rows)

    signal_rows = []
    for s in signals:
        e2e = '/e2e/versions/' in norm(s['parent_path'])
        matches = [c['event_key'] for c in command_rows if norm(s['parent_path']).startswith(norm(c['parent_key']) + '/') and c['primary_decision_key'] == 'ROOT01']
        assert e2e or len(matches) == 1
        signal_rows.append({**s, 'primary_decision_key': 'E2E888' if e2e else 'ROOT01',
            'parent_command_audit_keys': matches,
            'key_kind': 'DERIVED_AUDIT_CHILD_KEY_NOT_FINANCIAL_EVENT_ID',
            'clock_definition': 'signal dispatch to observed child exit only; not full child lifetime and not additional parent wall',
            'accounting_class': 'INCLUDED_IN_PARENT_NONADDITIVE', 'separate_charge_requested': False,
            'proposal_delta_quota_seconds': None})
    write('SIGNAL-PARENT-OWNERSHIP.json', signal_rows)

    # Shared dependencies are owned by the original scope once, never spread across arms.
    shared_nodes = []
    process_rows = []
    for scope, subset in sorted(collections.defaultdict(list, {scope: [p for p in processes if p['execution_scope'] == scope] for scope in {p['execution_scope'] for p in processes}}).items()):
        candidates = sorted({a['primary_decision_key'] for a in arm_rows if norm(a['receipt_path']).startswith(scope + '/')})
        parents = [a['event_key'] for a in arm_rows if norm(a['receipt_path']).startswith(scope + '/')]
        if '/holdout/native/runs/native-v7-yaml-02' in scope:
            candidates = ['HOLDOUT1272']
        elif '/holdout/native/runs/native-v7-01' in scope:
            candidates = ['HOLDOUT-FAIL']
        elif '/service/mock-stream-native-v12-01' in scope:
            candidates = ['MOCK03']
        node = 'PROPOSAL-SCOPE-' + uid(scope)
        shared_nodes.append({'proposal_scope_id': node, 'key_kind': 'PROPOSAL_REFERENCE_ONLY_NOT_EVENT_OR_NONCE',
            'original_execution_scope': scope, 'linked_decision_keys': candidates,
            'linked_native_arm_audit_keys': parents,
            'attribution': 'ORIGINAL_SCOPE_ONCE_NONADDITIVE' if candidates else 'ORIGINAL_SCOPE_KNOWN_PARENT_RUN_UNPROVEN',
            'process_identity_records': len(subset), 'separate_charge_requested': False,
            'full_scope_start': None, 'full_scope_end': None,
            'clock_definition': 'Individual identity/closure evidence does not certify a full shared-window billing interval'})
        for process in subset:
            process_rows.append({**process, 'proposal_parent_scope_id': node,
                'linked_decision_keys': candidates, 'linked_native_arm_audit_keys': parents,
                'key_kind': 'DERIVED_PROCESS_IDENTITY_RECORD_NOT_INVOICE_OR_CERTIFIED_UNIQUE_PHYSICAL_PROCESS',
                'accounting_class': 'PARENT_SCOPE_NONADDITIVE_ATTRIBUTION; BILLING_IDENTITY_UNPROVEN',
                'measurement_start': process['recorded_start'], 'measurement_end': process['actual_exit_timestamp'],
                'clock_definition': 'Only exported process creation/exit clocks; missing endpoint remains UNKNOWN. PID alone is insufficient across runs.',
                'proposal_delta_quota_seconds': None})
    write('SHARED-SCOPE-OWNERSHIP.json', {'scope_nodes': shared_nodes, 'process_identity_records': process_rows,
        'not_additive': True, 'missing_prime_count': None, 'current_separate_charge': None})

    rows = []
    alignment = []
    pending = []
    details = []
    for i, case in enumerate(original, 1):
        key = case['decision_key']
        is_book = key in book_keys
        is_plan = key == 'OLD-FINITE'
        gap_index, old_gap = gap_by_key.get(key, (None, None))
        needed = list(old_gap['needed']) if old_gap else []
        resolved = []
        if key == 'RESOURCE-READ01':
            resolved = [s for s in needed if s.startswith('原始完整资源票内容的可审阅路径')]
            assert len(resolved) == 1
            needed = [s for s in needed if s not in resolved]
        alignment.append({'decision_row': i, 'decision_key': key, 'original_gap_row': gap_index,
                          'gap_key': key if old_gap else None,
                          'state': 'NOT_APPLICABLE_BOOK_FACT' if is_book else 'MATCHED_ORIGINAL_GAP_ROW',
                          'resolved_in_new_view_only': resolved, 'remaining_items': needed})
        if old_gap:
            pending.append({**old_gap, 'original_gap_row': gap_index, 'needed': needed,
                            'resolved_in_new_view_only': resolved,
                            'resource_ticket_evidence': supplement['sources'] if resolved else None,
                            'user_approval_is_not_requested_for_missing_metadata': True})
        crows = [c for c in command_rows if c['primary_decision_key'] == key]
        arows = [a for a in arm_rows if a['primary_decision_key'] == key]
        srows = [s for s in signal_rows if s['primary_decision_key'] == key]
        scope_ids = [s['proposal_scope_id'] for s in shared_nodes if key in s['linked_decision_keys']]
        evidence = [ref(e['source_id']) for e in case['evidence']]
        raw_obs = []
        for e in case['evidence']:
            # Book facts need no raw ledger read, and source code is not JSON.
            if is_book or not e['path'].lower().endswith('.json'):
                continue
            data = source_data(e['source_id'])
            raw_obs.extend({'source_id': e['source_id'], **o} for o in observations(data))
        if is_book:
            classification = 'ALREADY_POSTED_CANONICAL' if key == 'CANONICAL' else 'HISTORICAL_BOOK_BUCKET_NOT_NEW_LIABILITY'
            clock = 'NOT_APPLICABLE_BOOK_FACT'
            raw_obs = []
        elif is_plan:
            classification, clock = 'HISTORICAL_PLAN_RULE_ONLY_NO_ACTUAL_RUN', 'NOT_APPLICABLE_PLAN_REFERENCE'
        elif key in ['SIGNAL-CHILDREN', 'PRIME-SHARED']:
            classification, clock = 'NONADDITIVE_PARENT_REFERENCE', 'CHILD_OR_SCOPE_CLOCKS_ONLY_FULL_BILLING_CLOCK_UNPROVEN'
        else:
            classification, clock = 'UNPOSTED_RULE_SCOPE_UNPROVEN', 'RECORDED_OBSERVATIONS_ONLY_FULL_SETTLEMENT_CLOCK_UNPROVEN'
        identities = [o for o in raw_obs if o['interpretation'] == 'RECORDED_IDENTITY_OR_STATE_NOT_FINANCIAL_EVENT']
        row = {'proposal_row_id': 'PROPOSAL-SETTLEMENT-01-' + str(i).zfill(2),
               'key_kind': 'PROPOSAL_ROW_ID_NOT_ACTUAL_EVENT_OR_NONCE',
               'decision_key': key, 'title': case['title'], 'status': STATUS,
               'accounting_class': classification, 'original_disposition': case['disposition'],
               'actual_event_or_run_references': {'native_arm_audit_keys': [a['event_key'] for a in arows],
                    'command_audit_keys': [c['event_key'] for c in crows],
                    'recorded_source_identity_fields': identities,
                    'actual_work_source_locators': ([] if is_book or is_plan else [
                        {'original_record_path': e['path'], 'record_sha256': e['sha256'],
                         'scope': 'Original exported record; use its recorded run/request/PID and source path together. A source_id is an audit reference, not a new event ID.'}
                        for e in case['evidence']]),
                    'actual_financial_event_id': None,
                    'canonical_event_reference_file': 'POSTED-EVENT-REFERENCES.json' if key == 'CANONICAL' else None,
                    'derived_keys_are_not_actual_financial_event_ids': True},
               'measurement_clock_definition': clock,
               'recorded_measurement_spans': [
                   {'audit_key': a['event_key'], 'actual_run_locator': a['actual_run_locator'],
                    'recorded_start': a['measurement_start'], 'recorded_end': a['measurement_end'],
                    'reported_span_seconds': a['receipt_span_seconds'],
                    'clock_definition': a['clock_definition'], 'complete_billing_interval': False}
                   for a in arows] + [
                   {'audit_key': c['event_key'], 'actual_execution_locator': c['actual_execution_locator'],
                    'recorded_start': c['measurement_start'], 'recorded_end': c['measurement_end'],
                    'reported_elapsed_seconds': c['recorded_elapsed_seconds'],
                    'clock_definition': c['clock_definition'], 'complete_billing_interval': False}
                   for c in crows] + (recorded_spans(raw_obs) if not is_plan else []) + ([
                   {'source_id': 'final-source-0010', 'recorded_start': case['facts']['first_sample_unix'],
                    'recorded_end': case['facts']['last_sample_unix'],
                    'clock_definition': 'First-to-last RAM sampling points only; not the scanner/full-window billing interval.',
                    'complete_billing_interval': False}] if key == 'RESOURCE-READ01' else []),
               'recorded_measurement_evidence': {'native_file': 'NATIVE-ATTEMPT-EVIDENCE.json' if arows else None,
                    'command_file': 'COMMAND-PRIMARY-OWNERSHIP.json' if crows else None,
                    'source_observation_file': 'ROW-WORK-EVIDENCE.json', 'source_observation_key': key},
               'settlement_measurement_start': None, 'settlement_measurement_end': None,
               'shared_scope_proposal_references': scope_ids,
               'signal_child_audit_keys_included_in_parent': [s['event_key'] for s in srows],
               'nonadditive_reference_details': ('SIGNAL-PARENT-OWNERSHIP.json' if key == 'SIGNAL-CHILDREN' else 'SHARED-SCOPE-OWNERSHIP.json' if key == 'PRIME-SHARED' else None),
               'original_facts': case['facts'], 'source_evidence': evidence,
               'source_provider': case['source_provider'], 'settlement_owner': case['settlement_owner'],
               'owning_authority': 'OWNING-AUTHORITY.json; original R13 chain retained, no replacement accountant/controller',
               'original_gap_row': gap_index, 'remaining_needed': needed,
               'resolved_in_new_view_only': resolved,
               'proposed_new_charge_quota_seconds': None, 'proposed_monetary_amount': None, 'currency': None,
               'ledger_write_performed': False, 'refund_performed': False, 'funding_transfer_performed': False}
        rows.append(row)
        details.append({'decision_key': key, 'clock_status': clock,
                        'recorded_source_observations': raw_obs,
                        'original_fact_clock_and_identity_fields': observations(case['facts']),
                        'actual_clock_end_not_inferred_from_elapsed_or_mtime': True,
                        'unknown_full_clock_is_not_zero_cost': True})
    write('PROPOSED-SETTLEMENT-TABLE.json', {'status': STATUS, 'label': '拟核销、未执行',
        'work_event_cutoff_asia_shanghai': delivery['work_event_cutoff_asia_shanghai'],
        'new_runtime_after_cutoff_included': False, 'rows': rows,
        'new_charge_total': None, 'new_monetary_total': None,
        'unposted_is_relative_to': canonical['source_sha256'],
        'ledger_absence_is_not_global_never_charged_proof': True})
    write('DECISION-GAP-INDEX.json', {'decision_rows': 34, 'original_gap_rows': 29,
        'alignment': alignment, 'original29_unchanged': True,
        'resource_ticket_only_one_item_closed_no_financial_gate_closed': True})
    write('PENDING-ITEM-VIEW.json', {'status': 'NEW_VIEW_ORIGINAL_SNAPSHOT_UNCHANGED', 'rows': pending})
    write('ROW-WORK-EVIDENCE.json', details)
    write('MACHINE-TICKET-REFERENCES.json', {'links_as_frozen': tickets,
        'supplement_resource_ticket': supplement['sources'],
        'rule': 'Machine ticket proves only its precise permission; maximum/expiry/claim/return do not set financial debit or full billing duration.'})

    future_arms = []
    for phase in plan['phases']:
        if phase['role'] not in ['D', 'G']:
            continue
        c32 = phase['concurrency'] == 32
        future_arms.append({'proposal_phase_id': 'PROPOSED-' + phase['phase_id'],
            'key_kind': 'UNISSUED_PROPOSAL_NOT_ACTUAL_EVENT_OR_NONCE', 'role': phase['role'],
            'concurrency': phase['concurrency'], 'issue_seconds': phase['issue_seconds'],
            'grace_seconds': 120, 'workers': 4 if c32 else 8,
            'record_processors': 2 if c32 else 4, 'request_cap': 48000 if c32 else 6000,
            'fresh_independent_restart': True, 'planned_prime_requests_outside_measured_denominator': 4,
            'actual_start': None, 'actual_end': None, 'actual_prime_requests': None,
            'proposed_current_charge_quota_seconds': None, 'currency_amount': None,
            'legacy_reference_fee_quota_seconds_not_new_approval': phase['legacy_reference_fee_seconds'],
            'budget_pool': 'NEW_C32_SCOPE_PENDING_OWNING_RULE' if c32 else 'C64_SEPARATE_ORIGINAL_PROTECTED_OBLIGATION',
            'status': 'PROPOSED_NOT_RUN_NO_WINDOW_GRANTED', 'retry': False})
    write('FUTURE-MEASUREMENT-PLAN.json', {'status': STATUS,
        'sources': [ref('source-0001'), ref('source-0002'), ref('source-0016')],
        'owning_profile_source': sealed_modules['profiles'],
        'current_product_scope': '891 independent E2E qualification belongs to its owner; 888 historical tests do not qualify 891',
        'candidate_G_sha256': bundle['G_config_sha256'],
        'backend_topology_reference': plan['topology'],
        'model_alias': 'DeepSeek33BV3; same two frozen Mock profiles; no real-model claim',
        'arms': future_arms, 'C32_pair_order': ['DG', 'GD', 'DG'],
        'C32_each_pair_gate': plan['gates'],
        'C64_original_obligation': {'concurrency': 64, 'order': ['D', 'G'], 'issue_seconds_each': 60,
            'protected_book_quota_seconds': 1030, 'source': 'R13 profiles.py SPECS[64], budget.C64_reserved_before',
            'not_C32_pair_substitute': True, 'cannot_transfer_to_C32': True,
            'current_spendable_or_new_authorized_amount': None},
        'planned_finite_offsets_not_actual_clocks': plan['clocks_from_actual_legacy_worker'],
        'metering_before_future_execution': ['Bind current product/source/config/nonce/provider/rule and exact parent scope by owning authority.',
            'Record actual startup, prime, issue, full native end, drain, service stop and actual window return with monotonic and UTC clock definitions.',
            'Collect process-instance identity and dependency parent once; no summed shared uptime or extra child signal.',
            'Record actual provider usage only if a billable provider is used.'],
        'old9800_and230': 'HISTORICAL_ONLY_NOT_NEW_APPROVAL_OR_CURRENT_SHORTFALL',
        'failure_policy': plan['failure_policy'],
        'missing_money_rate_blocks_891_preparation': False,
        'this_proposal_grants_runtime_or_purchase': False})

    providers = collections.defaultdict(list)
    for gap in pending:
        providers[gap['source_provider']].append({'decision_key': gap['decision_key'], 'needed': gap['needed']})
    write('CONSOLIDATED-SOURCE-REQUESTS.json', {
        'route_all_requests_via': '验证与验收组长 01a1d4a5-a285-7a91-ba62-c3b0d6c07853',
        'no_new_collection_or_reexecution_requested': True,
        'owning_financial_rule_request': {'responsible': 'Original owning ledger/controller financial authority, identity confirmed via lead/coordinator',
            'exact_missing_document': 'An explicit applicability/scope/unit/activation-and-stop-boundary/funding mapping for each currently unposted decision and actual run locator, signed/issued by the owning authority. Original R13 files do not cover new package work.',
            'missing_old_clocks': 'Supply existing original lifecycle/prime/process-instance records if they exist; otherwise affirm unavailable. Do not manufacture endpoints or rerun workloads.'},
        'provider_groups': [{'source_provider': k, 'requests': v} for k, v in providers.items()],
        'currency_request_only_if_actual_supplier_cost_needs_settlement': {
            'status': 'UNKNOWN_NO_CURRENCY_COST_RULE_BOUND', 'responsible': 'Actual contracted supplier/account owner through lead',
            'required': ['actual supplier/account and billable scope', 'currency and effective rate card or signed contract',
                         'usage/invoice records tied to actual runs', 'minimum increment/rounding and billing boundary'],
            'blocks_891_preparation': False},
        'resource_full_ticket_request': 'CLOSED_BY_SEALED_SUPPLEMENT_DO_NOT_REQUEST_AGAIN',
        'current_actual_user_financial_decisions_required': [],
        'reason_no_current_user_decision': 'This is evidence/proposal preparation only; no purchase, charge, transfer or new runtime is being executed.',
        'conditional_later_user_decisions': ['If actual new spending or protected-budget transfer is proposed, first provide a concrete owning-rule-bound amount or proven interval, exact scope and funding source; request that actual user decision last.'],
        'no_blanket_approval_requested': True})

    counts = {'decisions': len(rows), 'original_gaps': len(gaps), 'book_rows': len(book_keys),
              'native_attempts': len(arm_rows), 'native_full_exports': sum(a['native_export_complete'] for a in arm_rows),
              'known_same_layer_native_requests': sum(a['actual_client_requests_exported'] or 0 for a in arm_rows),
              'command_records': len(command_rows), 'command_primary_owners': dict(collections.Counter(c['primary_decision_key'] for c in command_rows)),
              'signal_children': len(signal_rows), 'signal_parent_owners': dict(collections.Counter(s['primary_decision_key'] for s in signal_rows)),
              'shared_identity_records': len(process_rows), 'shared_scope_nodes': len(shared_nodes),
              'process_rows_with_exported_start': sum(p['recorded_start'] is not None for p in process_rows),
              'process_rows_with_exported_exit': sum(p['actual_exit_timestamp'] is not None for p in process_rows),
              'canonical_cached_events': len(event_rows), 'canonical_explicit_event_ids': 32,
              'canonical_cached_charge_rows': len(canonical['charge_rows']), 'cached_charged_quota_seconds_not_recomputed': 66072}
    write('RESULT.json', {'status': STATUS, 'label': '拟核销、未执行', 'counts': counts,
        'ledger_writes': 0, 'refunds': 0, 'funding_transfers': 0, 'new_machine_runs': 0,
        'current_new_quota_charge': None, 'current_monetary_charge': None, 'current_spendable_balance': None,
        '891_preparation_waits_for_currency': False, 'actual_user_financial_decisions_now': [],
        'original_finance_delivery_sha256': PINS[str(FIN / 'DELIVERY.json')],
        'original_resource_supplement_delivery_sha256': PINS[str(SUP / 'DELIVERY.json')]})
    write('INPUT-PINS.json', {'scope': 'Only sealed metadata actually read; not a new inventory or reseal of old1074+7.',
        'work_cutoff': delivery['work_event_cutoff_asia_shanghai'], 'pins': PINS,
        'live_ledger_opened_or_replayed': False, 'private_questions_or_GT_read': False,
        'old_sources_written': False})
    lines = ['# 拟核销、未执行', '',
        '本表仅引用已封存财务元数据，未重放旧账本、采集新运行、记账、退款或转拨。',
        '原财务1074文件及资源票补充7文件保持原件；数据事件截止2026-11-13 21:14:21.073135+08:00。', '',
        '|项|判定键|归类|原缺口行|命令/原生尝试|', '|---|---|---|---|---|']
    for i, row in enumerate(rows, 1):
        refs = row['actual_event_or_run_references']
        lines.append(f"|{i}|{row['decision_key']}|{row['accounting_class']}|{row['original_gap_row'] or '不适用'}|{len(refs['command_audit_keys'])}/{len(refs['native_arm_audit_keys'])}|")
    lines += ['', '80条命令记录仅作唯一归属索引，不等于80笔收费。Root01=8、最终构建=3、Mock03=3、memo01=11、memo02=1、其他Go=54。memo02另引用10条已通过记录，不作新执行。',
        '12条signal子记录归入Root01的8条和E2E888的4条；335条进程身份记录按原scope一次归属，不是335笔账单或已证明的335个唯一物理进程。',
        '55次原生尝试、54份完整导出、84872条同层请求只作计量证据，缺失HTTP/prime及完整计费时钟保持UNKNOWN。',
        'canonical 66072为原已接受账面事实，本轮未复算。8540/10758/C641030/active0为旧账桶，不是新资金批准。',
        '资源票原件缺口仅在新待补视图关闭；原29行保留，财务适用规则缺口仍在。',
        'C32六臂各600秒按DG/GD/DG逐对40%/30%，冲刺50%/40%；C64两臂各60秒与专项1030单列。上述为未执行准备。',
        '891由E2E拥有者独立准备/定向资格验证，888历史通过不继承；缺货币费率不阻塞已授权准备。',
        '当前没有需用户签发的扣款/采购/转拨决定。未来发生实际支出或保护预算转拨时，先补齐具体范围、金额依据及资金来源，再交真实用户决定。', '',
        '复核入口：python -B verify_proposal.py；不运行原finance脚本。']
    (OUT / 'HANDOFF.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps(counts, ensure_ascii=True))


if __name__ == '__main__':
    compile_all()
