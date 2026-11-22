"""Check observed ledgers against fixed registration. Never execute product code."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json

ROOT = Path(__file__).resolve().parent


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def ledger(expected, rows):
    count = Counter(x['request_id'] for x in rows)
    return {'denominator': len(expected), 'observed_unique': len(count),
            'missing': sorted(set(expected) - count.keys()), 'unexpected': sorted(count.keys() - set(expected)),
            'duplicate': sorted(k for k, n in count.items() if n > 1)}


def good(x):
    return not (x['missing'] or x['unexpected'] or x['duplicate'])


def selfcheck():
    plan = read(ROOT / 'registration/DENOMINATORS.json')
    ids = [x['request_id'] for x in plan['planned_requests']]
    fake = [{'request_id': x} for x in ids]
    results = {'complete_schema_only': good(ledger(ids, fake)),
               'missing_rejected': not good(ledger(ids, fake[:-1])),
               'duplicate_rejected': not good(ledger(ids, fake + fake[:1])),
               'unplanned_rejected': not good(ledger(ids, fake + [{'request_id': 'UNPLANNED'}])),
               'empty_not_pass': not good(ledger(ids, [])),
               'denominator_still_49': ledger(ids, fake[:-1])['denominator'] == 49}
    assert all(results.values())
    return {'status': 'PASS_OFFLINE_LEDGER_CONTRACT_ONLY', 'selfchecks': results, 'product_runtime': 'NOT_RUN'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--self-check', action='store_true')
    parser.add_argument('--observations', type=Path)
    parser.add_argument('--go-json', type=Path)
    parser.add_argument('--receipt', type=Path)
    parser.add_argument('--scope', choices=['full49'], default='full49')
    args = parser.parse_args()
    if args.self_check:
        print(json.dumps(selfcheck()))
        return 0
    implementation = read(ROOT / 'IMPLEMENTATION-MAP.json')
    plan = read(ROOT / 'registration/DENOMINATORS.json')
    expected = [x['request_id'] for x in plan['planned_requests']]
    if not args.observations or not args.observations.is_dir() or not list(args.observations.glob('*.json')):
        print(json.dumps({'status': 'NOT_RUN', 'scope': args.scope, 'denominator': len(expected), 'reason': 'no observed product rows'}))
        return 2
    all_rows = [read(p) for p in sorted(args.observations.glob('*.json'))]
    http = [x for x in all_rows if x.get('kind') == 'http']
    negative = [x for x in all_rows if x.get('kind') == 'ledger-negative']
    units = [x for x in all_rows if x.get('kind') in ['collector-replay', 'collector-metrics']]
    result = ledger(expected, http + negative)
    errors = []
    if len(http)!=48 or {r['request_id'] for r in http}!=set(implementation['authored_http_ids']):
        errors.append('actual HTTP inventory must be 48 registered IDs; L05 never invents an HTTP response')
    if len(negative)!=1 or negative[0].get('request_id')!='L05-client' or negative[0].get('HTTP_executed') is not False:
        errors.append('L05 ledger-only logical row missing/invalid')
    if len(http)+len(negative)+len(units)!=len(all_rows):
        errors.append('unplanned observation kind')
    seal = read(ROOT / 'SOURCE-SEAL.json')['derived_tree_sha256']
    for row in all_rows:
        if row.get('schema') != 'public-regression-observed-v1' or row.get('source_overlay_seal') != seal:
            errors.append('observation schema/source seal mismatch: ' + row.get('request_id', '?'))
        if not isinstance(row.get('go_failed'), bool):
            errors.append('missing actual Go verdict: ' + row.get('request_id', '?'))
    required_http = ['request_raw', 'response_raw', 'response_headers', 'status', 'origin_attempts', 'access_log_raw', 'active_flights_end']
    for row in http:
        missing = [x for x in required_http if x not in row]
        if missing:
            errors.append('incomplete observed HTTP row ' + row['request_id'] + ': ' + ','.join(missing))
    expected_units = {(f'S{i:02d}', kind) for i in range(1, 12) for kind in ['collector-replay', 'collector-metrics']}
    unit_counts = Counter((x.get('request_id'), x.get('kind')) for x in units)
    if set(unit_counts) != expected_units or any(n != 1 for n in unit_counts.values()):
        errors.append('independent collector observation inventory incomplete/duplicated/unplanned')
    native = None
    if not args.receipt or not args.go_json:
        errors.append('actual native receipt and raw Go JSON required; rows alone cannot establish execution')
    else:
        native = read(args.receipt)
        commands = read(ROOT / 'NATIVE-COMMANDS.json')
        if native.get('argv') != commands['wrapper_go_json']:
            errors.append('native argv mismatch')
        binary = Path(commands['phase_2_targeted_execution']['argv'][0])
        if not binary.is_file() or native.get('test_binary_sha256') != sha(binary):
            errors.append('actual test binary SHA not bound')
        if native.get('go_json_sha256') != sha(args.go_json) or native.get('source_tree_sha256') != seal:
            errors.append('raw Go JSON/source seal mismatch')
        for field in ['ticket_path', 'actual_start', 'actual_end', 'native_exit_code', 'owned_processes_end', 'owned_ports_end', 'forced']:
            if field not in native:
                errors.append('native receipt missing ' + field)
        if native.get('forced') is not False or native.get('owned_processes_end') != [] or native.get('owned_ports_end') != []:
            errors.append('native return health incomplete or failed')
        if not isinstance(native.get('test_pid'),int) or any(r.get('go_process_pid')!=native.get('test_pid') for r in all_rows):
            errors.append('actual test process PID missing/inconsistent')
        terminal = {}
        for line in args.go_json.read_text(encoding='utf-8-sig').splitlines():
            event = json.loads(line)
            if event.get('Action') in ['pass', 'fail', 'skip'] and event.get('Test'):
                terminal[event['Test']] = event['Action']
        for row in all_rows:
            verdict = terminal.get(row.get('test_name'))
            if verdict not in ['pass', 'fail'] or (verdict == 'fail') != row.get('go_failed'):
                errors.append('raw Go terminal event disagrees/missing: ' + row.get('test_name', '?'))
    product_failed = [x.get('test_name') for x in all_rows if x.get('go_failed')]
    # An actual regression failure remains FAIL, including a statically suspected
    # baseline defect. Do not count an expected failure as a passing product test.
    verdict = 'FAIL' if product_failed or (native and native.get('native_exit_code') != 0) else 'UNKNOWN'
    if good(result) and not errors and verdict != 'FAIL':
        verdict = 'PASS_SCOPED_ASSERTIONS_ONLY_FULL_CONTRACT_NOT_ACCEPTED'
    output = {'status': 'OBSERVED_LEDGER_AUDIT', 'scope': args.scope, 'logical_requests': result,
              'full_pre_registered_denominator': 49, 'HTTP_rows':len(http), 'ledger_only_logical_rows':len(negative), 'collector_units_do_not_count_as_HTTP': len(units),
              'errors': errors, 'product_failed_tests': product_failed, 'product_result': verdict,
              'authority': 'consistency check only; authentic ticket/consumption must be verified by coordinator/leader, not authenticated by this checker',
              'full_contract_admission':'NO_GO_UNTIL_AUTHENTIC_NATIVE_EVIDENCE_AND_CONTRACT_GAPS_RESOLVED',
              'remaining_contract_gaps': ['real Redis/G configuration compatibility', 'Complete publication direct-call spy (waiter behavior covered)',
                                           'actual original KeyInput and guard-call decision trace',
                                           'dependency-active and remote-compute-stop evidence', 'real Redis and G configuration compatibility']}
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if good(result) and not errors and not product_failed and native and native.get('native_exit_code') == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
