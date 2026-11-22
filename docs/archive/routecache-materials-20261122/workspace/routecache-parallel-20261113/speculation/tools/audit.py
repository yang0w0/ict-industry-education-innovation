"""Offline, closed-arm-only audit; never starts services or writes owning trees."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def objects(path, prefixed=False):
    for line in path.open(encoding='utf-8-sig'):
        if prefixed:
            line = line[line.find('{'):] if '{' in line else ''
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            if line.lstrip().startswith('{'):
                raise


def unique(rows, key):
    result = {}
    for r in rows:
        k = r[key]
        if k in result:
            raise ValueError(f'duplicate {key}: {k}')
        result[k] = r
    return result


def stats(values):
    a = sorted(v for v in values if v is not None and math.isfinite(v))
    def p(q):
        if not a:
            return None
        pos = (len(a)-1)*q
        i = int(pos)
        return a[i]+(a[min(i+1, len(a)-1)]-a[i])*(pos-i)
    return dict(n=len(a), mean=sum(a)/len(a) if a else None,
                p50=p(.5), p95=p(.95), p99=p(.99), max=max(a) if a else None)


def residual_lower_bound(mock_elapsed_ms, do_start_ns, cancel_ns):
    # Mock receipt causally follows this sole Do. Its duration can be compared
    # with a gateway duration, never by subtracting their elapsed timestamps.
    if mock_elapsed_ms is None or mock_elapsed_ms <= 0 or do_start_ns is None or cancel_ns is None or cancel_ns < do_start_ns:
        return None
    return max(0., mock_elapsed_ms-(cancel_ns-do_start_ns)/1e6)


def delta_ms(end, start):
    return (end-start)/1e6 if end is not None and start is not None else None


def input_digest(path):
    return dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size)


def audit(folder, name, fingerprints):
    receipt = read(folder/'receipt.json')
    if receipt.get('state') != 'finished':
        raise ValueError(f'arm not closed: {folder}')
    if receipt.get('all_arm_processes_closed_normally') is not True:
        raise ValueError(f'arm lacks normal process closure proof: {folder}')
    paths = [folder/f for f in ['receipt.json', 'requests-audited.json',
             'backend-work-audited.json', 'instance/gateway.log', 'analysis.json',
             'aiperf/profile_export.jsonl']]
    paths += sorted(folder.glob('mock-*.log'))
    if (folder/'telemetry.jsonl').exists():
        paths.append(folder/'telemetry.jsonl')
    before = {str(p): input_digest(p) for p in paths}
    records = read(folder/'requests-audited.json')
    unique(records, 'gateway_request_id')
    logs = unique((g for g in objects(folder/'instance/gateway.log') if g.get('msg') == 'request'), 'request_id')
    native = unique(
        (dict(x, client_id=x['metadata']['x_request_id']) for x in objects(folder/'aiperf/profile_export.jsonl')), 'client_id')
    backend_audit = read(folder/'backend-work-audited.json')
    stage_rows = [s for p in sorted(folder.glob('mock-*.log')) for s in objects(p, True)
                  if s.get('event') == 'mock_request_stages']
    stages = unique(stage_rows, 'request_id')
    audited_stages = unique(backend_audit['records'], 'request_id')
    assert set(stages) == set(audited_stages), 'raw/audited Mock ID mismatch'
    assert set(native) == {r['client_request_id'] for r in records}, 'native/client ID mismatch'
    assert set(stages) <= {r['gateway_request_id'] for r in records}, 'unmapped Mock request'
    rows = []
    for r in records:
        gid = r['gateway_request_id']
        g, s = logs[gid], stages.get(gid)
        m = native[r['client_request_id']]['metrics']
        for metric in ('time_to_first_token', 'inter_token_latency'):
            assert not m.get(metric) or m[metric]['unit'] == 'ms', f'wrong metric unit: {metric}'
        ttft = m.get('time_to_first_token', {}).get('value')
        assert ttft is None or abs(ttft-r['native_ttft_ms']) < .001
        for key in ('output_work_units', 'status', 'backend_id', 'generation_done_elapsed_ms'):
            assert not s or s[key] == audited_stages[gid][key], f'raw work mismatch: {gid}/{key}'
        calls = g.get('semantic_overlap_do_calls')
        start, cancel = g.get('semantic_overlap_do_start_elapsed_ns'), g.get('semantic_overlap_cancel_requested_elapsed_ns')
        released = g.get('semantic_overlap_work_released_elapsed_ns')
        assert calls is None or calls <= 1, f'multiple business Do: {gid}'
        row = dict(arm=name, gateway_id=gid, client_id=r['client_request_id'],
            session_id=r['session_id'], cohort=r['cohort'], cache=r['cache_status'],
            correct_hit=r['correct_l3_hit'], success=r['success'], wrong_reuse=r.get('wrong_reuse'),
            native_ttft_ms=ttft, native_itl_ms=m.get('inter_token_latency', {}).get('value'),
            client_start_perf_ns=r.get('http_start_perf_ns'), client_done_perf_ns=r.get('http_end_perf_ns'),
            stage1_verdict=g.get('request_execution_stage1_verdict'),
            lookup_joined=g.get('request_execution_lookup_joined'), do_calls=calls,
            selected_outcome=g.get('request_execution_selected_outcome'),
            lookup_finished_gateway_ns=g.get('request_execution_lookup_finished_elapsed_ns'),
            cleanup_done_gateway_ns=g.get('request_execution_cleanup_done_elapsed_ns'),
            gateway_callback_entered=g.get('request_execution_pre_adapter_callback_entered'),
            dispatch_wait_ms=(g['request_execution_dispatch_wait_ns']/1e6 if 'request_execution_dispatch_wait_ns' in g else None),
            do_start_gateway_ns=start, cancel_requested_gateway_ns=cancel,
            do_return_gateway_ns=g.get('semantic_overlap_do_return_elapsed_ns'),
            work_released_gateway_ns=released, local_cancel_to_release_ms=delta_ms(released, cancel),
            mock_arrival_observed=s is not None, mock_backend=s.get('backend_id') if s else None,
            mock_prefill_start_ms=s.get('prefill_start_elapsed_ms') if s else None,
            mock_decode_start_ms=s.get('decode_start_elapsed_ms') if s else None,
            mock_cancel_effective_ms=None, mock_termination_record=s is not None,
            mock_generation_done_ms=s.get('generation_done_elapsed_ms') if s else None,
            mock_status=s.get('status') if s else None,
            mock_output_work_units=s.get('output_work_units') if s else None,
            mock_queue_ms=s.get('queue_wall_ms') if s else None,
            mock_prefill_ms=s.get('prefill_wall_ms') if s else None,
            mock_decode_ms=(s['decode_wall_ms'] if s and s.get('decode_start_elapsed_ms', 0) > 0 else None),
            mock_decode_sleep_ms=s.get('decode_sleep_sum_ms') if s else None,
            raw_decode_invalid=bool(s and s.get('decode_start_elapsed_ms', 0) <= 0),
            cancel_to_mock_generation_done_lower_bound_ms=residual_lower_bound(
                s.get('generation_done_elapsed_ms') if s else None, start, cancel),
            exact_remote_cancel_to_stop_ms=None)
        rows.append(row)
    analysis = read(folder/'analysis.json')
    telemetry = list(objects(folder/'telemetry.jsonl')) if (folder/'telemetry.jsonl').exists() else []
    samples = [sum(n['inflight'] for n in t['nodes']) for t in telemetry if len(t.get('nodes', [])) == 4]
    per_node = {node: max((n['inflight'] for t in telemetry for n in t.get('nodes', []) if n['node_id'] == node), default=None)
                for node in sorted({n['node_id'] for t in telemetry for n in t.get('nodes', [])})}
    shutdown_path = folder.parent/'semantic-shutdown-ack.json'
    if shutdown_path.exists():
        before[str(shutdown_path)] = input_digest(shutdown_path)
    shutdown = read(shutdown_path) if shutdown_path.exists() else None
    result = dict(name=name, n=len(rows), gateway_sha256=receipt.get('gateway_sha256'), mock_sha256=receipt.get('mock_sha256'),
        closed=receipt.get('state'), all_processes_closed_normally=receipt.get('all_arm_processes_closed_normally'),
        backend_audit_checks=backend_audit.get('checks'), original_checks_pass=analysis.get('all_checks_pass'),
        shutdown=shutdown, strict_zero_queue_stop=(shutdown.get('pending_semantic_tasks') == 0 and
            shutdown.get('active_work_after_join') == 0 and shutdown.get('worker_joined') is True and
            shutdown.get('forced_cancel') is False) if shutdown else None,
        sampled_mock_inflight_sum_max=max(samples) if samples else None, sampled_node_inflight_peak=per_node,
        telemetry_samples=len(samples), application_http_concurrency=analysis.get('http_concurrency'),
        native_rps=analysis.get('native', {}).get('request_throughput', {}).get('avg'),
        native_duration_seconds=analysis.get('native', {}).get('benchmark_duration', {}).get('avg'),
        groups={})
    for group, rr in groups(rows).items():
        result['groups'][group] = summarize(rr)
    after = {p: input_digest(Path(p)) for p in before}
    assert before == after, 'inputs changed during audit'
    fingerprints.update(before)
    return rows, result


def groups(rows):
    return dict(ALL=rows, HIT=[r for r in rows if r['correct_hit']],
        MISS=[r for r in rows if r['cache'] == 'MISS'], NEW=[r for r in rows if r['cohort'] == 'NEW'])


def summarize(rr):
    seen = [r for r in rr if r['mock_arrival_observed']]
    return dict(n=len(rr), success=sum(r['success'] for r in rr), wrong_reuse=sum(bool(r['wrong_reuse']) for r in rr),
        correct_hits=sum(r['correct_hit'] for r in rr), do_calls=sum(r['do_calls'] or 0 for r in rr),
        do_missing=sum(r['do_calls'] is None for r in rr), no_do=sum(r['do_calls'] == 0 for r in rr),
        mock_arrivals=len(seen), do_without_remote_record=sum(bool(r['do_calls']) and not r['mock_arrival_observed'] for r in rr),
        mock_status_counts=dict(Counter(r['mock_status'] for r in seen)),
        output_work_units=sum(r['mock_output_work_units'] for r in seen),
        units_missing=len(rr)-len(seen), zero_unit_arrivals=sum(r['mock_output_work_units'] == 0 for r in seen),
        lookup_not_joined=sum(r['lookup_joined'] is not True for r in rr),
        negative_local_release_intervals=sum(r['local_cancel_to_release_ms'] is not None and r['local_cancel_to_release_ms'] < 0 for r in rr),
        prefill_sum_ms=sum(r['mock_prefill_ms'] or 0 for r in seen),
        decode_sum_ms=sum(r['mock_decode_ms'] or 0 for r in seen),
        invalid_raw_decode_records=sum(r['raw_decode_invalid'] for r in seen),
        native_ttft_ms=stats([r['native_ttft_ms'] for r in rr]),
        native_itl_ms=stats([r['native_itl_ms'] for r in rr]),
        dispatch_wait_ms=stats([r['dispatch_wait_ms'] for r in rr]),
        local_cancel_to_release_ms=stats([r['local_cancel_to_release_ms'] for r in rr]),
        residual_stop_lower_bound_ms=stats([r['cancel_to_mock_generation_done_lower_bound_ms'] for r in rr]),
        residual_stop_lower_bound_sum_ms=sum(r['cancel_to_mock_generation_done_lower_bound_ms'] or 0 for r in rr),
        stage1_counts=dict(Counter(r['stage1_verdict'] for r in rr)))


def reduction(a, b):
    return (1-b/a)*100 if a and b is not None else None


def compare(arms, controls, candidates):
    def pool(names):
        rows = [r for n in names for r in arms[n][0]]
        duration = sum(arms[n][1]['native_duration_seconds'] for n in names)
        return dict(groups={g:summarize(rr) for g, rr in groups(rows).items()},
                    rps=len(rows)/duration, strict_zero_queue_stop_all=all(arms[n][1]['strict_zero_queue_stop'] for n in names),
                    sampled_mock_inflight_sum_max=max(arms[n][1]['sampled_mock_inflight_sum_max'] for n in names))
    a, b = pool(controls), pool(candidates)
    pairs = []
    for x, y in zip(controls, candidates):
        ga, gb = arms[x][1]['groups'], arms[y][1]['groups']
        pairs.append(dict(control=x, candidate=y, ttft_p99_reduction_pct=reduction(ga['ALL']['native_ttft_ms']['p99'],gb['ALL']['native_ttft_ms']['p99']),
            miss_ttft_p99_reduction_pct=reduction(ga['MISS']['native_ttft_ms']['p99'],gb['MISS']['native_ttft_ms']['p99'])))
    return dict(control=a, delay100=b, pairs=pairs,
        ttft_p99_reduction_pct=reduction(a['groups']['ALL']['native_ttft_ms']['p99'],b['groups']['ALL']['native_ttft_ms']['p99']),
        miss_ttft_p99_reduction_pct=reduction(a['groups']['MISS']['native_ttft_ms']['p99'],b['groups']['MISS']['native_ttft_ms']['p99']),
        all_request_native_itl_reduction_pct=reduction(a['groups']['ALL']['native_itl_ms']['mean'],b['groups']['ALL']['native_itl_ms']['mean']),
        rps_change_pct=(b['rps']/a['rps']-1)*100)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--route-root', type=Path, required=True)
    ap.add_argument('--history-root', type=Path)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    own = Path(__file__).resolve().parents[1]
    out = args.out.resolve()
    if not out.is_relative_to(own):
        ap.error('--out must stay under this speculation directory')
    route = args.route_root.resolve()
    history = args.history_root or route.parent/'l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03'
    selected = [('history/'+n, history/n/'gateway') for n in ['r1','r2']]
    selected += [('independent/'+n, route/'runs/independent-route-spec-01'/n/'gateway') for n in ['05-R0','06-P100','07-P100','08-R0']]
    selected += [('combination/'+n, route/'runs/combination-target-01'/n/'gateway') for n in ['01-R1','02-RP100','03-RP100','04-R1']]
    fingerprints, arms = {}, {}
    for name, folder in selected:
        arms[name] = audit(folder, name, fingerprints)
    comparisons = dict(independent=compare(arms, ['independent/05-R0','independent/08-R0'], ['independent/06-P100','independent/07-P100']),
        combination=compare(arms, ['combination/01-R1','combination/04-R1'], ['combination/02-RP100','combination/03-RP100']))
    historical = summarize([r for n in ['history/r1','history/r2'] for r in arms[n][0] if r['correct_hit']])
    assert all(input_digest(Path(p)) == expected for p, expected in fingerprints.items()), 'input changed before export'
    out.mkdir(parents=True, exist_ok=True)
    for name, data in [('summary.json',dict(arms={n:v[1] for n,v in arms.items()}, historical_hit=historical, comparisons=comparisons)),
                       ('INPUTS-SHA256.json', fingerprints)]:
        (out/name).write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    rows = [r for v in arms.values() for r in v[0]]
    with (out/'requests.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(dict(arms=len(arms), requests=len(rows), historical_hits=historical['n'],
        historical_extra_units=historical['output_work_units'], reductions={n:c['ttft_p99_reduction_pct'] for n,c in comparisons.items()})))


if __name__ == '__main__':
    main()
