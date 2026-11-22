"""Independent read-only recount; writes only an exclusive review artifact."""
import collections
import datetime
import hashlib
import json
import math
import re
from pathlib import Path

RUN = Path(__file__).resolve().parent
OUT = RUN.parent
DELIVERY = OUT.parent / 'l3-hit30-20261112-01'
SOURCE = OUT.parent / 'routecache-final-engineering-20261106'
OLD = OUT / 'aiperf-enforce-c64-20261112-01'
FACE = RUN / 'on/gateway'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def rows(path):
    with path.open(encoding='utf-8-sig') as stream:
        return [json.loads(line) for line in stream if line.strip()]


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


summary = read(RUN / 'summary.json')
execution = read(RUN / 'execution.json')
protocol = read(RUN / 'PROTOCOL.json')
claimed = summary['arms']['candidate_enforce']
labels_list = rows(RUN / 'on/labels.jsonl')
labels = {v['session_id']: v for v in labels_list}
inputs_list = rows(RUN / 'on/inputs.jsonl')
inputs = {v['session_id']: v['payload'] for v in inputs_list}
native = [v for v in rows(FACE / 'aiperf/profile_export.jsonl')
          if v.get('metadata', {}).get('benchmark_phase', 'profiling') == 'profiling']
by_id = {v['metadata']['x_request_id']: v for v in native}
raws = [v for v in rows(FACE / 'aiperf/profile_export_raw.jsonl')
        if v.get('metadata', {}).get('benchmark_phase', 'profiling') == 'profiling']
cohorts = collections.Counter()
paths = collections.Counter()
family = collections.defaultdict(collections.Counter)
events = collections.Counter()
origins = collections.Counter()
ids, sequences, hit_sessions = [], [], []
good = wrong = errors = hits = new_reuse = invalid_intervals = 0
payloads_valid = all_streamed = strict_sse = prompt_hashes_valid = True

for raw in raws:
    meta = raw['metadata']
    sid, rid = meta['conversation_id'], meta['x_request_id']
    label = labels[sid]
    item = by_id[rid]
    headers = {k.lower(): str(v) for k, v in item['trace_data']['response_headers'].items()}
    status, layer = headers.get('x-cache-status'), headers.get('x-cache-layer')
    text, packets, stamps = [], [], []
    finish_count = 0
    invalid = False
    origin = None
    for response in raw.get('responses', []):
        stamps.append(response.get('perf_ns'))
        for packet in response.get('packets', []):
            value = packet.get('value')
            packets.append(value)
            if value == '[DONE]':
                continue
            try:
                body = json.loads(value)
                if not isinstance(body, dict):
                    raise ValueError('non-object SSE')
                match = re.fullmatch(r'chatcmpl-mock-(.+)-[a-z0-9]+', body.get('id', ''))
                if match:
                    origin = match.group(1)
                for choice in body.get('choices', []):
                    finish_count += choice.get('finish_reason') is not None
                    content = (choice.get('delta') or {}).get('content')
                    if isinstance(content, str):
                        text.append(content)
            except (ValueError, TypeError, AttributeError):
                invalid = True
    sse_valid = bool(packets) and packets[-1] == '[DONE]' and packets.count('[DONE]') == 1 and finish_count == 1 and not invalid
    success = raw.get('status') == 200 and sse_valid and not raw.get('error') and not item.get('error') and not meta.get('was_cancelled')
    answer = ''.join(text)
    hit, reused = status == 'HIT', status in ('HIT', 'MERGED')
    correct = success and hit and layer == 'L3' and label['cohort'] == 'REPEAT' and answer == label['expected_answer']
    incorrect = reused and (label['cohort'] == 'NEW' or answer != label['expected_answer'])
    good += correct
    wrong += incorrect
    errors += not success
    hits += hit
    new_reuse += reused and label['cohort'] == 'NEW'
    paths[str(status) + '/' + str(layer)] += 1
    cohorts[label['cohort']] += 1
    ids.append(rid)
    sequences.append(label['sequence'])
    payloads_valid &= raw.get('payload') == inputs[sid]
    prompt = ''.join(m.get('content', '') for m in raw['payload']['messages'] if m.get('role') == 'user')
    prompt_hashes_valid &= hashlib.sha256(prompt.encode()).hexdigest() == label['prompt_sha256']
    all_streamed &= raw['payload'].get('stream') is True
    strict_sse &= sse_valid
    if reused:
        hit_sessions.append(dict(session_id=sid, cache_status=status, cache_layer=layer,
                                 expected_answer_sha256=hashlib.sha256(label['expected_answer'].encode()).hexdigest(),
                                 actual_answer_sha256=hashlib.sha256(answer.encode()).hexdigest(), correct_l3_hit=bool(correct)))
    else:
        origins[origin] += 1
    if label['cohort'] == 'REPEAT':
        f = family[label['family']]
        f['dispatched'] += 1
        f['correct_l3_hits'] += correct
        f['errors'] += not success
        f['wrong_reuse'] += incorrect
    start = raw.get('start_perf_ns')
    if type(start) is int and stamps and all(type(v) is int for v in stamps) and stamps == sorted(stamps) and stamps[0] >= start and sse_valid:
        events[start] += 1
        events[stamps[-1]] -= 1
    else:
        invalid_intervals += 1

active = peak = 0
for stamp, change in sorted(events.items()):
    active += change
    peak = max(peak, active)

count = len(raws)
required = math.ceil(3 * cohorts['REPEAT'] / 10)
receipt = read(FACE / 'receipt.json')
export = read(FACE / 'aiperf/profile_export_aiperf.json')
cache_before, cache_after = read(FACE / 'cache-before.json'), read(FACE / 'cache-after.json')
l3_before, l3_after = cache_before['semantic_l3'], cache_after['semantic_l3']
reuse = l3_after['reuse_shadow']
initial = {v['node_id']: v for v in receipt['initial_status']}
final = {v['node_id']: v for v in receipt['final_status']}
backend = {key: final[key]['completed'] - initial[key]['completed'] for key in initial}
checks = {
    'only_candidate_enforce_arm': set(summary['arms']) == {'candidate_enforce'} and protocol['order'] == ['candidate_enforce'],
    'C64_60_seconds_frozen': protocol['concurrency'] == 64 and protocol['dispatch_seconds'] == 60 and protocol['grace_seconds'] == 120,
    'raw_native_unique_one_to_one': count > 0 and count == len(native) == len(by_id) == len(set(ids)),
    'unique_sessions_contiguous_dispatched_prefix': len(set(sequences)) == count and sorted(sequences) == list(range(count)),
    'full_payload_and_prompt_sha_match_original_inputs': payloads_valid and prompt_hashes_valid,
    'all_stream_true_strict_SSE_DONE': all_streamed and strict_sse,
    'all_dispatched_requests_in_denominator': count == sum(cohorts.values()) == claimed['groups']['ALL']['dispatched'],
    'balanced_5050_original_prefix': abs(cohorts['NEW'] - cohorts['REPEAT']) <= 1,
    'main_HTTP_errors_zero': errors == 0,
    'wrong_HIT_and_NEW_reuse_zero': wrong == new_reuse == 0,
    'all_real_HITs_L3_and_exact_GT': hits == good,
    'all_REPEAT_target_at_least_30_percent': cohorts['REPEAT'] > 0 and good >= required,
    'target_claim_matches_independent_count': summary['required_correct_repeat_hits'] == required and summary['goal_target_reached'] is (good >= required),
    'summary_core_counts_match': dict(cohorts) == claimed['cohorts'] and good == claimed['groups']['ALL']['correct_l3_hits'] and errors == claimed['groups']['ALL']['errors'] and wrong == claimed['groups']['ALL']['wrong_reuse'] and dict(paths) == claimed['groups']['ALL']['paths'],
    'application_intervals_peak_at_most64': invalid_intervals == 0 and active == 0 and 0 < peak <= 64,
    'receipt_complete_AIPerf_exit0': receipt['state'] == 'finished' and receipt['aiperf_exit_code'] == 0 and export['is_complete'] is True,
    'export_counts_match_raw': export['request_count']['avg'] == count and export['completed_request_count']['avg'] == count - errors,
    'L3_lookup_hit_counters_match_raw': l3_after['lookups'] - l3_before['lookups'] == count and l3_after['hits'] - l3_before['hits'] == good,
    'readonly_no_stores_or_promotions': cache_after['stores'] == l3_after['stores'] == cache_after['l1_admissions'] == 0 and not any(cache_after['layer_hits'].values()),
    'mock_backends_complete_exact_origin_count': None not in origins and backend == {key: origins[key] for key in initial},
    'mock_backends_start_fresh_finish_drained': len(initial) == 4 and all(v['completed'] == 0 for v in initial.values()) and all(v['inflight'] == 0 for v in final.values()),
    'original_complete_pool_byte_identical': all(sha(RUN / 'on' / name) == sha(OLD / 'on' / name) for name in ('inputs.jsonl', 'labels.jsonl')),
    'actual_config_same_as_previous_enforce': read(FACE / 'instance/config.json') == read(OLD / 'on/gateway/instance/config.json'),
    'reuse_enabled_enforce_and_drained': reuse['enabled'] is True and reuse['mode'] == 'enforce' and reuse['active'] == 0,
}

closures = {}
for name in ('aiperf-closed.json', 'instance/closed.json', *(f'mock-{i}-closed.json' for i in range(1, 5))):
    closures[str((FACE / name).relative_to(RUN))] = read(FACE / name)
checks['six_arm_processes_exit0_no_force'] = len(closures) == 6 and all(v['exit_code'] == 0 and v['forced'] is False for v in closures.values())
for role in ('qdrant', 'embedding', 'reranker', 'judge'):
    closures[role + '-closed.json'] = read(RUN / (role + '-closed.json'))
checks['four_dependencies_closed_no_force'] = len(closures) == 10 and all(closures[role + '-closed.json']['forced'] is False for role in ('qdrant', 'embedding', 'reranker', 'judge'))
checks['judge_process_exit0'] = closures['judge-closed.json']['exit_code'] == 0

judge = rows(RUN / 'judge/requests.jsonl')
judge_closed = read(RUN / 'judge/closed.json')
jc = judge_closed['counters']
judge_before = read(RUN / 'candidate_enforce-judge-before.json')
judge_after = read(RUN / 'candidate_enforce-judge-after.json')
checks['judge_frozen_original_script_and_empty_log'] = (RUN / 'mock_judge.py').read_text() == (OLD / 'mock_judge.py').read_text() and sha(RUN / 'mock_judge.py') == protocol['mock_judge_sha256'] and sha(RUN / 'judge/requests.jsonl') == judge_closed['request_log_sha256'] and not judge
checks['zero_Judge_M8_requests_consistent'] = jc['received'] == jc['completed'] == jc['inflight'] == judge_before['received'] == judge_after['received'] == judge_after['inflight'] == reuse['calls_reserved'] == reuse['equivalent'] == reuse['different'] == reuse['unknown'] == 0
checks['zero_Judge_and_review_errors'] = all(jc[k] == 0 for k in ('invalid', 'write_errors', 'audit_errors')) and not judge_closed['handler_failed'] and judge_closed['all_checks_pass'] is True and reuse['errors'] == reuse['canceled'] == 0

qualified = read(DELIVERY / 'QUALIFIED.json')
qualified_source = qualified['source_sha256']
full_receipt = read(Path(qualified['full_suite_receipt']))
fixed_receipt = read(Path(qualified['fixed_test_receipt']))
old_source = read(DELIVERY / 'checks-01/tested-source-after.json')
source_diff = [k for k in qualified_source if qualified_source[k] != old_source.get(k)]
checks['qualification_only_authorized_test_changed'] = set(qualified_source) == set(old_source) and source_diff == ['internal/cache/semantic_reuse_enforce_test.go'] and qualified_source[source_diff[0]] == '8aac8765e9122a620b9d2521962001635b9841033fa579b4c716a225799bd790'
checks['qualification_prior_success_and_race_failure_preserved'] = full_receipt['all_checks_pass'] is False and all(v['exit_code'] == (1 if v['name'] == 'race' else 0) for v in full_receipt['checks']) and 'DATA RACE' not in (DELIVERY / 'checks-01/race.log').read_text(encoding='utf-8-sig') and 'review not entered' in (DELIVERY / 'checks-01/race.log').read_text(encoding='utf-8-sig')
checks['qualification_fixed_full_AST_Reuse_ordinary_and_race_PASS'] = qualified['all_checks_pass'] is True and fixed_receipt['all_checks_pass'] is True and len(fixed_receipt['checks']) == 2 and all(v['exit_code'] == 0 and '^TestSemantic(AST|Reuse)' in v['command'] for v in fixed_receipt['checks'])
checks['source_current_before_after_qualified_identical'] = read(RUN / 'source-before.json') == read(RUN / 'source-after.json') == qualified_source and all(sha(SOURCE / key) == value for key, value in qualified_source.items())
checks['binary_bound_to_qualification_and_blackbox'] = sha(Path(qualified['binary'])) == qualified['binary_sha256'] == protocol['binary_sha256'] == read(DELIVERY / 'blackbox-01/receipt.json')['binary_sha256']
checks['blackbox_all11_actual_stream_true_PASS'] = read(DELIVERY / 'blackbox-01/receipt.json')['all_checks_pass'] is True and len(read(DELIVERY / 'blackbox-01/receipt.json')['cases']) == 11 and all(v['stream'] is True for v in read(DELIVERY / 'blackbox-01/receipt.json')['cases'].values())
before_files, after_files = read(RUN / 'preserved-before.json'), read(RUN / 'preserved-after.json')
checks['preserved_receipts_and_old_files_unchanged'] = before_files == after_files and all(sha(Path(key)) == value for key, value in after_files.items())
checks['bank_original33000_fingerprint_unchanged'] = read(RUN / 'bank-before.json') == read(RUN / 'bank-after.json') == read(OUT / 'final-v7-bank-before.json')
checks['execution_and_summary_PASS'] = execution['state'] == 'PASS' and execution['all_checks_pass'] is True and summary['all_checks_pass'] is True
checks['execution_cleanup_and_preservation_PASS'] = all(execution.get(k) is True for k in ('source_unchanged', 'prior_files_unchanged', 'binary_unchanged', 'cleanup_no_forced_dependencies', 'sleep_inhibition_released')) and not execution['cleanup_errors']

for value in family.values():
    value['positive_correct_hit_rate'] = value['correct_l3_hits'] / value['dispatched']
passed = all(checks.values())
review = dict(reviewed_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    all_checks_pass=passed, status='PASS' if passed else 'FAIL', goal_target_reached=passed and good >= required,
    scope='Independent raw/native/payload/exact-GT recount for one frozen C64/60s candidate; no service starts, production changes or raw changes.',
    checks=checks, observed=dict(requests=count, cohorts=dict(cohorts), correct_l3_hits=good,
        all_REPEAT_denominator=cohorts['REPEAT'], required_correct_REPEAT_hits=required,
        positive_correct_l3_hit_rate=good / cohorts['REPEAT'], overall_correct_l3_hit_rate=good / count,
        main_HTTP_errors=errors, wrong_reuse=wrong, NEW_reuse=new_reuse,
        application_peak=peak, paths=dict(paths), per_family=dict(sorted(family.items())),
        actual_Judge_requests=len(judge), reuse_shadow=reuse, origin_distribution=dict(origins)),
    correct_HIT_records=hit_sessions, process_closures=closures,
    qualification=dict(source_changed_since_full_suite=source_diff,
        old_full_suite_status='race timing failure retained, all other checks PASS; no DATA RACE diagnostic',
        replacement_validation='all AST/Reuse ordinary + race PASS; only TTL fixture/test assertions changed',
        production_source_unchanged=True, binary_sha256=qualified['binary_sha256']),
    evidence_sha256={str(path.relative_to(RUN)): sha(path) for path in (
        RUN / 'PROTOCOL.json', RUN / 'summary.json', RUN / 'execution.json', RUN / 'run.py',
        RUN / 'on/labels.jsonl', RUN / 'on/inputs.jsonl', FACE / 'aiperf/profile_export_raw.jsonl',
        FACE / 'aiperf/profile_export.jsonl', FACE / 'cache-before.json', FACE / 'cache-after.json',
        RUN / 'judge/closed.json', RUN / 'judge/requests.jsonl')},
    limitations=[
        '772-style actual HIT counts are measured from HTTP L3 headers and exact frozen GT, not AST coverage or model opinions.',
        'Zero Judge requests means this pool did not exercise the model-review path. Typed complete proofs can HIT without Judge; total HIT is not bounded by Equivalent opinions.',
        'Mock cyclic E/D/U policy stayed frozen; real judge accuracy, real upstream performance and formal B24 remain NOT_RUN.',
        'One candidate run, legacy execution core, no simultaneous baseline or variance/causal performance conclusion.',
        'Ordinary cache hits/misses are exact-layer counters; actual semantic L3 HITs reconcile separately.',
        'This audit verifies the original bank fingerprint receipts, not an independent second live database scan.'
    ])
with (RUN / 'independent-review.json').open('x', encoding='utf-8') as stream:
    json.dump(review, stream, ensure_ascii=False, indent=2, allow_nan=False)
print(json.dumps(dict(all_checks_pass=passed, observed=review['observed'],
    failed_checks=[key for key, value in checks.items() if not value]), ensure_ascii=False))
