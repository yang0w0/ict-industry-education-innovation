"""Independent frozen raw/GT/statistics audit. Run only after four-arm closure."""
import argparse
from collections import Counter
import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

import psutil

RUN = Path(__file__).resolve().parent
OUT = RUN.parent
SOURCE = OUT.parent / 'routecache-final-engineering-20261106'
DELIVERY = OUT.parent / 'l3-tail-fix-20261113-01'
OLD = RUN.with_name('aiperf-full-c32-2round-20261113-02')
ORDER = ['baseline_r1', 'gateway_r1', 'gateway_r2', 'baseline_r2']
PATHS = dict(baseline_r1='r1/baseline', gateway_r1='r1/gateway', gateway_r2='r2/gateway', baseline_r2='r2/baseline')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines() if line.strip()]


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def finite(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def close(a, b):
    return finite(a) and finite(b) and math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-6)


def stats(values):
    values = list(values)
    if not values:
        return dict(n=0, avg=None, p50=None, p95=None, p99=None)
    assert all(finite(value) for value in values)
    # Inclusive quantiles independently implement linear interpolation over n-1.
    cuts = statistics.quantiles(values, n=100, method='inclusive')
    return dict(n=len(values), avg=math.fsum(values) / len(values), p50=cuts[49], p95=cuts[94], p99=cuts[98])


def decode(raw):
    packets, stamps, content, finishes = [], [], [], []
    origin = None
    invalid = False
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
                    if choice.get('finish_reason') is not None:
                        finishes.append(choice['finish_reason'])
                    value = (choice.get('delta') or {}).get('content')
                    if isinstance(value, str):
                        content.append(value)
            except (ValueError, TypeError, AttributeError):
                invalid = True
    valid = bool(packets) and packets[-1] == '[DONE]' and packets.count('[DONE]') == 1 and finishes == ['stop'] and not invalid
    start = raw.get('start_perf_ns')
    interval = type(start) is int and bool(stamps) and all(type(value) is int for value in stamps) and stamps == sorted(stamps) and stamps[0] >= start
    return ''.join(content), origin, valid, (start, stamps[-1]) if interval else None


def bind(value, url):
    if isinstance(value, dict):
        return {key: bind(item, url) for key, item in value.items()}
    if isinstance(value, list):
        return [bind(item, url) for item in value]
    return url if value == '__OWNED_QDRANT_URL__' else value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--review', action='store_true')
    if not parser.parse_args().review:
        print('Prepared only. --review requires final execution/summary/comparison artifacts.')
        return
    assert not (RUN / 'independent-review.json').exists()
    assert (RUN / 'execution.json').is_file() and (RUN / 'summary.json').is_file() and (RUN / 'comparison.json').is_file(), 'Await root four-arm terminal and report notification'
    execution, summary, comparison = (read(RUN / name) for name in ('execution.json', 'summary.json', 'comparison.json'))
    protocol, profile, freeze = (read(RUN / name) for name in ('PROTOCOL.json', 'full-profile.json', 'audit_freeze.json'))
    qualified = read(DELIVERY / 'QUALIFIED.json')
    template = read(RUN / 'isolated/qdrant-template.json')
    prepared = read(RUN / 'isolated/PREPARED.json')
    checks, arms, samples, closures = {}, {}, {}, {}
    prompt_hashes, times = {}, []
    for name in ORDER:
        folder = RUN / PATHS[name]
        root = folder.parent
        face = folder.name
        labels = {row['session_id']: row for row in rows(root / 'labels.jsonl')}
        inputs = {row['session_id']: row['payload'] for row in rows(root / 'inputs.jsonl')}
        native = [row for row in rows(folder / 'aiperf/profile_export.jsonl') if row.get('metadata', {}).get('benchmark_phase', 'profiling') == 'profiling']
        by_id = {row['metadata']['x_request_id']: row for row in native}
        raw = [row for row in rows(folder / 'aiperf/profile_export_raw.jsonl') if row.get('metadata', {}).get('benchmark_phase', 'profiling') == 'profiling']
        records, intervals, sequences, ids = [], Counter(), [], []
        paths, cohorts, families = Counter(), Counter(), {}
        good = l3_good = wrong = errors = new_reuse = bad_intervals = 0
        payload_ok = sse_ok = stream_true = prompt_ok = True
        prompt_hashes[name] = set()
        for item in raw:
            meta = item['metadata']; sid = meta['conversation_id']; rid = meta['x_request_id']
            label = labels[sid]; n = by_id[rid]
            headers = {key.lower(): str(value) for key, value in n['trace_data']['response_headers'].items()}
            status, layer = headers.get('x-cache-status'), headers.get('x-cache-layer')
            answer, origin, valid, interval = decode(item)
            success = item.get('status') == 200 and valid and not item.get('error') and not n.get('error') and not meta.get('was_cancelled')
            reused = status in ('HIT', 'MERGED')
            correct = success and reused and label['cohort'] == 'REPEAT' and answer == label['expected_answer']
            good += correct; l3_good += correct and status == 'HIT' and layer == 'L3'
            wrong += reused and (label['cohort'] != 'REPEAT' or answer != label['expected_answer'])
            new_reuse += reused and label['cohort'] == 'NEW'; errors += not success
            paths[str(status) + '/' + str(layer)] += 1; cohorts[label['cohort']] += 1
            payload_ok &= item.get('payload') == inputs[sid]
            prompt = ''.join(message.get('content', '') for message in item['payload']['messages'] if message.get('role') == 'user')
            prompt_ok &= hashlib.sha256(prompt.encode()).hexdigest() == label['prompt_sha256']
            prompt_hashes[name].add(label['prompt_sha256'])
            stream_true &= item['payload'].get('stream') is True; sse_ok &= valid
            sequences.append(label['sequence']); ids.append(rid)
            if interval and valid:
                intervals[interval[0]] += 1; intervals[interval[1]] -= 1
            else:
                bad_intervals += 1
            if label['cohort'] == 'REPEAT':
                f = families.setdefault(label['family'], Counter()); f['dispatched'] += 1; f['correct_reuses'] += correct; f['correct_L3_hits'] += correct and status == 'HIT' and layer == 'L3'
            records.append(dict(request_id=headers.get('x-request-id'), status=status, layer=layer, origin=origin, success=success))
        active = peak = 0
        for stamp, change in sorted(intervals.items()):
            active += change; peak = max(peak, active)
        stages = []
        for logfile in sorted(folder.glob('mock-*.log')):
            for line in logfile.read_text(encoding='utf-8-sig', errors='replace').splitlines():
                at = line.find('{')
                if at >= 0:
                    try:
                        row = json.loads(line[at:])
                    except ValueError:
                        continue
                    if row.get('event') == 'mock_request_stages':
                        stages.append(row)
        stage_by_id = {row['request_id']: row for row in stages}
        visible = {row['request_id']: row for row in records}
        mapped = all(row.get('request_id') in visible for row in stages)
        completed, stage_classes, stage_statuses = Counter(), Counter(), Counter()
        visible_ok = True
        for stage in stages:
            request = visible.get(stage.get('request_id'))
            classification = 'unmapped' if request is None else 'speculative_discarded' if request['status'] in ('HIT', 'MERGED') else 'visible_origin'
            stage_classes[classification] += 1; stage_statuses[classification + '/' + str(stage.get('status'))] += 1
            if stage.get('status') == 'completed':
                completed[stage.get('backend_id')] += 1
            if classification == 'visible_origin':
                visible_ok &= stage.get('status') == 'completed' and stage.get('backend_id') == request['origin']
        origin_tpot = []
        for row in records:
            if row['status'] not in ('HIT', 'MERGED'):
                stage = stage_by_id.get(row['request_id'], {})
                units, wall = stage.get('output_work_units'), stage.get('decode_wall_ms')
                origin_tpot.append(wall / units if finite(wall) and finite(units) and units > 0 else None)
        receipt, exported, analyzed = (read(folder / n) for n in ('receipt.json', 'aiperf/profile_export_aiperf.json', 'analysis.json'))
        before, after = read(folder / 'cache-before.json'), read(folder / 'cache-after.json')
        count = len(raw); times.append((receipt.get('started_unix'), receipt.get('finished_unix')))
        native_window = (datetime.datetime.fromisoformat(exported['end_time']) - datetime.datetime.fromisoformat(exported['start_time'])).total_seconds()
        clone = 'G1' if root.name == 'r1' else 'G2'
        qconfig = read(Path(template[clone]['config']))
        owned_url = 'http://127.0.0.1:' + str(qconfig['service']['http_port'])
        started_gateway = read(folder / 'instance/started.json')
        shutdown_events = []
        for line in (folder / 'instance/gateway.log').open(encoding='utf-8-sig'):
            if 'semantic_shutdown_failed' in line:
                shutdown_events.append(json.loads(line[line.find('{'):]))
        ttft_values = [row['metrics']['time_to_first_token']['value'] for row in native]
        itl_values = [row['metrics']['inter_token_latency']['value'] for row in native]
        ttft, itl = stats(ttft_values), stats(itl_values)
        initial = {row['node_id']: row for row in receipt['initial_status']}; final = {row['node_id']: row for row in receipt['final_status']}
        delta_completed = {key: final[key]['completed'] - value['completed'] for key, value in initial.items()}
        planned = read(root / 'planned-configs.json')[face]
        ac = dict(raw_native_unique_one_to_one=count > 0 and count == len(native) == len(by_id) == len(set(ids)),
            complete_contiguous_original_prefix=len(set(sequences)) == count and sorted(sequences) == list(range(count)),
            exact_full_payload_and_prompt_SHA=payload_ok and prompt_ok, strict_stream_SSE_STOP_DONE=stream_true and sse_ok,
            balanced_5050=abs(cohorts['NEW'] - cohorts['REPEAT']) <= 1, main_HTTP_errors_zero=errors == 0,
            wrong_reuse_and_NEW_reuse_zero=wrong == new_reuse == 0,
            all_HIT_layers_known=all(row['layer'] in ('L1', 'L2', 'L3') for row in records if row['status'] == 'HIT'),
            actual_C32_application_peak=bad_intervals == 0 and active == 0 and 0 < peak <= 32,
            complete_exit0_native=receipt['state'] == 'finished' and receipt['aiperf_exit_code'] == 0 and exported['is_complete'] is True,
            export_all_dispatched_counts=count == exported['request_count']['avg'] == exported['completed_request_count']['avg'],
            actual_config_equals_frozen_full_profile=read(folder / 'instance/config.json') == planned == bind(profile['face_configs'][face], owned_url),
            C32_60s_actual_receipt=receipt['concurrency'] == 32 and receipt['dispatch_seconds'] == 60,
            backend_stages_unique_mapped=bool(stages) and len(stages) == len(stage_by_id) and mapped,
            visible_origins_all_completed_on_visible_node=visible_ok and all(row['request_id'] in stage_by_id for row in records if row['status'] not in ('HIT', 'MERGED')),
            all_completed_backend_work_reconciles=delta_completed == {key: completed[key] for key in initial},
            fresh_four_Mock_and_drained=len(initial) == 4 and all(value['completed'] == 0 and value['inflight'] == 0 for value in initial.values()) and all(value['inflight'] == 0 for value in final.values()),
            backend_nodes_known_and_no_rejections=all(row.get('backend_id') in initial for row in stages) and all(final[key]['rejected'] - initial[key]['rejected'] == 0 for key in initial),
            finite_visible_origin_Mock_TPOT=all(finite(value) for value in origin_tpot),
            native_TTFT_percentiles_full_sample=ttft['n'] == count and all(close(ttft[key], exported['time_to_first_token'][key]) for key in ('avg', 'p50', 'p95', 'p99')),
            native_ITL_mean_full_sample=itl['n'] == count and close(itl['avg'], exported['inter_token_latency']['avg']),
            native_RPS_observation_window_reconciles=native_window > 0 and close(count / native_window, exported['request_throughput']['avg']) and close(count / exported['request_throughput']['avg'], native_window),
            no_semantic_shutdown_failure=not shutdown_events,
            actual_candidate_binary_and_environment=receipt['gateway_sha256'] == started_gateway['executable_sha256'] == qualified['binary_sha256'] and started_gateway['required_environment'] == profile['required_environment'] and started_gateway['command'] == [qualified['binary'], '-config', str(folder / 'instance/config.json'), '-semantic-shutdown-drain', '8s', *profile['cli_args'][face]],
            native_version_013=exported.get('aiperf_version') == '0.13.0',
            analysis_raw_counts_match=analyzed['groups']['ALL']['dispatched'] == count and analyzed['groups']['ALL']['correct_cache_hits'] == good and analyzed['groups']['ALL']['correct_l3_hits'] == l3_good and analyzed['groups']['ALL']['errors'] == errors and analyzed['groups']['ALL']['wrong_reuse'] == wrong and analyzed['groups']['ALL']['paths'] == dict(paths),
            analysis_PASS=analyzed['all_checks_pass'] is True)
        if face == 'gateway':
            index_ready = read(folder / 'instance/index-ready.json')
            vector_warm = read(folder / 'instance/vector-warm-settled.json')
            ac['cold_full_33000_index_ready'] = index_ready['ready'] is True and index_ready['entries'] >= 33000
            ac['full_profile_vector_warm_attempted_and_terminal'] = vector_warm['disabled'] is False and vector_warm['stats']['vectorwarm_enabled'] is True and vector_warm['stats']['vectorwarm_attempts'] >= 1 and vector_warm['stats']['vectorwarm_result'] in ('ready', 'timeout', 'canceled', 'too_large', 'incomplete', 'invalid', 'error', 'superseded')
        if face == 'baseline':
            ac['baseline_no_reuse'] = good == 0 and not any(row['status'] in ('HIT', 'MERGED') for row in records)
        for name_close in ('aiperf-closed.json', 'instance/closed.json', *(f'mock-{i}-closed.json' for i in range(1, 5))):
            value = read(folder / name_close); closures[str((folder / name_close).relative_to(RUN))] = value
            ac['closed_' + name_close] = value['forced'] is False and value['exit_code'] == 0
        independent = dict(requests=count, repeat=cohorts['REPEAT'], new=cohorts['NEW'], errors=errors,
            correct_cache_reuses=good, correct_L3_hits=l3_good, wrong_reuse=wrong, new_reuse=new_reuse,
            positive_correct_reuse_rate=good / cohorts['REPEAT'], positive_correct_L3_rate=l3_good / cohorts['REPEAT'],
            paths=dict(paths), per_family=families, application_peak=peak,
            TTFT_ms=ttft, AIPerf_ITL_mean_ms=itl['avg'],
            all_request_Mock_TPOT_mean_ms_HIT_zero=math.fsum(origin_tpot) / count,
            origin_only_Mock_TPOT_mean_ms=math.fsum(origin_tpot) / len(origin_tpot) if origin_tpot else None,
            rps=exported['request_throughput']['avg'], native_window_seconds=native_window,
            benchmark_duration_seconds_separate=exported['benchmark_duration']['avg'], shutdown_events=shutdown_events,
            backend_classifications=dict(stage_classes), backend_statuses=dict(stage_statuses),
            cache_before=before, cache_after=after)
        reported = comparison['arms'][name]
        ac['report_arm_counts_and_metrics_match'] = all(independent[key] == reported[key] for key in ('requests', 'repeat', 'new', 'errors', 'correct_cache_reuses', 'correct_L3_hits', 'wrong_reuse', 'new_reuse')) and all(close(independent[key], reported[key]) for key in ('AIPerf_ITL_mean_ms', 'all_request_Mock_TPOT_mean_ms_HIT_zero', 'origin_only_Mock_TPOT_mean_ms', 'rps', 'native_window_seconds')) and all(close(ttft[key], reported['TTFT_ms'][key]) for key in ('avg', 'p50', 'p95', 'p99'))
        arms[name] = independent; checks[name] = ac
        samples[name] = dict(ttft=ttft_values, itl=itl_values, tpot=origin_tpot)

    pooled = {}
    for role in ('baseline', 'gateway'):
        names = [role + '_r1', role + '_r2']; count = sum(arms[name]['requests'] for name in names)
        window = sum(arms[name]['native_window_seconds'] for name in names)
        tpot = [value for name in names for value in samples[name]['tpot']]
        pooled[role] = dict(requests=count, TTFT_ms=stats(value for name in names for value in samples[name]['ttft']),
            AIPerf_ITL_mean_ms=stats(value for name in names for value in samples[name]['itl'])['avg'],
            all_request_Mock_TPOT_mean_ms_HIT_zero=math.fsum(tpot) / count,
            origin_only_Mock_TPOT_mean_ms=math.fsum(tpot) / len(tpot), rps=count / window, native_window_seconds=window)
        reported = comparison['pooled'][role]
        checks['pooled_' + role] = dict(full_sample_linear_percentiles=all(close(pooled[role]['TTFT_ms'][key], reported['TTFT_ms'][key]) for key in ('avg', 'p50', 'p95', 'p99')),
            request_weighted_ITL_and_TPOT=all(close(pooled[role][key], reported[key]) for key in ('AIPerf_ITL_mean_ms', 'all_request_Mock_TPOT_mean_ms_HIT_zero', 'origin_only_Mock_TPOT_mean_ms')),
            RPS_total_completed_over_sum_native_windows=close(pooled[role]['rps'], reported['rps']))

    global_checks = dict(four_arms_ABBA_order=protocol['order'] == ORDER and list(summary['arms']) == ORDER and all(times[i][1] <= times[i + 1][0] for i in range(3)),
        C32_60s_frozen=protocol['concurrency'] == 32 and protocol['dispatch_seconds'] == 60 and protocol['grace_seconds'] == 120,
        summary_execution_report_PASS=summary['all_checks_pass'] is True and execution['state'] == 'PASS' and comparison['all_checks_pass'] is True,
        frozen_measurement_files_unchanged=all(sha(RUN / name) == digest for name, digest in freeze['current_frozen_sha256'].items()),
        source803_qualified_unchanged=read(RUN / 'source-before.json') == read(RUN / 'source-after.json') == qualified['source_sha256'] and all(sha(SOURCE / name) == digest for name, digest in qualified['source_sha256'].items()) and len(qualified['source_sha256']) == 803 and qualified['state'] == 'PASS' and qualified['all_checks_pass'] is True,
        runner_and_config_binding=sha(RUN / 'run.py') == protocol['runner_sha256'] and sha(RUN / 'local_compare.py') == protocol['local_compare_sha256'] and sha(RUN / 'full-profile.json') == protocol['profile_sha256'] == qualified['frozen_profile_sha256'] and sha(RUN / 'source-before.json') == protocol['source_inventory_sha256'],
        binary_qualified=sha(Path(qualified['binary'])) == qualified['binary_sha256'] == protocol['binary_sha256'],
        original_pool_same_bytes_all_rounds=all(sha(RUN / round_name / filename) == sha(OUT / 'aiperf-hit30-c64-20261112-01/on' / filename) for round_name in ('r1', 'r2') for filename in ('inputs.jsonl', 'labels.jsonl')),
        all_24_arm_processes_closed_no_force=len(closures) == 24 and all(value['exit_code'] == 0 and value['forced'] is False for value in closures.values()))
    for role in ('embedding', 'reranker', 'judge', 'G1-qdrant', 'G2-qdrant'):
        value = read(RUN / (role + '-closed.json')); closures[role + '-closed.json'] = value
        global_checks['dependency_closed_' + role] = value['forced'] is False and value['exit_code'] in ((0,) if role == 'judge' else (0, 3221225786))
    identity_errors, live_owned = [], []
    for name, closed in closures.items():
        if name.endswith('aiperf-closed.json'):
            started = read((RUN / name).parent / 'receipt.json')
            started_pid, command = started['aiperf_pid'], started['command']
        else:
            started = read(RUN / name.replace('closed.json', 'started.json'))
            started_pid, command = started['pid'], started['command']
        if started_pid != closed['pid']:
            identity_errors.append(name)
        try:
            process = psutil.Process(closed['pid'])
            if process.is_running() and process.cmdline() == command:
                live_owned.append(dict(receipt=name, pid=closed['pid']))
        except psutil.NoSuchProcess:
            pass
    global_checks['all_29_process_identities_reconciled_and_exited'] = len(closures) == 29 and not identity_errors and not live_owned
    bindings = read(DELIVERY / 'checks-02/review-bindings.json')
    global_checks['qualification_independent_review_bindings_PASS'] = bindings['state'] == 'PASS' and bindings['all_checks_pass'] is True and bindings['source_count'] == 803 and bindings['binary_sha256'] == qualified['binary_sha256'] and bindings['qualified_sha256'] == sha(DELIVERY / 'QUALIFIED.json') and all(row['status'] == 'PASS' and sha(DELIVERY / 'checks-02' / name) == row['sha256'] for name, row in bindings['review_receipts'].items())
    global_checks['all_five_dependencies_and_execution_cleanup'] = len(closures) == 29 and execution['cleanup_no_forced_dependencies'] is True and not execution['cleanup_errors']
    before_files, after_files = read(RUN / 'preserved-before.json'), read(RUN / 'preserved-after.json')
    global_checks['prior_files_unchanged'] = before_files == after_files and all(sha(Path(name)) == digest for name, digest in after_files.items())
    old_seal = read(OLD / 'delivery-sha256.json')
    old_changed = [name for name, expected in old_seal['files'].items() if not (OLD / name).is_file() or sha(OLD / name) != expected]
    global_checks['old02_final_267file_seal_unchanged'] = len(old_seal['files']) == old_seal['file_count'] == 267 and sha(OLD / 'delivery-sha256.json') == freeze['old02_delivery_seal_sha256'] and not old_changed
    original = read(RUN / 'isolated/source-before.json'); original_changed = []
    for name, expected in original['inventory']['files'].items():
        role, relative = name.split('/', 1); path = Path(original['paths'][role]) / relative
        if not path.is_file() or path.stat().st_size != expected['bytes'] or sha(path) != expected['sha256']:
            original_changed.append(name)
    global_checks['original_storage_1331files_and_config_bytes_SHA_unchanged'] = len(original['inventory']['files']) == 1331 and original == read(RUN / 'isolated/source-after.json') and not original_changed and sha(Path(original['config']['path'])) == original['config']['sha256']
    global_checks['ordinary_copies_no_hardlinks_receipt'] = all(prepared[key] is True for key in ('all_checks_pass', 'source_and_original_config_unchanged', 'ordinary_independent_copies', 'no_hardlinks'))
    frozen_bank = read(OUT / 'final-v7-bank-before.json')
    for clone in ('G1', 'G2'):
        started = read(RUN / (clone + '-qdrant-started.json'))
        config = Path(template[clone]['config']); settings = read(config); owned = (RUN / 'isolated' / clone).resolve()
        clone_receipt = prepared['copies'][clone]
        copied_paths = [Path(settings['storage'][key]).resolve() for key in ('storage_path', 'snapshots_path', 'temp_path')]
        global_checks['owned03_command_config_and_paths_' + clone] = config.resolve().is_relative_to(owned) and sha(config) == clone_receipt['config_sha256'] and started['command'] == template[clone]['command'] == clone_receipt['command'] and started['command'][started['command'].index('--config-path') + 1] == str(config) and settings['service']['host'] == '127.0.0.1' and all(path.is_relative_to(owned) and str(path) == clone_receipt['data_paths'][key] for path, key in zip(copied_paths, ('storage_path', 'snapshots_path', 'temp_path'))) and clone_receipt['independent_files_no_hardlinks'] is True
        link_errors = []
        for base in copied_paths:
            for path in base.rglob('*'):
                stat = path.lstat()
                if path.is_symlink() or getattr(stat, 'st_file_attributes', 0) & 0x400 or (path.is_file() and stat.st_nlink != 1):
                    link_errors.append(str(path))
        global_checks['owned03_live_copy_has_no_links_' + clone] = not link_errors
        global_checks['fresh_cold_33000_bank_' + clone] = read(RUN / (clone + '-bank-before.json')) == frozen_bank and started['command'] == template[clone]['command']
    judge_rows = rows(RUN / 'judge/requests.jsonl'); jc_file = read(RUN / 'judge/closed.json'); jc = jc_file['counters']
    decision = ('equivalent', 'different', 'unknown'); delays = (20, 35, 50)
    counts = Counter(row['decision'] for row in judge_rows if row['valid'])
    sent = Counter(row['decision'] for row in judge_rows if row['valid'] and row['sent_success'])
    global_checks['Judge_log_status_closed_reconcile'] = jc['received'] == jc['completed'] == len(judge_rows) and jc['inflight'] == 0 and jc['invalid'] == jc['audit_errors'] == 0 and not jc_file['handler_failed'] and sha(RUN / 'judge/requests.jsonl') == jc_file['request_log_sha256'] and all(jc['decision_counts'][key] == counts[key] and jc['sent_decision_counts'][key] == sent[key] for key in decision)
    global_checks['Judge_EDU_original_script_frozen'] = sha(RUN / 'mock_judge.py') == protocol['mock_judge_sha256'] == protocol['original_judge_sha256'] and sorted(row['sequence'] for row in judge_rows) == list(range(1, len(judge_rows) + 1)) and all(row['decision'] == decision[(row['sequence'] - 1) % 3] and row['delay_ms'] == delays[(row['sequence'] - 1) % 3] for row in judge_rows)
    for name in ORDER:
        before, after = read(RUN / (name + '-judge-before.json')), read(RUN / (name + '-judge-after.json'))
        own = [row for row in judge_rows if before['received'] < row['sequence'] <= after['received']]
        own_ok = len(own) == after['received'] - before['received'] and after['inflight'] == 0 and all(row['text_meta']['current_question']['sha256'] in prompt_hashes[name] for row in own if row['valid'])
        if name.startswith('baseline'):
            own_ok &= not own
        else:
            reuse = arms[name]['cache_after']['semantic_l3']['reuse_shadow']
            own_ok &= reuse['active'] == 0 and len(own) <= reuse['calls_reserved'] <= 50000
        global_checks['Judge_requests_and_reservations_' + name] = own_ok
    listeners = [dict(pid=item.pid, port=item.laddr.port) for item in psutil.net_connections(kind='tcp') if item.status == 'LISTEN' and item.laddr.port in {28090, 28181, 28182, 28333, 28334, 29111, 29112, 29113, 29114, 29115}]
    global_checks['owned_fixed_ports_no_listeners'] = not listeners
    checks['global'] = global_checks
    passed = all(all(group.values()) for group in checks.values())
    measurement_integrity_pass = all(all(value for key, value in group.items() if not (key.startswith('closed_') or key in ('no_semantic_shutdown_failure', 'analysis_PASS'))) for name, group in checks.items() if name in ORDER)
    shutdown_failed = any(arms[name]['shutdown_events'] for name in ORDER) or any(not value['forced'] is False or value['exit_code'] != 0 for name, value in closures.items() if '/' in name)
    review = dict(measurement_integrity_pass=measurement_integrity_pass, state='PASS' if passed else 'FAILED_MEASUREMENT_INTEGRITY' if not measurement_integrity_pass else 'MEASURED_WITH_SHUTDOWN_ERRORS' if shutdown_failed else 'FAILED_RUNTIME_CHECKS', reviewed_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), all_checks_pass=passed,
        status='PASS' if passed else 'FAIL', checks=checks, arms=arms, pooled=pooled, process_closures=closures,
        Judge=dict(requests=len(judge_rows), decisions=dict(counts), write_errors=jc['write_errors']),
        old02_changed=old_changed, original_storage_changed=original_changed, live_fixed_listeners=listeners, live_owned_processes=live_owned, process_identity_errors=identity_errors,
        evidence_sha256={name: sha(RUN / name) for name in ('PROTOCOL.json', 'summary.json', 'execution.json', 'comparison.json', 'REPORT.md', 'audit_freeze.json')},
        limitations=['Local C32/60s ABBA Mock comparison, not old C32/600s PPU/formal acceptance.',
            'Baseline is a cache-off round-robin gateway using the same binary, not direct backend.',
            'Native ITL includes cached replay zeros. Server wall/work-unit TPOT is a separate request-weighted proxy, not real-model token generation speed.',
            'Warm BGE/Judge processes are shared across arms; native windows and dispatched balanced-prefix lengths differ.',
            'Writable clones may learn synthetic Mock answers; actual HIT/MERGED outputs are independently exact-GT checked at every layer.',
            'Semantic counters may include discarded staged lookup work; real delivered L3 HIT is counted only from actual HTTP headers and GT.',
            'Two rounds do not establish a confidence interval or real semantic Judge accuracy.',
            'Old02 preservation is limited to its final 267-file delivery seal. Mutable old02 Qdrant database bytes were excluded by that historical seal and cannot be certified unchanged. No old02 database was used by this run.'])
    with (RUN / 'independent-review.json').open('x', encoding='utf-8') as stream:
        json.dump(review, stream, ensure_ascii=False, indent=2, allow_nan=False)
    print(json.dumps(dict(all_checks_pass=passed, failures={name: [key for key, value in values.items() if not value] for name, values in checks.items() if not all(values.values())}, arms={name: {key: value[key] for key in ('requests', 'repeat', 'correct_cache_reuses', 'correct_L3_hits', 'errors', 'wrong_reuse', 'new_reuse')} for name, value in arms.items()})))


if __name__ == '__main__':
    main()
