"""Describe observed origin work without turning stage wall time into CPU."""
from collections import Counter

def origin_load(backend,rows,logs):
    if not isinstance(backend.get('records'),list):raise ValueError('actual backend record coverage missing')
    stages=backend['records']
    starts=[x for x in logs if x.get('request_id') and x.get('semantic_overlap_do_start_elapsed_ns') is not None]
    identities={x['gateway_request_id'] for x in rows}
    success=sum(x['success'] for x in rows)
    def total(field):
        present=[x[field] for x in stages if type(x.get(field)) in (int,float)]
        return {'sum':sum(present) if len(present)==len(stages) else None,'present':len(present),'expected':len(stages)}
    return {'business_started':len(rows),'business_success':success,
        'primary_HTTP_failures':sum(not x['success'] for x in rows),
        'observed_terminal_backend_stages':len(stages),
        'terminal_backend_stages_per_success':len(stages)/success if success else None,
        'classification_status_counts':dict(Counter(x.get('classification','UNKNOWN')+'/'+str(x.get('status','UNKNOWN')) for x in stages)),
        'completed_deltas':backend.get('completed_deltas'),'failed_deltas':backend.get('failed_deltas'),
        'rejected_deltas':backend.get('rejected_deltas'),'backend_accounting_checks':backend.get('checks'),
        'observed_work':{k:total(k) for k in ('output_work_units','prefill_wall_ms','decode_wall_ms','decode_sleep_sum_ms')},
        'business_requests_with_Do_start_recorded':len({x['request_id'] for x in starts if x['request_id'] in identities}),
        'Do_attempts_total':'UNKNOWN; a request-level start timestamp is not every retry/attempt',
        'work_scope':'All observed backend terminal stages, including speculative_discarded/cancelled/failed. Not only client-visible origin or completed requests.',
        'CPU_scope':'Mock PID+creation CPU bounds separately in measurement-summary.CPU.nonservice_role_cpu_seconds.mock. Stage wall/sleep is not CPU.',
        'unobserved_remote_work_or_after_last_counter':'UNKNOWN; terminal logs/counter equality do not prove remote hardware work stopped at local cancellation.'}
