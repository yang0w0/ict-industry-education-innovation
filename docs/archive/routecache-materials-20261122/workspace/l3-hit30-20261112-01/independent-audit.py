"""Independent frozen-evidence review; no network or production writes."""
import datetime
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
SOURCE = OUT.parent / 'routecache-final-engineering-20261106'
BB = OUT / 'blackbox-01'
RUN = OUT.parent / 'l3-retrieval-opt-20261111-01/aiperf-hit30-c64-20261112-01'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


qualified = read(OUT / 'QUALIFIED.json')
receipt = read(BB / 'receipt.json')
census = read(OUT / 'proof-census-01/result.json')
census_execution = read(OUT / 'proof-census-01/execution.json')
run_review = read(RUN / 'independent-review.json')
checks = {}
cases = {}

for key, result in receipt['cases'].items():
    folder = BB / key.replace('/', '-')
    seed = read(folder / 'seed-request.json')
    query = read(folder / 'query-request.json')
    response = read(folder / 'query-response.json')
    imported = read(folder / 'seed-response.json')
    fake = read(folder / 'fake-requests.json')
    if key.startswith('staged/'):
        proof = read(folder / 'execution-proof.json')
    else:
        accesses = []
        for line in (folder / 'query/process/process.log').read_text(encoding='utf-8-sig').splitlines():
            if line.startswith('{'):
                record = json.loads(line)
                if record.get('msg') == 'request' and record.get('path') == '/v1/chat/completions':
                    accesses.append(record)
        proof = dict(matched_access_records=accesses, request_id=accesses[0]['request_id'])
    bank = read(folder / 'bank-fingerprints.json')
    chunks, text = [], []
    finishes = []
    for frame in response['body'].strip().split('\n\n'):
        assert frame.startswith('data: '), key
        value = frame[6:]
        chunks.append(value)
        if value != '[DONE]':
            body = json.loads(value)
            assert isinstance(body, dict), key
            for choice in body.get('choices', []):
                if choice.get('finish_reason') is not None:
                    finishes.append(choice['finish_reason'])
                content = (choice.get('delta') or {}).get('content')
                if isinstance(content, str):
                    text.append(content)
    is_hit = result['case']['expect_hit']
    expected = seed['response']['choices'][0]['message']['content'] if is_hit else 'ORIGIN_BLACKBOX_ONLY'
    all_judge = sum(v['path'] == '/judge' for v in fake)
    all_origin = sum(v['path'] == '/v1/chat/completions' for v in fake)
    accesses = proof['matched_access_records']
    own = {
        'actual_seed_query_stream_true': seed['request']['stream'] is True and query['stream'] is True,
        'native_seed_stored': imported['status'] == 201 and json.loads(imported['body'])['stored'] is True,
        'strict_actual_SSE_STOP_DONE_exact_GT': response['status'] == 200 and chunks[-1] == '[DONE]' and chunks.count('[DONE]') == 1 and finishes == ['stop'] and ''.join(text) == expected,
        'actual_cache_headers': response['headers']['x-cache-status'] == ('HIT' if is_hit else 'MISS') and (not is_hit or response['headers']['x-cache-layer'] == 'L3'),
        'all_phase_origin_counts_match': all_origin == result['all_phase_origin_calls'] == (0 if is_hit else 1),
        'all_phase_judge_counts_match': all_judge == result['all_phase_judge_calls'],
        'source_bank_unchanged': bank['before'] == bank['after'] and bank['unchanged'] is True,
        'owned_fake_server_closed': result['fake_server_thread_closed'] is True,
        'one_actual_stream_access_record': len(accesses) == 1 and accesses[0]['request_id'] == proof['request_id'] and accesses[0]['stream'] is True,
        'reported_case_PASS': result['all_checks_pass'] is True,
    }
    if key.startswith('staged/'):
        own['execution_core_actually_staged'] = accesses[0]['request_execution_core'] == 'staged' and result['effective_core'] == 'staged'
    if result['case'].get('forbid_judge'):
        own['all_phase_judge_forbidden'] = all_judge == 0
    if result['case'].get('require_judge'):
        own['required_judge_actually_called'] = all_judge == 1
    if key == 'legacy/unproved-shadow-equivalent-observed':
        own['legacy_shadow_E_only_statistics_never_HIT'] = not is_hit and all_judge == 1 and result['shadow_after']['equivalent'] == 1
    cases[key] = dict(all_checks_pass=all(own.values()), checks=own,
        actual_status=response['headers']['x-cache-status'], actual_Judge_calls=all_judge,
        actual_origin_calls=all_origin, proof_class=result['case']['proof_class'])

checks['eleven_blackbox_raw_cases_PASS'] = len(cases) == 11 and all(v['all_checks_pass'] for v in cases.values())
cleanup = read(BB / 'cleanup.json')
checks['blackbox_all_processes_closed_no_force'] = len(receipt['process_closures']) == 23 and all(v['forced'] is False and (v['role'] == 'qdrant' or v['exit_code'] == 0) for v in receipt['process_closures'])
checks['blackbox_no_owned_pids_or_listeners_remaining'] = cleanup['all_checks_pass'] is True and cleanup['owned_pids_remaining'] == [] and cleanup['remaining_listeners'] == []
runtime = read(BB / 'qdrant-runtime.json')
checks['isolated_Qdrant_actual_ports_and_storage'] = sorted(v['port'] for v in runtime['listeners']) == sorted(runtime['expected_ports']) and Path(runtime['storage_path']).resolve().is_relative_to(BB.resolve()) and runtime['storage_exists'] is True and runtime['fallback_storage_exists'] is False
checks['qualified_binary_blackbox_same_SHA'] = sha(Path(qualified['binary'])) == qualified['binary_sha256'] == receipt['binary_sha256'] and receipt['binary_unchanged'] is True
checks['qualification_and_formal_raw_review_PASS'] = qualified['all_checks_pass'] is True and run_review['all_checks_pass'] is True
checks['source_current_matches_QUALIFIED'] = all(sha(SOURCE / key) == value for key, value in qualified['source_sha256'].items())
checks['proof_census_PASS_no_network'] = census['all_checks_pass'] is True and census_execution['exit_code'] == 0 and census_execution['network_model_store_calls'] == 0 and census['network_requests'] == 0 and census['input_stable'] is True and census['source_stable'] is True

before_test = read(OUT / 'checks-01/tested-source-after.json')
census_source = read(OUT / 'proof-census-01/source-frozen.json')
checks['census_bound_to_same_production_before_test_only_fix'] = before_test == census_source and set(before_test) == set(qualified['source_sha256']) and [key for key in before_test if before_test[key] != qualified['source_sha256'][key]] == ['internal/cache/semantic_reuse_enforce_test.go']
checks['census_2000_positive_1000_negative_no_collisions'] = census['checks']['expected_2000_positives'] is True and census['checks']['expected_1000_negatives'] is True and census['checks']['all_proved_positives_match_reference'] is True and census['checks']['no_negative_matches_any_fresh_anchor_signature'] is True

changed = read(OUT / 'checks-01/checks.json')
names = set(changed['changed_existing_files'] + changed['new_source_files'])
names.update(('internal/cache/semantic.go', 'internal/cache/semantic_reuse_shadow.go',
              'internal/cache/semantic_reuse_enforce.go', 'internal/cache/orchestrator.go'))
relevant = {key: qualified['source_sha256'][key] for key in sorted(names) if key in qualified['source_sha256']}
evidence = [OUT / 'QUALIFIED.json', OUT / 'checks-01/checks.json', OUT / 'checks-01/race.log',
            OUT / 'validation-02/checks.json', OUT / 'proof-census-01/result.json',
            OUT / 'proof-census-01/execution.json', BB / 'receipt.json', BB / 'cleanup.json']
passed = all(checks.values())
review = dict(reviewed_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    all_checks_pass=passed, status='PASS' if passed else 'FAIL',
    scope='Independent static review plus frozen evidence recount. No production changes, model calls, live database calls or repeated broad tests.',
    checks=checks, source_sha256=relevant, complete_source_binding=dict(path=str(OUT / 'QUALIFIED.json'), sha256=sha(OUT / 'QUALIFIED.json'), files=len(qualified['source_sha256'])),
    resolved_static_findings=[
        'Typed records consume the complete local relation and own all numeric/unit tokens; unknown residue does not create a proof.',
        'False unit identities and completely parsed impossible structural cardinalities set private hardConflict; AST rejects immediately after successful owned parsing, including unknown tails.',
        'Hard contradiction is never set merely by a failed speculative prefix match; old ordinary conflict behavior remains conservative.',
        'Time and set canonical relations preserve origin/direction, complete roster/IFF, output contract and body fact provenance; output footer cannot manufacture missing facts.',
        'Legacy full typed proofs remain real HITs in both reuse modes without Judge. Unsupported fixtures remain AST-unknown; mutation helper rejects no-op changes.',
        'TTL fixture timing fixed only in tests: fixed two-second expiry, five-second budgets, blocked-review pre-expiry assertion and final-fence reason/Equivalent/no-error assertions.'
    ],
    qualification=dict(initial_full_suite='test-all/build/structure/vet/gateway-build PASS; original race FAIL retained with no DATA RACE diagnostic',
        race_failure='old short TTL expired before review entered under race instrumentation',
        replacement='entire AST/Reuse ordinary and race subsets PASS; one authorized test-only change; production hashes identical',
        binary_sha256=qualified['binary_sha256']),
    proof_census=dict(positive_total=2000, positive_reference_signature_matches=1400, positive_coverage=0.7,
        same_number_negative_total=1000, negative_anchor_signature_collisions=0,
        scope='No-network typed proof/normalization/reader/reference validation; not real L3 HIT or retrieval coverage.'),
    blackbox_cases=cases,
    formal_candidate_reference=dict(path=str(RUN / 'independent-review.json'), sha256=sha(RUN / 'independent-review.json'),
        correct_l3_hits=772, all_REPEAT=1133, ALL_requests=2266,
        positive_correct_l3_hit_rate=772 / 1133, overall_correct_l3_hit_rate=772 / 2266,
        main_HTTP_errors=0, wrong_reuse=0, NEW_reuse=0, actual_Judge_requests=0),
    evidence_sha256={str(path.relative_to(OUT)): sha(path) for path in evidence},
    limitations=[
        'Ten staged cases prove actual stream=true staged execution. One legacy shadow case separately proves Equivalent observation without replay; staged shadow alone may cancel before an opinion.',
        'Blackbox uses real isolated Qdrant with fake embedding/reranker/origin/Judge. Formal candidate uses the frozen real CPU BGE/reranker and original 33000-vector read-only bank.',
        'Census is a proof census, never the HIT acceptance numerator. Formal HITs were separately audited from actual HTTP headers and exact frozen GT.',
        'Formal pool made zero Judge calls; its 772 HITs therefore do not demonstrate model semantic accuracy. Cyclic E/D/U remains frozen and only separately exercised in blackbox.',
        'Real judge/upstream models, generalization beyond the frozen workload, repeated-run variance and formal B24 are NOT_RUN.'
    ])
with (OUT / 'independent-review.json').open('x', encoding='utf-8') as stream:
    json.dump(review, stream, ensure_ascii=False, indent=2, allow_nan=False)
print(json.dumps(dict(all_checks_pass=passed, cases=len(cases), source_files=len(qualified['source_sha256']),
    failed_checks=[key for key, value in checks.items() if not value],
    failed_cases={key: [name for name, value in v['checks'].items() if not value] for key, v in cases.items() if not v['all_checks_pass']})))
