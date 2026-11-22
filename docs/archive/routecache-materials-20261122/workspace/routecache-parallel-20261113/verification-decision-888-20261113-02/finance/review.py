"""Independent arithmetic and attribution over frozen, metadata-only sources."""
from pathlib import Path
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
import re
from catalog import ROOT, OWNER, CACHE, ROUTING, PARALLEL, write_json

def norm(path):
    return re.sub('/+', '/', str(path).replace('\\', '/')).casefold()

def uid(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=True, sort_keys=True).encode()).hexdigest()[:24]

def dec(value):
    return Decimal(str(value))

class Sources:
    def __init__(self):
        self.indexes = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(ROOT.glob('SOURCE-INDEX*.json'))]
        self.versions = defaultdict(list)
        for index in self.indexes:
            for row in index['sources']:
                self.versions[norm(row['path'])].append(row)
        self.latest = {p: sorted(rows, key=lambda r: r['read_at_asia_shanghai'])[-1] for p, rows in self.versions.items()}

    def row(self, suffix):
        found = [r for p, r in self.latest.items() if p.endswith(norm(suffix))]
        if len(found) != 1:
            raise ValueError(('Source lookup is not unique', suffix, len(found)))
        return found[0]

    def raw(self, row):
        raw = (ROOT / row['snapshot']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == row['sha256']
        return raw

    def data(self, row):
        return json.loads(self.raw(row).decode('utf-8-sig'))

    def get(self, suffix):
        row = self.row(suffix)
        return self.data(row), row

    def maybe(self, path):
        row = self.latest.get(norm(path))
        return (self.data(row), row) if row else (None, None)

def canonical_replay(raw):
    """Sum every actual charge once and independently replay finite bucket events."""
    lines = raw.splitlines(keepends=True)
    rows = [json.loads(line) for line in lines]
    initial = rows[0]['inherited_charged_seconds']
    running = initial
    prefix = b''
    event_ids = set()
    charge_rows = []
    events = []
    groups = {}
    active = None
    bucket = None
    chain_checked = 0
    for number, (line, e) in enumerate(zip(lines, rows), 1):
        kind = e.get('event')
        if e.get('previous_ledger_sha256'):
            assert e['previous_ledger_sha256'] == hashlib.sha256(prefix).hexdigest(), ('prefix', number)
            chain_checked += 1
        if e.get('event_id'):
            assert e['event_id'] not in event_ids, ('duplicate event', number)
            event_ids.add(e['event_id'])
        if kind == 'PROTECTED_BUDGET_TRANSFER' and bucket is None:
            bucket = {'charged': running, 'unreserved': e['unreserved_before'], 'protected': e['protected_before'], 'C64_reserved': 86400-running-e['unreserved_before']-e['protected_before'], 'active_reserved': 0}
        if kind == 'PROTECTED_BUDGET_TRANSFER':
            assert bucket['protected'] == e['protected_before'] and bucket['unreserved'] == e['unreserved_before']
            bucket['protected'] -= e['transfer_seconds']
            destinations = e.get('destinations', [{'bucket': 'unreserved', 'seconds': e['transfer_seconds']}])
            assert sum(x['seconds'] for x in destinations) == e['transfer_seconds']
            for d in destinations:
                assert d['bucket'] in ('unreserved', 'C64_reserved')
                bucket[d['bucket']] += d['seconds']
            assert bucket['protected'] == e['protected_after'] and bucket['unreserved'] == e['unreserved_after']
            if 'C64_reserved_after' in e:
                assert bucket['C64_reserved'] == e['C64_reserved_after']
        elif kind == 'GROUP_RESERVED':
            assert active is None, ('overlapping reservation', number)
            key = e.get('reservation_id') or uid(e.get('session_nonce'), e.get('phase'), e.get('path'))
            assert key not in groups, ('reservation repeated', number)
            active = {'key': key, 'reserved': e['reserved_seconds'], 'consumed': 0, 'bucket': e.get('source_bucket', 'unreserved'), 'start_line': number}
            groups[key] = active
            if bucket is not None:
                bucket[active['bucket']] -= active['reserved']
                bucket['active_reserved'] += active['reserved']
        elif kind == 'LOAD_CHARGED_BEFORE_ACTIVATION':
            amount = e['charged_seconds']
            assert isinstance(amount, int) and amount > 0
            running += amount
            assert e['charged_total_seconds'] == running, ('charge total', number)
            charge_rows.append({'line': number, 'event_key': e.get('event_id') or uid(number, hashlib.sha256(line).hexdigest()), 'phase': e.get('phase_id', e.get('phase')), 'path': e.get('path'), 'at_utc': e.get('at_utc'), 'charged_quota_seconds': amount, 'charged_total_quota_seconds': running, 'status': 'ALREADY_POSTED', 'currency': None})
            if active is not None:
                active['consumed'] += amount
                assert active['consumed'] <= active['reserved']
            if bucket is not None:
                bucket['charged'] += amount
                assert active is not None, ('charge without reservation', number)
                bucket['active_reserved'] -= amount
        elif kind == 'GROUP_RESERVATION_CLOSED':
            assert active is not None
            release = e['released_reserved_seconds']
            assert release == active['reserved']-active['consumed'], ('refund or missing release', number)
            if bucket is not None:
                bucket['active_reserved'] -= release
                bucket[active['bucket']] += release
            active.update(end_line=number, released_unspent_quota_seconds=release, outcome=e.get('state'))
            active = None
        if e.get('charged_total_seconds') is not None:
            assert e['charged_total_seconds'] == running, ('noncharge cumulative', number)
        if bucket is not None:
            assert sum(bucket.values()) == 86400 and min(bucket.values()) >= 0
        events.append({'line': number, 'event': kind, 'event_key': e.get('event_id') or uid('canonical-line', number, hashlib.sha256(line).hexdigest()), 'line_sha256': hashlib.sha256(line).hexdigest(), 'at_utc': e.get('at_utc', e.get('created_at_utc')), 'session_nonce': e.get('session_nonce'), 'authorization_sha256': e.get('authorization_sha256'), 'charged_quota_seconds': e.get('charged_seconds'), 'event_attribution': 'Canonical owner ledger; not a new local run'})
        prefix += line
    assert active is None
    return {'source_sha256': hashlib.sha256(raw).hexdigest(), 'events': len(rows), 'charge_events': len(charge_rows), 'inherited_posted_quota_seconds': initial, 'subsequent_posted_quota_seconds': sum(x['charged_quota_seconds'] for x in charge_rows), 'charged_total_quota_seconds': running, 'balances': bucket, 'prefix_chain_events_verified': chain_checked, 'unique_explicit_event_ids': len(event_ids), 'reservation_groups': list(groups.values()), 'currency': None, 'monetary_amount': None, 'unit': 'legacy conservative quota seconds; not money or measured business seconds', 'charge_rows': charge_rows, 'event_index': events}

def native_arms(sources):
    out = []
    prefixes = [(norm(ROUTING / 'runs')+'/', 'routing'), (norm(CACHE / 'service')+'/', 'cache_root')]
    for p, row in sources.latest.items():
        owner = next((name for prefix, name in prefixes if p.startswith(prefix)), None)
        if not owner or not p.endswith('/receipt.json') or p.split('/')[-2] not in ('gateway', 'baseline', 'direct'):
            continue
        receipt = sources.data(row)
        if not isinstance(receipt, dict) or 'face' not in receipt:
            continue
        folder = Path(row['path']).parent
        aggregate, aggregate_row = sources.maybe(folder / 'aiperf/profile_export_aiperf.json')
        def avg(name):
            value = (aggregate or {}).get(name)
            return value.get('avg') if isinstance(value, dict) else None
        count = avg('request_count')
        if count is not None:
            assert int(count) == count
            count = int(count)
        cmd = receipt.get('command', [])
        origin = cmd[cmd.index('--artifact-dir')+1] if '--artifact-dir' in cmd else str(folder)
        phase = norm(origin).split('/')[-3:]
        begun = receipt.get('started_unix')
        finished = receipt.get('finished_unix')
        interval = str(dec(finished)-dec(begun)) if begun is not None and finished is not None else None
        initial = receipt.get('initial_status')
        final = receipt.get('final_status')
        def node_sum(nodes, key):
            return sum(n[key] for n in nodes) if isinstance(nodes, list) and nodes and all(isinstance(n.get(key), (int, float)) for n in nodes) else None
        key = uid('actual-arm', norm(origin), begun, receipt.get('aiperf_pid'))
        out.append({'event_key': key, 'run_key': '/'.join(phase), 'owner': owner, 'receipt_path': row['path'], 'receipt_source_id': row['source_id'], 'receipt_sha256': row['sha256'], 'receipt_versions': [{'sha256': x['sha256'], 'read_at': x['read_at_asia_shanghai']} for x in sources.versions[p]], 'actual_artifact_directory': origin, 'started_unix': begun, 'receipt_finished_unix': finished, 'receipt_span_seconds': interval, 'full_lifecycle_wall_seconds': None, 'wall_limit': 'Receipt finish can precede gateway/Mock/Qdrant/shared-dependency finally cleanup; not a certified full-window billing boundary', 'aiperf_pid': receipt.get('aiperf_pid'), 'aiperf_exit_code': receipt.get('aiperf_exit_code'), 'native_export_complete': bool(receipt.get('export_complete') and (aggregate or {}).get('is_complete')), 'configured_issue_seconds': receipt.get('dispatch_seconds'), 'actual_client_requests_exported': count, 'actual_completed_client_requests_exported': avg('completed_request_count'), 'observed_aiperf_benchmark_duration': (aggregate or {}).get('benchmark_duration'), 'aggregate_source_id': aggregate_row['source_id'] if aggregate_row else None, 'aggregate_sha256': aggregate_row['sha256'] if aggregate_row else None, 'Mock_completed_before_AIPerf': node_sum(initial, 'completed'), 'Mock_completed_after_AIPerf': node_sum(final, 'completed'), 'explicit_external_prime_count': None, 'prime_limit': 'No complete separate prime accounting chain exported; proposed formal four-prime plan is not actual engineering prime evidence', 'state': receipt.get('state'), 'error': receipt.get('error'), 'process_closures': receipt.get('process_closures'), 'all_arm_processes_closed_normally': receipt.get('all_arm_processes_closed_normally'), 'gateway_sha256': receipt.get('gateway_sha256'), 'accounting_disposition': 'NOT_IN_CANONICAL_LEDGER_AWAIT_OWNER_SETTLEMENT', 'monetary_amount': None, 'currency': None, 'quota_charge_seconds': None, 'missing_rule': 'Applicable current scope/activation unit/full lifecycle allocation and financial authorization not bound; no currency rate', 'funding_bucket': 'OWNER_DECISION_REQUIRED_NO_AUTOMATIC_C64_OR_PROTECTED_USE'})
    keys = [x['event_key'] for x in out]
    assert len(keys) == len(set(keys)), 'Receipt aliases must not become separate charges'
    return out

def command_rows(sources):
    out = []
    for path, src in sources.latest.items():
        relevant = bool(path.startswith(norm(CACHE)+'/') and (path.endswith('/results.json') or re.search(r'/race-lifecycle-\d+\.json$', path) or ('/development-drain-v12/' in path and path.endswith('/result.json'))))
        relevant |= path.endswith('/memo/checks-01/receipt.json') or path.endswith('/memo/checks-02/receipt.json')
        relevant |= path.endswith('/build-minimal-v12/receipt.json') or path.endswith('/analysis/mock-stream-go-01/receipt.json')
        if not relevant:
            continue
        data = sources.data(src)
        if isinstance(data, list):
            rows = data
        elif isinstance(data, dict):
            rows = data.get('results', data.get('commands', [data]))
        else:
            continue
        if isinstance(rows, dict):
            rows = [rows]
        for i, item in enumerate(rows):
            if not isinstance(item, dict):
                continue
            name = item.get('name', item.get('label', 'invocation-'+str(i+1)))
            duration = item.get('seconds', item.get('elapsed_seconds'))
            out.append({'event_key': uid('command', path, i, name, item.get('command', item.get('args'))), 'parent_key': norm(Path(src['path']).parent), 'source_id': src['source_id'], 'source_sha256': src['sha256'], 'source_path': src['path'], 'command_index': i, 'name': name, 'exit_code': item.get('exit_code', item.get('returncode')), 'recorded_elapsed_seconds': duration, 'actual_started_unix': item.get('started_unix'), 'actual_finished_unix': item.get('finished_unix'), 'scope': 'Recorded command elapsed; nested test/helper time is not a second independent charge', 'business_HTTP_requests': None, 'quota_charge_seconds': None, 'currency': None, 'monetary_amount': None, 'accounting_disposition': 'NOT_IN_CANONICAL_LEDGER; GO/WALL_TO_FEE_RULE_NOT_BOUND'})
    return out

def process_rows(sources):
    processes = {}
    close_by_pid = defaultdict(list)
    def scope(path):
        p=norm(path)
        for marker in ['/routecache-origin-routing-goal-20261113-01/runs/', '/routecache-origin-routing-goal-20261113-01/service/', '/l3-lifecycle-goal-20261113-01/service/', '/holdout/native/runs/']:
            if marker in p:
                before,after=p.split(marker,1)
                return before+marker+after.split('/',1)[0]
        return norm(Path(path).parent)
    for p, row in sources.latest.items():
        if p.endswith('-closed.json'):
            d = sources.data(row)
            if isinstance(d, dict) and d.get('pid'):
                close_by_pid[(d['pid'],scope(row['path']))].append((d, row))
    for p, row in sources.latest.items():
        if not p.endswith('-started.json'):
            continue
        d = sources.data(row)
        if not isinstance(d, dict) or not d.get('pid'):
            continue
        begun = d.get('started_unix', d.get('started_at_utc', d.get('started_at')))
        command = d.get('command', d.get('argv'))
        # PID-only matching is insufficient across process reuse.
        identity = uid('process', d['pid'], begun, command) if begun is not None else uid('unresolved-process-identity', p, d['pid'], command)
        item = processes.setdefault(identity, {'process_key': identity, 'pid': d['pid'], 'recorded_start': begun, 'reported_start_clock_fields':{k:v for k,v in d.items() if isinstance(v,(int,float,str)) and any(w in k.lower() for w in ['time','unix','created','started'])}, 'execution_scope':scope(row['path']), 'command_role': Path(row['path']).name.removesuffix('-started.json'), 'source_ids': [], 'source_paths': [], 'identity_strength': 'PID+recorded start+command; not a new kernel attestation' if begun is not None else 'No recorded creation clock; no cross-path PID deduplication assumed', 'matched_close_receipts': [], 'actual_exit_timestamp': None, 'billing_disposition': 'Shared/child process actual work; allocate once by owner, do not add uptime to parent wall without a rule', 'monetary_amount': None, 'quota_charge_seconds': None})
        item['source_ids'].append(row['source_id'])
        item['source_paths'].append(row['path'])
        for closed, ref in close_by_pid.get((d['pid'],scope(row['path'])), []):
            # Close pairing is evidence, not proof against PID reuse when no clock.
            if ref['source_id'] not in [v['source_id'] for v in item['matched_close_receipts']]:
                clocks={k:v for k,v in closed.items() if isinstance(v,(int,float,str)) and any(w in k.lower() for w in ['time','unix','exited','ended','closed'])}
                item['matched_close_receipts'].append({'source_id': ref['source_id'], 'path': ref['path'], 'exit_code': closed.get('exit_code'), 'forced': closed.get('forced'), 'terminal': closed.get('terminal'), 'reported_exit_clock_fields':clocks, 'identity_pairing_limit': 'PID AND same original execution scope; exact creation identity not exported by all runners'})
                for field in ['finished_unix','ended_unix','closed_unix','exited_unix','exit_time']:
                    if field in closed:item['actual_exit_timestamp']={'field':field,'value':closed[field],'source_id':ref['source_id']}
    return list(processes.values())

def authorization_status(doc, exact_scope_matches=False, consumed=False):
    if doc.get('is_template') is True or doc.get('test_only') is True or 'PENDING' in str(doc.get('status', '')):
        return 'TEMPLATE_OR_PENDING_NOT_APPROVAL'
    if consumed:
        return 'CONSUMED_NOT_REUSABLE'
    if not exact_scope_matches:
        return 'HISTORICAL_OTHER_SCOPE_NOT_CURRENT_APPROVAL'
    return 'REQUIRES_ORIGINAL_USER_DECISION_AND_OWNER_VALIDATION'

def amount_if_bound(*, currency=None, rate=None, units=None, scope_bound=False, boundary_complete=False):
    # Refuse dollar/second guesses. This helper is never used to write the ledger.
    if not currency or rate is None or units is None or not scope_bound or not boundary_complete:
        return None
    price,quantity=dec(rate),dec(units)
    if not price.is_finite() or not quantity.is_finite() or price<0 or quantity<0:
        return None
    return str(price*quantity)

def main():
    sources = Sources()
    ledger_row = sources.row('routecache-opt-20261103-01a19fb2/load-ledger.jsonl')
    assert ledger_row['sha256'] == '760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27'
    canonical = canonical_replay(sources.raw(ledger_row))
    assert canonical['events'] == 267 and canonical['charge_events'] == 121
    assert canonical['charged_total_quota_seconds'] == 66072
    assert canonical['balances'] == {'charged': 66072, 'unreserved': 8540, 'protected': 10758, 'C64_reserved': 1030, 'active_reserved': 0}
    arms = native_arms(sources)
    commands = command_rows(sources)
    processes = process_rows(sources)
    legacy, legacy_src = sources.get('routecache-origin-routing-goal-20261113-01/analysis/local-arm-ledger.json')
    legacy_paths = {norm(ROUTING / a['arm'] / a['face'] / 'receipt.json') for a in legacy['arms']}
    old_all = [a for a in arms if norm(a['receipt_path']) in legacy_paths]
    assert len(old_all) == 36
    old = [a for a in old_all if a['native_export_complete']]
    assert len(old) == 35 and sum(a['configured_issue_seconds'] for a in old) == 2100
    for a in legacy['arms']:
        row = sources.latest[norm(ROUTING / a['arm'] / a['face'] / 'receipt.json')]
        assert row['sha256'] == a['receipt_sha256']
    groups = {}
    for key, subset in [('routing_legacy35', old), ('routing_warm_failure', [a for a in arms if '/routing-wc08-screen-01/' in norm(a['receipt_path'])]), ('routing_cap16_05', [a for a in arms if '/routing-v12-cap16-screen-01/' in norm(a['receipt_path'])]), ('routing_cap16_06_snapshot', [a for a in arms if '/routing-v12-cap16-screen-02/' in norm(a['receipt_path'])]), ('cache_root_service', [a for a in arms if a['owner'] == 'cache_root'])]:
        groups[key] = {'attempts': len(subset), 'native_export_complete': sum(a['native_export_complete'] for a in subset), 'actual_client_requests_in_available_exports': sum(a['actual_client_requests_exported'] or 0 for a in subset), 'request_count_missing_attempts': sum(a['actual_client_requests_exported'] is None for a in subset), 'nominal_completed_issue_seconds': sum(a['configured_issue_seconds'] for a in subset if a['native_export_complete']), 'recorded_receipt_span_seconds_sum_not_fee': str(sum((dec(a['receipt_span_seconds']) for a in subset if a['receipt_span_seconds'] is not None), Decimal(0))), 'monetary_amount': None, 'quota_charge_seconds': None, 'disposition': 'NOT_POSTED_AWAIT_OWNER_SETTLEMENT', 'event_keys': [a['event_key'] for a in subset]}
    cap = groups['routing_cap16_05']
    assert cap['attempts'] == cap['native_export_complete'] == 1 and cap['actual_client_requests_in_available_exports'] == 1670
    # Scope/claim sources are preserved separately from actual execution events.
    authority, _ = sources.get('authority-resources-controller/AUTHORIZATION-SOURCE-GRAPH.json')
    consumed, _ = sources.get('authority-resources-controller/CONSUMPTION-REGISTER-READ.json')
    pending, pending_src = sources.get('c32-final-restart-seal-r14-20261108/runs/PENDING-APPROVAL-GRANT.json')
    historical = []
    for row in sources.latest.values():
        if row['role'] == 'historical_financial_authorization':
            d = sources.data(row)
            historical.append({'source_id': row['source_id'], 'sha256': row['sha256'], 'group_id': d.get('group_id'), 'session_nonce': d.get('session_nonce'), 'package_sha256': d.get('package_sha256'), 'status_for_current_888': authorization_status(d, False, True), 'user_decision_text_not_republished': True})
    financial = {'canonical': {k:v for k,v in canonical.items() if k not in ['charge_rows','event_index','reservation_groups']}, 'current_888_financial_approval': 'NOT_PROVIDED', 'historical_authorizations': historical, 'R14': {'source_id': pending_src['source_id'], 'classification': authorization_status(pending), 'is_template': pending['is_template'], 'test_only': pending['test_only']}, 'authority_graph_status': authority['status'], 'consumption_register_status': consumed['status'], 'current_monetary_cost': None, 'currency': None, 'current_spendable_balance': None, 'why_balance_is_not_8540_available_now': '8540 is an unchanged historical book bucket; post-2026-11-08 actual work has no settlement mapping, current approved financial rule/scope or funding source. No debit/transfer/refund is performed.', 'old_9800': {'unit': 'prepared quota seconds', 'arithmetic': {'provision':230,'diag':650,'C32':6*1315,'C64':2*515,'total':9800}, 'status':'OLD_PREPARED_SCOPE_ONLY_NOT_CURRENT_SPEND_OR_APPROVAL', 'current_gap_not_derivable_from_230':True}, 'rules': [{'rule_id':'R-legacy-window','source':'constraints-audit.json budget.rule; budget-inheritance.json receipt_deduplication.charge_rule','formula':'ceil(max(planned_seconds, full_per_window_lifecycle_wall_seconds)+10)','status_for_new_local_work':'OWNER_MUST_BIND_SCOPE_UNIT_AND_COMPLETE_LIFECYCLE_BEFORE_RECOMPUTED_CHARGE; named historical inheritance is not a new financial grant','not_currency':True}, {'rule_id':'R-old-finite-group','source':'R13 financial_provider.py/validate_grant/ensure_stage; plans/budget.json','fee_quota_seconds':[230,650,1315,1315,1315,1315,1315,1315,515,515],'requires':'Exact package/nonce/base ledger/budget/provider plus actual non-template user decision; charge before activation; no failure refund','status_for_888_and_engineering':'NOT_APPLICABLE_WITHOUT_NEW_EXACT_OWNER_AUTHORIZATION'}, {'rule_id':'R-currency','source':'No currency/rate/provider invoice in the identified owning finance artifacts','status':'MISSING_CURRENCY_RATE_SCOPE_AND_BILLING_BOUNDARY; wall/issue/request/model-label cannot substitute'}]}
    exclusions = [{'case':'canonical inheritance and all later charge events','decision':'22402 + 43670 = 66072; do not add 66072 again to inherited history'}, {'case':'WORK register, local ledger v1/v2, FINAL/RESULT/return copies','decision':'References/aliases, not new attempts; actual receipt identity uses original artifact path and start/PID, not SHA alone'}, {'case':'same binary and same signal case in root01 and later E2E','decision':'Different real invocations; keep distinct timestamps/PIDs. Within E2E child signal belongs to the parent script and is not a second additive fee'}, {'case':'shared embedding/reranker/Qdrant/Mock lifetime','decision':'One process identity with multiple owner references; no per-arm duplication of the same shared interval and no sum of child uptime into parent wall without rule'}, {'case':'controller simulation9800, synthetic clock/PID/account and proposed nonce','decision':'Excluded from actual work/approval; offline strategy only'}, {'case':'failed warm/startup/postprocess/cleanup','decision':'Actual work remains in intake; failed does not mean free, and a machine grant or zero business count does not define money/credit fee'}, {'case':'900-second holdout initiation budget / 251.89 E2E script wall / 60-second AIPerf cap','decision':'Three different time contracts; none is automatically a finance charge'}, {'case':'formal four-prime proposal','decision':'No actual prime execution inferred; controller proposal is separate from engineering observations'}]
    write_json(ROOT/'CANONICAL-REPLAY.json', canonical)
    write_json(ROOT/'ATTEMPT-RUN-REGISTER.json', {'snapshot_cuts':[{'start':x['snapshot_started_asia_shanghai'],'finish':x['snapshot_finished_asia_shanghai']} for x in sources.indexes], 'groups':groups, 'arms':arms, 'unit_warning':'Configured issue seconds and reported receipt spans are raw work data, not charge seconds. No private per-request rows read.'})
    write_json(ROOT/'COMMAND-REGISTER.json', commands)
    write_json(ROOT/'SHARED-PROCESS-OWNERSHIP.json', processes)
    write_json(ROOT/'FINANCIAL-DECISION.json', financial)
    write_json(ROOT/'DUPLICATE-AND-SYNTHETIC-EXCLUSIONS.json', exclusions)
    print(json.dumps({'canonical_charged_quota_seconds':66072,'charge_events':canonical['charge_events'],'balances':canonical['balances'],'native_attempts':len(arms),'command_rows':len(commands),'process_identity_rows':len(processes),'groups':{k:{x:v[x] for x in ['attempts','native_export_complete','actual_client_requests_in_available_exports','request_count_missing_attempts','nominal_completed_issue_seconds']} for k,v in groups.items()},'ledger_writes':0,'monetary_amount':'NOT_COMPUTABLE_NO_BOUND_RATE'},ensure_ascii=True))

if __name__ == '__main__':
    main()
