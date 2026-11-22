"""Offline request-bound timing audit; never changes frozen inputs or starts services."""
import collections
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAMPAIGN = HERE.parents[3] / 'rc4030-perf' / 'c64-r005-02'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def nr(values, q):
    values = sorted(values)
    return values[max(0, math.ceil(len(values) * q) - 1)] if values else None


def summary(rows):
    measured = [x for x in rows if x.get('semantic_query_observed') is True]
    timed = [x for x in rows if x.get('semantic_reason') == 'timeout']
    def elapsed(x):
        a = x.get('semantic_overlap_lookup_start_elapsed_ns')
        b = x.get('semantic_overlap_lookup_done_elapsed_ns')
        return (b-a)/1e6 if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b >= a else None
    times = [elapsed(x) for x in timed if elapsed(x) is not None]
    return dict(requests=len(rows), reasons=dict(collections.Counter(x.get('semantic_reason', 'ABSENT') for x in rows)),
                observed_queries=len(measured), query_p95_ms=nr([x['semantic_query_ms'] for x in measured], .95),
                query_p99_ms=nr([x['semantic_query_ms'] for x in measured], .99),
                query_over_50ms=sum(x['semantic_query_ms'] > 50 for x in measured),
                timeouts=len(timed), timeout_boundary_coverage=len(times),
                timeout_lookup_elapsed_ms=dict(min=min(times) if times else None, p50=nr(times,.5), p95=nr(times,.95), max=max(times) if times else None),
                timeout_near_100ms_95_to_125=sum(95 <= v <= 125 for v in times),
                timeout_under_95ms=sum(v < 95 for v in times), timeout_over_125ms=sum(v > 125 for v in times),
                timeout_client_canceled=sum(x.get('status')==499 for x in timed),
                timeout_abandoned=sum(x.get('request_execution_lookup_abandoned') is True for x in timed),
                timeout_joined=sum(x.get('request_execution_lookup_joined') is True for x in timed),
                sync_budgets=dict(collections.Counter(str(x.get('semantic_sync_budget_ms','ABSENT')) for x in measured)))


def main():
    all_rows, windows, sources = [], [], []
    fields = ['request_id','backend_id','cache_status','status','semantic_reason','semantic_timeout',
              'semantic_failure_open','semantic_sync_budget_ms','semantic_query_ms','semantic_query_observed',
              'semantic_overlap_lookup_start_elapsed_ns','semantic_overlap_lookup_done_elapsed_ns',
              'semantic_overlap_do_start_elapsed_ns','semantic_overlap_do_return_elapsed_ns',
              'semantic_overlap_work_released_elapsed_ns','semantic_overlap_remote_end_elapsed_ns',
              'request_execution_lookup_finished_elapsed_ns','request_execution_lookup_abandoned',
              'request_execution_lookup_joined','request_execution_selected_outcome','upstream_attempt_dispatch_elapsed_ns',
              'upstream_first_visible_ttft_ns','first_visible_ttft_ns','duration_ms']
    with (HERE/'lookup-request-boundaries.jsonl').open('x',encoding='utf-8') as out:
        for run in sorted((CAMPAIGN/'runs').iterdir()):
            request_path, log_path = run/'requests-audited.json', run/'gateway.log'
            requests = json.loads(request_path.read_text(encoding='utf-8'))
            accesses = {}
            for line_no, raw in enumerate(log_path.open(encoding='utf-8-sig'), 1):
                try:
                    access = json.loads(raw)
                except ValueError:
                    continue
                if access.get('msg') == 'request':
                    rid = access['request_id']
                    assert rid not in accesses, ('duplicate request access', rid)
                    accesses[rid] = (line_no, access)
            rows = []
            for request in requests:
                rid = request['request_id']
                line_no, access = accesses[rid]
                row = {k:access[k] for k in fields if k in access}
                row.update(window=run.name, log_line=line_no,
                    **{k:request[k] for k in ['session_id','sequence','cohort','intent_id','output_sha256','payload_ok']})
                rows.append(row)
                out.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
            all_rows.extend(rows)
            windows.append(dict(window=run.name, all=summary(rows), repeat=summary([x for x in rows if x['cohort']=='REPEAT'])))
            config=CAMPAIGN/'configs'/f'{run.name}.json'
            cfg=json.loads(config.read_text())
            sources.append(dict(window=run.name, access_path=str(log_path),access_sha256=sha(log_path),
                audited_requests_path=str(request_path),audited_requests_sha256=sha(request_path),config_path=str(config),config_sha256=sha(config),
                query_budget_ms=cfg['cache']['l3']['query_budget_ms'],sync_budget_ms=cfg['cache']['l3']['sync_budget_ms'],
                acquire_timeout_ms=cfg['cache']['l3']['acquire_timeout_ms']))
    report=dict(schema='c64-r006-request-bound-lookup-audit-v1', source_campaign=str(CAMPAIGN),
        all=summary(all_rows), repeat=summary([x for x in all_rows if x['cohort']=='REPEAT']),windows=windows,sources=sources,
        excluded_prime_requests=4*len(windows),
        request_boundaries=dict(path=str(HERE/'lookup-request-boundaries.jsonl'),sha256=sha(HERE/'lookup-request-boundaries.jsonl')),
        input_bytes_changed=False,selected_cache_source_binding='UNKNOWN',factual_quality='FAIL_FACTUAL_ANSWER_QUALITY_RETAINED',
        interpretation='Request IDs bind actual access lookup start/end and dispatch boundaries. Near-100ms timeout clustering supports effective deadline pressure, not proof that every timeout is exclusively caused by sync_budget. No trace exposes per-stage CPU scheduling or independent parent deadline origin.',
        sync200_eligibility='EXCLUDED_EXISTING_QUERY_P95_GATE: increasing budget is not a justified acceptance candidate while measured query P95 exceeds the unchanged <=50ms gate.',
        task_complete=False)
    with (HERE/'lookup-timing-audit.json').open('x',encoding='utf-8') as out:
        json.dump(report,out,ensure_ascii=False,indent=2);out.write('\n')
    print(json.dumps({k:report[k] for k in ['all','repeat','sync200_eligibility']},ensure_ascii=False))


if __name__=='__main__':
    main()
