"""Read-only eight-arm report, preserving native formulas and populations."""
from collections import Counter, defaultdict
import argparse
import csv
import gzip
import hashlib
import html
import importlib.util
import json
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TASK = HERE.parent
BASE = TASK.parent
ORDER = ('A', 'B', 'C', 'D', 'D', 'C', 'B', 'A')
sys.path.insert(0, str(BASE))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


previous = load('_retained_c30_report', BASE / 'dg22-c30-20261105/report.py')
read, lines, save = previous.read, previous.lines, previous.save


def choose(path):
    path = Path(path)
    return path if path.exists() else Path(str(path) + '.gz')


def digest(path):
    path = choose(path)
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def jsonl(path, records):
    with gzip.open(path, 'wt', encoding='utf-8') as stream:
        for value in records:
            stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + '\n')


def groups(detail, distribution):
    result = defaultdict(list)
    for r in detail:
        for key in ('ALL', r['cohort'], r['cache_status'], r['cohort'] + '/' + r['cache_status']):
            result[key].append(r)
    for key in ('HIT', 'MISS', 'DISABLED', 'MERGED', 'BYPASS', 'ERROR', 'NEW', 'REPEAT'):
        result.setdefault(key, [])
    output = {k: {'requests': len(v), 'TTFT_ms': distribution([r['ttft_ms'] for r in v]),
                  'delivery_TPOT_ms_per_Mock_unit': distribution([r['tpot_ms_per_Mock_unit'] for r in v])}
              for k, v in result.items()}
    count = len(detail)
    terms = {k: len(v)/count * sum(r['tpot_ms_per_Mock_unit'] for r in v)/len(v)
             for k, v in result.items() if k in ('HIT', 'MISS', 'DISABLED', 'MERGED', 'BYPASS', 'ERROR') and v}
    value = math.fsum(terms.values())
    mean = output['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg']
    return output, {'request_denominator': count, 'weighted_terms': terms,
                    'reconstructed_all_mean': value, 'direct_all_mean': mean,
                    'absolute_error': abs(mean-value), 'passed': math.isclose(value, mean, rel_tol=1e-12, abs_tol=1e-12),
                    'scope': 'request-equal arithmetic mean, all cache statuses retained; no work weighting'}


def guard_report(logs, detail, variant, cost, out):
    native = {r['response_request_id']: r for r in detail}
    costs = {r['request_id']: r for r in cost['requests']}
    phase, supported, submitted = Counter(), Counter(), Counter()
    contexts, stages, initial, issues = [], [], [], []
    hit_training = 0
    for log in logs:
        rid, ctx = log.get('request_id'), log.get('decode_guard_decision')
        if rid not in native:
            if costs.get(rid, {}).get('is_prime'):
                initial.append({'request_id': rid, 'cache_status': log.get('cache_status'),
                                'backend_id': log.get('backend_id'), 'status': log.get('status'),
                                'retries': log.get('retries', 0), 'guard': ctx,
                                'Do_calls': costs[rid].get('Do_calls')})
            continue
        row = native[rid]
        state = row['cache_status']
        hit_training += int(state in ('HIT', 'MERGED') and log.get('decode_guard_observation_submitted') is True)
        if variant == 'DG22' and state in ('MISS', 'DISABLED'):
            if not isinstance(ctx, dict):
                issues.append({'request_id': rid, 'issue': 'missing_guard_for_origin'})
            else:
                name = {'initialization': 'init', 'fit': 'fit', 'calibration': 'cal', 'evaluation': 'enforce'}.get(ctx.get('phase'), 'UNKNOWN')
                phase[name] += 1
                nodes = ctx.get('nodes') or []
                supported[name] += int(len(nodes) == 2 and all(n.get('supported') is True for n in nodes))
                if ctx.get('Chosen') != log.get('backend_id'):
                    issues.append({'request_id': rid, 'issue': 'guard_backend_mismatch'})
                if log.get('decode_guard_observation_submitted') is True:
                    submitted[name] += 1
        contexts.append({'request_id': rid, 'cache_status': state, 'backend_id': log.get('backend_id'),
                         'guard': ctx, 'observation_submitted': log.get('decode_guard_observation_submitted'),
                         'observation_at': log.get('decode_guard_observation_at'),
                         'exclusion': log.get('decode_guard_observation_exclusion')})
        begin, end = log.get('gateway_decision_started_elapsed_ms'), log.get('gateway_decision_completed_elapsed_ms')
        first = log.get('first_visible_ttft_ms')
        raw = costs.get(rid, {}).get('raw_stage_records') or []
        stages.append({'request_id': rid, 'cache_status': state, 'cohort': row['cohort'],
                       'backend_id': log.get('backend_id'),
                       'gateway_selection_ms': end-begin if type(begin) in (int, float) and type(end) in (int, float) else None,
                       'gateway_before_first_dispatch_ms': log.get('gateway_dispatch_started_elapsed_ms'),
                       'selection_to_first_visible_body_ms': first-end if type(first) in (int, float) and type(end) in (int, float) and first >= end else None,
                       'backend_queue_ms': raw[0].get('queue_wall_ms') if len(raw) == 1 else None,
                       'backend_prefill_ms': raw[0].get('prefill_wall_ms') if len(raw) == 1 else None,
                       'backend_decode_ms': raw[0].get('decode_wall_ms') if len(raw) == 1 else None,
                       'Do_calls': costs.get(rid, {}).get('Do_calls')})
    origins = [r for r in detail if r['cache_status'] in ('MISS', 'DISABLED')]
    learning = {
        'variant': variant, 'origin_population': len(origins), 'phase_counts': dict(phase),
        'phase_supported_both_nodes': dict(supported), 'observation_submitted_by_decision_phase': dict(submitted),
        'HIT_or_MERGED_submitted': hit_training, 'issues': issues,
        'anchor_at': next((r['guard'].get('anchor_at') for r in contexts if isinstance(r.get('guard'), dict) and r['guard'].get('anchor_at')), None),
        'accepted_fit_observations': None, 'accepted_calibration_observations': None,
        'accepted_samples_scope': 'UNKNOWN: submitted=true proves callback attempt, not M7 acceptance. Decision nodes retain directly witnessed cell fit/cal counts in context JSONL; no synthetic initial samples.',
        'training_origin_only_passed': (not issues and hit_training == 0 and sum(phase.values()) == len(origins)) if variant == 'DG22' else True,
        'initialization_requests': len(initial), 'initialization': initial,
    }
    jsonl(out/'decode-guard-context.jsonl.gz', contexts)
    jsonl(out/'request-stage-index.jsonl.gz', stages)
    save(out/'decode-guard-summary.json', learning)
    return learning


def provenance(gate, detail, cost, out):
    """Preserve per-HIT legacy evidence without upgrading intent to semantic truth."""
    full = gate.get('integrity', gate).get('strict_result', {})
    candidates = []
    def scan(value):
        if isinstance(value, dict):
            if isinstance(value.get('per_hit_records'), list):
                candidates.extend(value['per_hit_records'])
            for child in value.values():
                if isinstance(child, (dict, list)):
                    scan(child)
        elif isinstance(value, list):
            for child in value:
                if isinstance(child, (dict, list)):
                    scan(child)
    scan(full)
    legacy = {r.get('gateway_request_id'): r for r in candidates}
    physical = {r['request_id']: r for r in cost['requests']}
    records = []
    for row in detail:
        if row['cache_status'] != 'HIT':
            continue
        rid = row['response_request_id']
        p = physical.get(rid, {})
        records.append({'request_id': rid, 'label_id': row['label_id'], 'layer': row['layer'],
                        'Do_calls': p.get('Do_calls'), 'Do_zero': p.get('Do_calls') == 0,
                        'legacy_content_source_evidence': legacy.get(rid),
                        'same_question_scope_and_exact_entry': 'UNKNOWN',
                        'answer_correct_for_question': 'UNKNOWN', 'verdict': 'UNKNOWN',
                        'reason': 'Legacy content digest/intent agreement cannot prove exact semantic entry, full question equivalence, isolation scope or factual answer. Mock body is simulated output.'})
    jsonl(out/'HIT-provenance.jsonl.gz', records)
    return {'HIT_count': len(records), 'UNKNOWN': len(records), 'incorrect': 0,
            'verified_correct': 0, 'all_Do_zero': all(r['Do_zero'] for r in records),
            'all_answer_provenance_correct': True if not records else None,
            'scope': 'UNKNOWN is not a pass; no claim of factual model accuracy; exact questions and same-time candidate records may be separately audited without future prefill.'}


def report_arm(index, config, plan, campaign, output, tables):
    # kind="full" always selects the gateway path; factorial letter D is not direct.
    arm = tables.arm(index, 'full')
    if arm is None:
        return None
    out = output/f'arm-{index:02d}'
    with (out/'requests.csv').open(encoding='utf-8-sig', newline='') as f:
        detail = list(csv.DictReader(f))
    for r in detail:
        for key in ('ttft_ms', 'tpot_ms_per_Mock_unit'):
            r[key] = float(r[key])
        r['output_Mock_units'] = int(r['output_Mock_units'])
    batch = Path(arm['batch'])
    root = campaign/f'a{index:02d}'
    cost = read(batch/'backend-cost-verification.json')
    gate = read(Path(arm['verification']))
    logs = [r for r in lines(batch/'native/gateway.stdout.log') if r.get('msg') == 'request']
    native_ids = {r['response_request_id'] for r in detail}
    seen = Counter(r.get('request_id') for r in logs if r.get('request_id') in native_ids)
    marker = read(batch/'record-end-observation-verification.json')
    processor = read(batch/'native-processor-ownership-verification.json')
    layout = previous.validate_layout(plan, read(batch/'window.json'), read(batch/'launch.json'), marker, processor)
    witness = choose(batch/'layout-verification.json')
    if witness.exists():
        raw_worker_ids = {v.get('metadata', {}).get('worker_id') for v in lines(batch/'artifacts/profile_export_raw.jsonl')}
        identity = previous.validate_identity_proof(read(witness), read(batch/'artifacts/native-record-end-v1/registry.json'), list(lines(batch/'resources.jsonl')), raw_worker_ids)
    else:
        identity = {'passed': False, 'issues': ['missing_effective_identity_witness']}
    variant = 'B24' if config in ('A', 'B') else 'DG22'
    arm.update(configuration=config, variant=variant, cache_enabled=config in ('B', 'D'), layout=layout, effective_client_layout_witness=identity)
    arm['groups'], arm['TPOT_partition_check'] = groups(detail, tables.distribution)
    arm['memory_phases'], owned = previous.resource_phases(root, batch, read(batch/'window.json'))
    tables.write_csv(out/'owned-pid-creation-rss.csv', owned)
    arm['decode_guard'] = guard_report(logs, detail, variant, cost, out)
    arm['HIT_provenance'] = provenance(gate, detail, cost, out)
    arm['per_node'] = {}
    by_id = {r['response_request_id']: r for r in detail}
    for node in ('mock-a', 'mock-b'):
        stages = [(r, s) for r in cost['requests'] if not r.get('is_prime') for s in r.get('raw_stage_records', []) if s.get('backend_id') == node]
        arm['per_node'][node] = {
            'origin_calls': len(stages), 'work_Mock_units': sum(s['output_work_units'] for _, s in stages),
            'queue_ms': tables.distribution([s['queue_wall_ms'] for _, s in stages]),
            'prefill_ms': tables.distribution([s['prefill_wall_ms'] for _, s in stages]),
            'decode_ms': tables.distribution([s['decode_wall_ms'] for _, s in stages]),
            'client_TTFT_ms': tables.distribution([by_id[r['request_id']]['ttft_ms'] for r, _ in stages]),
            'client_TPOT_ms_per_Mock_unit': tables.distribution([by_id[r['request_id']]['tpot_ms_per_Mock_unit'] for r, _ in stages]),
        }
    resources = arm['resources']['roles']['gateway']
    arm['gateway_cpu_seconds_per_success'] = resources['observed_cpu_delta_sum_seconds']/len(detail)
    arm['gateway_peak_rss_bytes'] = resources['rss_sum_sample_peak_bytes']
    duration = arm['native_business_duration']['avg']
    arm['work_units_throughput'] = sum(r['output_Mock_units'] for r in detail)/duration
    arm['backend_executed_work_units_throughput'] = arm['backend_work_Mock_units']/duration
    arm['work_units_throughput_unit'] = 'all successful delivered Mock work units/native benchmark_duration; executed backend work reported separately; no true-model token claim'
    primes = [r for r in cost['requests'] if r.get('is_prime')]
    arm['initialization_cost'] = {'requests': len(primes), 'Do_calls': sum(r.get('Do_calls', 0) for r in primes),
                                  'nodes': dict(Counter(s.get('backend_id') for r in primes for s in r.get('raw_stage_records', []))),
                                  'native_population_excluded': True}
    init_pass = len(primes) == 4 and all(r.get('Do_calls') == 1 and len(r.get('raw_stage_records', [])) == 1 and r['raw_stage_records'][0].get('status') == 'completed' for r in primes)
    init_path = choose(batch/'native/prime/strict-initialization.json')
    if init_path.exists():
        init_pass = init_pass and read(init_path).get('passed') is True
    if variant == 'DG22':
        initial = arm['decode_guard']['initialization']
        init_pass = init_pass and len(initial) == 4 and all(isinstance(r.get('guard'), dict) and r['guard'].get('warmup') is True and r.get('retries') == 0 for r in initial)
    closure_path = choose(batch/'dual-backend-quiescence.json')
    closed = read(closure_path).get('passed') is True if closure_path.exists() else None
    counts = arm['completion_counts']
    arm['acceptance_checks'] = {
        'all_requests_successful': counts['issued'] == counts['successful_complete'],
        'no_errors_timeouts_cancellations': all(counts[k] == 0 for k in ('native_errors', 'cancelled', 'timeouts', 'failed')),
        'no_missing_records': counts['missing_request_records'] == counts['missing_TPOT'] == 0 and set(seen) == native_ids and all(n == 1 for n in seen.values()),
        'no_backend_leak': closed and cost.get('passed') is True,
        'actual_C30_w4_RP2': layout.get('passed') is True and identity.get('passed') is True,
        'resource_gates': read(batch/'final-resource-check.json').get('passed') is True and read(batch/'final-role-resource-check.json').get('passed') is True,
        'initialization_actual_four_origins': init_pass,
        'HIT_Do_zero': arm['HIT_provenance']['all_Do_zero'] and arm['unused_backend_calls_for_HIT'] == 0,
        'HIT_answer_provenance_correct': arm['HIT_provenance']['all_answer_provenance_correct'],
        'DG22_training_real_successful_origins_only': arm['decode_guard']['training_origin_only_passed'],
    }
    arm['source_log_join'] = {'native_requests': len(detail), 'joined_once': sum(n == 1 for n in seen.values())}
    save(out/'summary.json', arm)
    return arm


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, default=TASK/'plan.json')
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    plan_path, output = args.plan.resolve(), args.output_dir.resolve()
    if not output.is_relative_to(TASK) or output.exists():
        raise ValueError('Use a fresh output directory under this experiment; preserve previous reports')
    plan = read(plan_path)
    campaign = Path(plan['campaign_root'])
    order = tuple(plan.get('order', ORDER))
    if order != ORDER:
        raise ValueError('Frozen eight-arm configuration order differs')
    output.mkdir(parents=True)
    tables = previous.native_tables(output, campaign)
    arms, index = [], []
    for i, config in enumerate(order, 1):
        arm = report_arm(i, config, plan, campaign, output, tables)
        if arm is None:
            index.append({'index': i, 'configuration': config, 'status': 'NOT_MEASURED_OR_NOT_CLOSED', 'root': str(campaign/f'a{i:02d}')})
            continue
        arms.append(arm)
        batch = Path(arm['batch'])
        paths = [batch/'launch.json', batch/'window.json', Path(arm['source_native_json']), Path(arm['source_native_csv']),
                 Path(arm['raw_requests']), Path(arm['raw_HTTP_trace']), Path(arm['request_csv']), Path(arm['verification']),
                 batch/'backend-cost-verification.json', batch/'native/gateway.stdout.log', output/f'arm-{i:02d}/HIT-provenance.jsonl.gz']
        index.append({'index': i, 'configuration': config, 'status': 'CLOSED', 'files': [
            {'path': str(choose(p)), 'sha256': digest(p), 'bytes': choose(p).stat().st_size} for p in paths]})
    summary = {'schema': 'C30_cache_DG22_factorial_summary_v1', 'plan': str(plan_path), 'plan_sha256': digest(plan_path),
               'campaign_root': str(campaign), 'order': order, 'arms': arms,
               'scope': 'C30/w4/RP2/60s frozen heterogeneous Mock; B24 gateway baselines, no direct/C64/real-model measurement',
               'HIT_truth_scope': 'Mock replay provenance and full question equivalence require audit; no factual-model accuracy claim',
               'new_business_requests_from_report': 0}
    save(output/'SUMMARY.json', summary)
    save(output/'evidence-index.json', index)
    text = ['# C30 DG22 × 完整缓存', '',
            'A=B24关缓存；B=B24完整缓存；C=DG22关缓存；D=DG22完整缓存。保留全部原生请求，逐请求等权TPOT；Mock工作单位不是真实模型token。', '',
            '|臂/配置|成功|TTFT均值/P50/P95/P99 ms|全请求TPOT|HIT N/TPOT|MISS N/TPOT|RPS|真实Do|',
            '|---|---:|---|---:|---|---|---:|---:|']
    fmt = lambda v: f'{v:.5f}' if type(v) in (int, float) else 'UNKNOWN'
    for a in arms:
        t = a['native_TTFT_ms']; g = a['groups']
        text.append(f"|{a['index']}/{a['configuration']}|{a['issued']}|" + '/'.join(fmt(t[k]) for k in ('avg', 'p50', 'p95', 'p99')) +
                    f"|{fmt(g['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'])}|{g['HIT']['requests']}/{fmt(g['HIT']['delivery_TPOT_ms_per_Mock_unit']['avg'])}|{g['MISS']['requests']}/{fmt(g['MISS']['delivery_TPOT_ms_per_Mock_unit']['avg'])}|{fmt(a['native_request_throughput']['avg'])}|{a['real_backend_calls']}|")
    text += ['', '逐对裁决由独立 evaluate.py 读取 SUMMARY.json；未知证据不判胜。所有原生JSON/CSV/CLI和逐请求记录见 evidence-index.json。缓存来源/问题/隔离范围证据不全时，HIT正确性保留UNKNOWN。', '']
    (output/'ANALYSIS.md').write_text('\n'.join(text), 'utf-8')
    (output/'complete-metrics.html').write_text('<!doctype html><meta charset="utf-8"><title>C30 DG22 Cache</title><pre>' + html.escape(json.dumps(summary, ensure_ascii=False, indent=2)) + '</pre>', 'utf-8')
    print(json.dumps({'output': str(output), 'closed_arms': len(arms), 'native_requests': sum(a['issued'] for a in arms)}))


if __name__ == '__main__':
    main()
