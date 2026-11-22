"""Evidence-based revision; never overwrite v1 ledger or historical arm files."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
read=lambda p:json.loads(p.read_text('utf-8-sig'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def drain_from_log(path):
    if not path.exists():return None,None,0
    events=[];h=hashlib.sha256()
    with path.open('rb') as f:
        for line in f:
            h.update(line)
            if b'"semantic_shutdown_drained"' not in line:continue
            try:d=json.loads(line)
            except (ValueError,UnicodeDecodeError):continue
            if d.get('msg')=='semantic_shutdown_drained':events.append(d)
    return events[0] if len(events)==1 else None,h.hexdigest(),len(events)

def strict_stop(d):
    if d is None:return None
    counters=('queued_tasks_at_request','active_work_at_request','pending_semantic_tasks','active_work_after_join')
    valid=all(type(d.get(k)) is int and d[k]>=0 for k in counters)
    return valid and all(d.get(k) is True for k in ('worker_joined','http_drained','fanout_cleanup_after_http')) and d.get('forced_cancel') is False and d.get('active_work_after_join')==0 and d.get('pending_semantic_tasks')==0 and d.get('drain_budget_ms')==8000 and 0<=d.get('elapsed_ms',-1)<=8000

def build():
    rows=[]
    for batch in sorted((ROOT/'runs').iterdir()):
        if not batch.is_dir():continue
        for arm in sorted(batch.iterdir()):
            if not arm.is_dir():continue
            for face in ('gateway','baseline'):
                receipt=arm/face/'receipt.json'
                if not receipt.exists():continue
                d=read(receipt);analysis=arm/face/'analysis.json'
                complete=bool(d.get('export_complete') and d.get('aiperf_exit_code')==0 and (arm/face/'aiperf/profile_export.jsonl').exists())
                stop=None;source='not_applicable';log_sha=None;count=0;sidecar_matches=None
                if face=='gateway':
                    stop,log_sha,count=drain_from_log(arm/face/'instance/gateway.log')
                    source='raw_same_arm_gateway_log' if stop else 'missing_or_duplicate_raw_ack'
                    sidecar=arm/'semantic-shutdown-ack.json'
                    if sidecar.exists():
                        sidecar_matches=read(sidecar)==stop
                        if not sidecar_matches:raise AssertionError(f'raw/sidecar mismatch: {sidecar}')
                        source='sidecar_verified_equal_raw_log'
                cache_path=arm/face/'cache-after.json';cache=read(cache_path) if cache_path.exists() else {}
                sem=cache.get('semantic_l3') or {};stores=sem.get('stores')
                origin_n=(read(analysis).get('groups',{}).get('origin_only') or {}).get('dispatched') if analysis.exists() else None
                coverage='not_applicable' if face=='baseline' else ('observed_semantic_stores_before_shutdown' if stores is not None and stores>0 else 'no_semantic_stores_observed_before_shutdown' if stores==0 else 'unknown_no_pre_shutdown_stats')
                rows.append(dict(arm=arm.relative_to(ROOT).as_posix(),face=face,
                    receipt_sha256=sha(receipt),gateway_sha256=d['gateway_sha256'],concurrency=d.get('concurrency'),dispatch_seconds=d.get('dispatch_seconds'),
                    native_started=bool(d.get('aiperf_pid')),native_export_complete=complete,
                    original_checks_pass=read(analysis)['all_checks_pass'] if analysis.exists() else None,
                    current_zero_queue_stop_pass=strict_stop(stop) if face=='gateway' else None,
                    pending_semantic_tasks=stop.get('pending_semantic_tasks') if stop else None,
                    queued_tasks_at_request=stop.get('queued_tasks_at_request') if stop else None,
                    stop_elapsed_ms=stop.get('elapsed_ms') if stop else None,
                    all_arm_processes_closed_normally=d.get('all_arm_processes_closed_normally'),
                    ack_source=source,raw_ack_event_count=count,raw_gateway_log_sha256=log_sha,
                    sidecar_matches_raw=sidecar_matches,drain_event=stop,
                    cache_stats_phase=d.get('cache_after_snapshot_phase','pre_shutdown_http_poll_inferred_from_original_controller'),
                    l3_stores_before_shutdown=stores,origin_dispatched=origin_n,
                    writeback_coverage=coverage,
                    coverage_note='Stores observed before stop show exercised admission; actual durable Put/backlog completion requires matching RPC/DB evidence. Zero stores is not an error for readonly/conservative rejection.'))
    gateways=[x for x in rows if x['native_export_complete'] and x['face']=='gateway']
    result=dict(scope='v2 derived revision from same-arm raw post-shutdown ACK; v1 and all original receipts unchanged; not global budget settlement',
        native_started_attempts=sum(x['native_started'] for x in rows),native_complete_attempts=sum(x['native_export_complete'] for x in rows),
        nominal_completed_dispatch_seconds=sum(x['dispatch_seconds'] or 0 for x in rows if x['native_export_complete']),
        strict_gateway_pass=sum(x['current_zero_queue_stop_pass'] is True for x in gateways),
        strict_gateway_fail=sum(x['current_zero_queue_stop_pass'] is False for x in gateways),
        strict_gateway_unknown_missing_ack=sum(x['current_zero_queue_stop_pass'] is None for x in gateways),
        strict_pass_with_stores_observed=sum(x['current_zero_queue_stop_pass'] is True and (x['l3_stores_before_shutdown'] or 0)>0 for x in gateways),
        strict_pass_without_stores_observed=sum(x['current_zero_queue_stop_pass'] is True and x['l3_stores_before_shutdown']==0 for x in gateways),
        raw_log_fallback_resolved=sum(x['ack_source']=='raw_same_arm_gateway_log' for x in gateways),
        baseline_stop_not_applicable=sum(x['native_export_complete'] and x['face']=='baseline' for x in rows),arms=rows)
    return result

if __name__=='__main__':
    result=build();out=ROOT/'analysis/local-arm-ledger-v2.json'
    out.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('arms','scope')}))
