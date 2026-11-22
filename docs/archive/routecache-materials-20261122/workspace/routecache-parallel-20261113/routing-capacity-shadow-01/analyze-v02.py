"""Closed-log capacity diagnostics only. Never predict with outcome fields."""
import argparse
import collections
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ORIGIN = ROOT.parent.parent / 'routecache-origin-routing-goal-20261113-01'
ARMS = [('combination-target-01', '06-R1', 'C500'),
        ('combination-target-01', '07-R1', 'C500'),
        ('routing-wc08-screen-02', '02-G-WC08', 'WC08'),
        ('routing-wc08-screen-02', '03-G-WC08', 'WC08')]
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))


def numeric(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def stats(values):
    good = sorted(x for x in values if numeric(x))
    def q(p):
        if not good:
            return None
        position = (len(good)-1)*p
        i = int(position)
        return good[i] if i+1 == len(good) else good[i]+(good[i+1]-good[i])*(position-i)
    return dict(n=len(values), known=len(good), unknown=len(values)-len(good),
        minimum=good[0] if good else None, maximum=good[-1] if good else None,
        p50=q(.5), p95=q(.95), p99=q(.99), mean=sum(good)/len(good) if good else None)


def phase(elapsed):
    return 'UNKNOWN' if elapsed is None else '0-2s' if elapsed < 2 else '2-5s' if elapsed < 5 else '5-15s' if elapsed < 15 else '15s+'


def age_band(age):
    return 'UNKNOWN' if not numeric(age) or age < 0 else '0-1s' if age < 1000 else '1-2s' if age < 2000 else '2-3s' if age < 3000 else '3s+'


def counter_rows(rows, dimensions):
    groups = collections.defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in dimensions)].append(row)
    result = []
    for key, members in groups.items():
        known = [r for r in members if r['published_queue_positive'] is not None and r['actual_queue_positive'] is not None]
        c = collections.Counter()
        for row in known:
            predicted, actual = row['published_queue_positive'], row['actual_queue_positive']
            c['TP' if predicted and actual else 'FP' if predicted else 'FN' if actual else 'TN'] += 1
        zero = [r for r in members if r['published_queue_positive'] is False and r['actual_queue_positive'] is not None]
        result.append(dict(zip(dimensions, key), n=len(members),
            queue_indicator_known=sum(r['published_queue_positive'] is not None for r in members),
            actual_queue_reference_known=sum(r['actual_queue_positive'] is not None for r in members),
            confusion_denominator=len(known), confusion_unknown=len(members)-len(known), **dict(c),
            zero_indicator_reference_n=len(zero), zero_indicator_actual_positive=sum(r['actual_queue_positive'] for r in zero),
            zero_indicator_risk=sum(r['actual_queue_positive'] for r in zero)/len(zero) if zero else None,
            FN_rate_given_actual_positive=c['FN']/(c['TP']+c['FN']) if c['TP']+c['FN'] else None,
            FP_rate_given_actual_negative=c['FP']/(c['FP']+c['TN']) if c['FP']+c['TN'] else None,
            projected_inflight=stats([r['local_projected_inflight'] for r in members]),
            native_ttft_ms_visible_only=stats([r['native_ttft_ms'] for r in members if r['classification']=='visible_origin']),
            same_backend_first_content_ms=stats([r['mock_first_content_ms'] for r in members]),
            mock_queue_wall_ms=stats([r['mock_queue_wall_ms'] for r in members]),
            mock_prefill_ms=stats([r['mock_prefill_ms'] for r in members])))
    return result


def export(out, name, rows):
    with (out / (name+'.jsonl')).open('x', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False)+'\n')
    with (out / (name+'.csv')).open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k,v in row.items()} for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    assert out.is_relative_to(ROOT) and out != ROOT
    out.mkdir(exist_ok=False)
    inputs, actual_rows, candidates, arm_summary = [], [], [], []
    all_client_ids = set()
    def bind(path):
        inputs.append(dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size))
    for batch, arm, policy in ARMS:
        base = ORIGIN / 'runs' / batch / arm / 'gateway'
        paths = [base / f for f in ['requests-audited.json', 'backend-work-audited.json', 'instance/gateway.log', 'instance/config.json', 'receipt.json', 'aiperf/profile_export.jsonl']]
        for path in paths:
            bind(path)
        audit = read(paths[0])
        byid = {r['gateway_request_id']: r for r in audit}
        assert len(byid) == len(audit)
        for row in audit:
            assert row['client_request_id'] not in all_client_ids
            all_client_ids.add(row['client_request_id'])
        stages = collections.defaultdict(list)
        for row in read(paths[1])['records']:
            stages[row['request_id']].append(row)
        receipt = read(base / 'receipt.json')
        prior_mock = {r['node_id']: r for r in receipt['initial_status']}
        mapping = {'bench-0-'+r['node_id'].rsplit('-',1)[1]: r['node_id'] for r in receipt['initial_status']}
        logs = {}
        skipped_plain = collections.Counter()
        plain = ('RouteCache Gateway 启动', '监听地址:', '已注册模型:', '- test-retrieval-opt', '- test-retrieval-other', '鉴权:', '缓存:', '[startup]')
        with paths[2].open(encoding='utf-8-sig') as stream:
            for line in stream:
                line = line.strip()
                if not line:
                    continue
                if not line.startswith('{'):
                    assert line.startswith(plain), line[:100]
                    skipped_plain[line] += 1
                    continue
                row = json.loads(line)
                if row.get('msg') == 'request' and row.get('request_id') in byid:
                    assert row['request_id'] not in logs
                    logs[row['request_id']] = row
        assert logs.keys() == byid.keys()
        def decision_time(log):
            evidence = log.get('route_decision_evidence') or []
            return evidence[0]['decision_timestamp'] if evidence else (log.get('decode_guard_decision') or {}).get('SelectedAt')
        decision_stamps = [datetime.fromisoformat(decision_time(r)).timestamp() for r in logs.values() if decision_time(r)]
        first = min(decision_stamps) if decision_stamps else None
        local = []
        # Original completion ordering is intentionally irrelevant to phase anchor.
        for rid, log in logs.items():
            a = byid[rid]
            do_count = log.get('semantic_overlap_do_calls')
            offsets = log.get('gateway_dispatch_attempts_elapsed_ms') or []
            actual_count = do_count if isinstance(do_count, int) and do_count >= 0 else len(offsets) if offsets else None
            evidence = log.get('route_decision_evidence') or []
            e = evidence[0] if len(evidence) == 1 else {}
            guard = log.get('decode_guard_decision') or {}
            dtime = decision_time(log)
            elapsed = datetime.fromisoformat(dtime).timestamp()-first if dtime and first is not None else None
            fields = {(f['candidate_backend_id'], f['field']): f for f in e.get('fields', [])}
            scores = {s['backend_id']: s for s in e.get('candidate_scores', [])}
            nodes = {n['instance_id']: n for n in guard.get('nodes', [])}
            selected = log.get('semantic_overlap_attempt_backend_id') if actual_count == 1 else None
            if not selected and actual_count == 1:
                selected = log.get('backend_id')
            chosen = e.get('selected_backend') or guard.get('Chosen')
            # A unique same-ID Mock stage plus a single Do supports exact backend binding.
            matches = [s for s in stages[rid] if mapping.get(selected) == s['backend_id']] if selected else []
            stage = matches[0] if actual_count == 1 and len(matches) == 1 and len(stages[rid]) == 1 else None
            identity_safe = actual_count == 1 and stage is not None and chosen == selected
            assert actual_count == len(offsets), (batch,arm,rid,actual_count,len(offsets))
            if actual_count is None:
                indexes = [None]
            else:
                indexes = list(range(actual_count))
            for index in indexes:
                single = actual_count == 1
                current_stage = stage if single else None
                selected_fields = {name: fields.get((selected, name), {}) for name in ['queue_depth','backend_running','effective_inflight','gateway_concurrency','ewma_ttft_ms','concurrency_scale']}
                q = selected_fields['queue_depth']
                queue_valid = q.get('valid') is True and numeric(q.get('value')) and bool(q.get('source_sample_timestamp')) and numeric(q.get('age_at_decision_ms')) and q.get('age_at_decision_ms') >= 0
                queue_positive = q['value'] > 0 if identity_safe and queue_valid else None
                n = nodes.get(selected, {}) if identity_safe else {}
                cls = current_stage.get('classification') if current_stage else 'UNKNOWN'
                status = current_stage.get('status') if current_stage else None
                qwall = current_stage.get('queue_wall_ms') if current_stage else None
                # A zero from an incomplete generation alone is not a reference.
                # Here the same Mock record may independently prove queue completion:
                # prefill_end is assigned only AFTER queue/prefill sleeps complete.
                pe = current_stage.get('prefill_end_elapsed_ms') if current_stage else None
                ps = current_stage.get('prefill_start_elapsed_ms') if current_stage else None
                qe = current_stage.get('queue_end_elapsed_ms') if current_stage else None
                queue_phase_proven = numeric(pe) and numeric(ps) and numeric(qe) and pe > 0 and pe >= ps and abs(qe-ps) < .0011
                actual_q = qwall > 0 if numeric(qwall) and (status == 'completed' or queue_phase_proven or qwall > 0) else None
                first_body = current_stage.get('first_content_elapsed_ms') if current_stage else None
                if not numeric(first_body) or first_body <= 0:
                    first_body = None
                mock = prior_mock.get(mapping.get(selected), {})
                reasons = []
                if not e:
                    reasons.append('lean_log_no_candidate_queue_value_validity_age')
                if not identity_safe:
                    reasons.append('attempt_backend_snapshot_binding_unknown')
                if not queue_valid:
                    reasons.append('queue_snapshot_unavailable_or_invalid')
                if actual_q is None:
                    reasons.append('actual_queue_reference_missing_or_censored_cancelled_zero')
                reasons += ['no_registry_epoch_or_actual_attempt_seq', 'no_scrape_sequence_or_scrape_generation', 'no_generation_cumulative_admission_at_scrape_and_Do', 'no_cross_request_Do_monotonic_origin']
                row = dict(batch=batch, arm=arm, policy=policy, request_id=rid, client_request_id=a['client_request_id'],
                    row_key=f'{batch}/{arm}/{rid}/loggedDo{index}', actual_Do_index=index,
                    actual_Do_count=actual_count, retry_or_multi_attempt=actual_count > 1 if actual_count is not None else None,
                    attempt_id_runtime=None, actual_attempt_seq=None, registry_epoch=None,
                    selected_backend=selected if single else None, backend_binding_known=identity_safe,
                    backend_generation_request_scalar=log.get('backend_identity_generation') if single else None,
                    generation_scope='request selected scalar only; no epoch, scrape-generation or cumulative-admission identity',
                    decision_timestamp=dtime, seconds_from_earliest_recorded_decision=elapsed, phase=phase(elapsed),
                    speed_fixture_group='fast' if selected in ('bench-0-1','bench-0-2') else 'slow' if selected in ('bench-0-3','bench-0-4') else 'UNKNOWN',
                    snapshot_selected_backend=chosen, selected_snapshot_matches_Do=chosen == selected if single else None,
                    local_raw_inflight=n.get('raw_inflight'), local_reserved=n.get('reserved'), local_projected_inflight=n.get('projected_inflight'),
                    local_projected_source='decode_guard.nodes predipatch snapshot' if n else 'UNKNOWN',
                    queue_value=q.get('value') if queue_valid else None, queue_valid=q.get('valid'), queue_source=q.get('source'),
                    queue_source_sample_timestamp=q.get('source_sample_timestamp'), queue_age_at_decision_ms=q.get('age_at_decision_ms'),
                    queue_age_band=age_band(q.get('age_at_decision_ms')), queue_sample_generation=None, scrape_seq=None,
                    published_queue_positive=queue_positive,
                    backend_running=selected_fields['backend_running'].get('value') if selected_fields['backend_running'].get('valid') else None,
                    effective_inflight=selected_fields['effective_inflight'].get('value'),
                    ttft_prior_valid=selected_fields['ewma_ttft_ms'].get('valid'),
                    ttft_prior_cold='cold_or_fallback' if selected_fields['ewma_ttft_ms'].get('valid') is False else 'valid' if selected_fields['ewma_ttft_ms'].get('valid') is True else 'UNKNOWN_lean',
                    same_generation_admission_delta=None, corrected_arrival_queue_prediction=None,
                    corrected_prediction_reason='UNKNOWN: missing scrape-sequence/generation plus cumulative-admission before scrape and Do; not reconstructed from end logs',
                    actual_Do_start_elapsed_ns=log.get('semantic_overlap_do_start_elapsed_ns') if single else None,
                    actual_Do_offset_ms=offsets[index] if index is not None and index < len(offsets) else None,
                    classification=cls, mock_stage_status=status, actual_queue_positive=actual_q,
                    actual_queue_reference='completed_same_attempt' if status == 'completed' else 'queue_phase_completed_despite_incomplete_generation' if queue_phase_proven else 'partial_observed_positive' if actual_q else 'UNKNOWN_cancelled_or_missing',
                    queue_phase_completion_proven=queue_phase_proven,
                    mock_queue_wall_ms=qwall, mock_queue_rule_ms=current_stage.get('queue_rule_ms') if current_stage else None,
                    mock_prefill_ms=current_stage.get('prefill_wall_ms') if current_stage else None,
                    mock_first_content_ms=first_body,
                    first_content_scope='Mock-relative generation observation, not calibrated gateway O or client delivery',
                    client_cache_status_offline=a['cache_status'], cohort_offline=a['cohort'],
                    cache_replay_won_offline=a['cache_status'] in ('HIT','MERGED'),
                    cancel_requested_elapsed_ns_offline=log.get('semantic_overlap_cancel_requested_elapsed_ns'),
                    native_ttft_ms=a['native_ttft_ms'],
                    gateway_dispatch_to_visible_ms=(log['first_visible_ttft_ns']/1e6-log.get('gateway_dispatch_started_elapsed_ms',0)) if cls == 'visible_origin' and numeric(log.get('first_visible_ttft_ns')) else None,
                    gateway_visible_scope='only selected visible origin; includes delivery and upstream waiting',
                    prior_mock_queue_knee=mock.get('queue_threshold'),
                    missing_or_censor_reasons=reasons)
                actual_rows.append(row)
                local.append(row)
            for backend in sorted(set(nodes) | set(scores)):
                f = {name: fields.get((backend,name), {}) for name in ['queue_depth','backend_running','effective_inflight','ewma_ttft_ms']}
                selected_candidate = single and backend == selected
                candidates.append(dict(batch=batch, arm=arm, request_id=rid, decision_timestamp=dtime,
                    candidate_backend=backend, candidate_generation=scores.get(backend,{}).get('backend_identity_generation'),
                    candidate_known_eligible=True, selected_for_actual_Do=selected_candidate,
                    eligibility_source='recorded score candidate' if backend in scores else 'decode_guard eligible nodes',
                    raw_inflight=nodes.get(backend,{}).get('raw_inflight'), reserved=nodes.get(backend,{}).get('reserved'),
                    projected_inflight=nodes.get(backend,{}).get('projected_inflight'),
                    queue_value=f['queue_depth'].get('value'), queue_valid=f['queue_depth'].get('valid'),
                    queue_age_at_decision_ms=f['queue_depth'].get('age_at_decision_ms'),
                    queue_source_sample_timestamp=f['queue_depth'].get('source_sample_timestamp'),
                    ttft_prior_valid=f['ewma_ttft_ms'].get('valid'),
                    actual_queue_positive=local[-1]['actual_queue_positive'] if selected_candidate and len(indexes)==1 else None,
                    potential_unselected_queue='NOT_OBSERVED_NO_COUNTERFACTUAL' if not selected_candidate else 'actual selected attempt only',
                    corrected_queue_prediction=None))
        arm_summary.append(dict(batch=batch, arm=arm, policy=policy, profiled_requests=len(audit), actual_Do_rows=len(local),
            actual_Do_count_histogram=dict(collections.Counter(str(log.get('semantic_overlap_do_calls')) for log in logs.values())),
            multi_attempt_requests=sum(log.get('semantic_overlap_do_calls',0)>1 for log in logs.values()),
            no_Do_requests=sum(log.get('semantic_overlap_do_calls')==0 for log in logs.values()),
            replay_won=sum(r['cache_replay_won_offline'] for r in local),
            completed_visible=sum(r['classification']=='visible_origin' and r['mock_stage_status']=='completed' for r in local),
            partial_or_cancelled=sum(r['mock_stage_status']!='completed' for r in local),
            known_queue_signal=sum(r['published_queue_positive'] is not None for r in local),
            known_reference=sum(r['actual_queue_positive'] is not None for r in local),
            corrected_prediction_known=0, queue_sample_seq_known=0, actual_attempt_seq_known=0,
            earliest_recorded_decision_unix=first, skipped_known_startup_lines=dict(skipped_plain),
            gateway_sha256=receipt['gateway_sha256'], mock_sha256=receipt['mock_sha256']))

    assert len(actual_rows)==6298 and len(all_client_ids)==6298
    assert all(r['actual_Do_count']==1 and r['backend_binding_known'] for r in actual_rows)
    c500 = [r for r in actual_rows if r['policy']=='C500' and r['classification']=='visible_origin']
    slow = [r for r in c500 if r['speed_fixture_group']=='slow']
    fast = [r for r in c500 if r['speed_fixture_group']=='fast']
    assert len(slow)==731 and len(fast)==1474
    assert all(r['mock_queue_wall_ms']==0 and r['mock_prefill_ms']>=260.005 for r in slow)
    expected = {'02-G-WC08':(88,161), '03-G-WC08':(3,289)}
    risk = []
    for arm,(positive,n) in expected.items():
        group=[r for r in actual_rows if r['policy']=='WC08' and r['arm']==arm and r['classification']=='visible_origin' and r['speed_fixture_group']=='fast' and r['published_queue_positive'] is False and r['queue_age_band']=='2-3s']
        assert len(group)==n and sum(r['actual_queue_positive'] for r in group)==positive, (arm,len(group),sum(bool(r['actual_queue_positive']) for r in group))
        risk.append(dict(arm=arm, scope='fast visible-origin completed; queue valid zero; age 2000<=x<3000ms',
            actual_queued=positive, denominator=n, fraction=positive/n,
            not_the_FN_rate_denominator=True, not_all_actual_Do_or_all_candidates=True))
    export(out,'actual-dispatches',actual_rows)
    export(out,'candidate-snapshots',candidates)
    summaries = counter_rows(actual_rows,['batch','arm','speed_fixture_group','classification'])
    age_summaries = counter_rows(actual_rows,['batch','arm','speed_fixture_group','classification','queue_age_band'])
    cold_summaries = counter_rows(actual_rows,['batch','arm','speed_fixture_group','phase','ttft_prior_cold'])
    summary = dict(status='OFFLINE_SHADOW_DIAGNOSTICS_ONLY_NO_NEW_CAPACITY_ALGORITHM_PASS',
        profiled_requests=6298, actual_Do_rows=len(actual_rows), candidate_rows=len(candidates),
        unselected_candidate_rows=sum(not r['selected_for_actual_Do'] for r in candidates),
        unselected_potential_queue='UNKNOWN for every unselected candidate; never borrowed from another request',
        arms=arm_summary, selected_queue_indicator_definition='QueueDepthVal valid and published value>0; comparison is snapshot-vs-own-actual-arrival queue only, not current production prediction accuracy or a validated new capacity model',
        partial_reference_policy='Incomplete generation is not a negative queue reference by itself. A same-ID prefill_end witness plus identical sealed Mock control-flow proves queue phase completion independently; otherwise cancelled zero UNKNOWN. First body absent remains UNKNOWN.',
        coverage_and_confusion=summaries, aged_zero_risk=risk,
        C500_visible_slow=dict(n=731, queue_positive=sum(r['actual_queue_positive'] for r in slow),
            min_prefill_ms=min(r['mock_prefill_ms'] for r in slow), groups=counter_rows(slow,['arm','cohort_offline'])),
        C500_visible_fast=dict(n=1474, groups=counter_rows(fast,['arm']),
            queue_reference_known=sum(r['actual_queue_positive'] is not None for r in fast)),
        corrected_prediction_known=0, old741_scope='Only old C5003376 requests; do not mix native06 33timeouts/60slowtail',
        no_new_source_or_Go_native_service=True)
    for name,data in [('SUMMARY.json',summary),('AGE-STRATA.json',age_summaries),('COLD-STRATA.json',cold_summaries),('INPUTS-SHA256.json',inputs)]:
        (out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(out=str(out), requests=6298, candidates=len(candidates), risk=risk,
        C500_slow731_minprefill=min(r['mock_prefill_ms'] for r in slow),
        fast1474_projected=stats([r['local_projected_inflight'] for r in fast]))))


if __name__=='__main__':
    main()
