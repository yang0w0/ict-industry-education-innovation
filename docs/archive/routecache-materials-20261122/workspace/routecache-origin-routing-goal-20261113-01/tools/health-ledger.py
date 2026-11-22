"""Reclassify retained local arms without changing original test receipts."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(p):
    return json.loads(p.read_text('utf-8-sig'))

rows = []
for batch in sorted((ROOT / 'runs').iterdir()):
    if not batch.is_dir():
        continue
    for arm in sorted(batch.iterdir()):
        if not arm.is_dir():
            continue
        for face in ('gateway', 'baseline'):
            path = arm / face / 'receipt.json'
            if not path.exists():
                continue
            d = read(path)
            analysis = arm / face / 'analysis.json'
            ack = arm / 'semantic-shutdown-ack.json'
            stop = read(ack) if ack.exists() else None
            native_started=bool(d.get('aiperf_pid'))
            native_complete=bool(d.get('export_complete') and d.get('aiperf_exit_code')==0 and
                                 (arm/face/'aiperf/profile_export.jsonl').exists())
            strict = None if face == 'baseline' or not stop else bool(
                stop.get('worker_joined') is True and stop.get('http_drained') is True and
                stop.get('active_work_after_join') == 0 and
                stop.get('pending_semantic_tasks') == 0 and
                stop.get('forced_cancel') is False and 0 <= stop.get('elapsed_ms', -1) <= 8000)
            rows.append(dict(arm=arm.relative_to(ROOT).as_posix(), face=face,
                receipt_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                gateway_sha256=d['gateway_sha256'], concurrency=d.get('concurrency'),
                dispatch_seconds=d.get('dispatch_seconds'), started_unix=d.get('started_unix'),
                finished_unix=d.get('finished_unix'),
                native_started=native_started,native_export_complete=native_complete,
                original_checks_pass=read(analysis)['all_checks_pass'] if analysis.exists() else None,
                current_zero_queue_stop_pass=strict,
                pending_semantic_tasks=stop.get('pending_semantic_tasks') if stop else None,
                queued_tasks_at_request=stop.get('queued_tasks_at_request') if stop else None,
                stop_elapsed_ms=stop.get('elapsed_ms') if stop else None,
                all_arm_processes_closed_normally=d.get('all_arm_processes_closed_normally')))
out = ROOT / 'analysis/local-arm-ledger.json'
out.write_text(json.dumps(dict(scope='Local C32 issued-time inventory; NOT a modification or settlement of global owner budget',
    native_started_attempts=sum(x['native_started'] for x in rows),
    native_complete_attempts=sum(x['native_export_complete'] for x in rows),
    nominal_completed_dispatch_seconds=sum(x['dispatch_seconds'] or 0 for x in rows if x['native_export_complete']),
    strict_gateway_pass=sum(x['native_export_complete'] and x['face']=='gateway' and x['current_zero_queue_stop_pass'] is True for x in rows),
    strict_gateway_fail=sum(x['native_export_complete'] and x['face']=='gateway' and x['current_zero_queue_stop_pass'] is False for x in rows),
    strict_gateway_unknown_missing_ack=sum(x['native_export_complete'] and x['face']=='gateway' and x['current_zero_queue_stop_pass'] is None for x in rows),
    baseline_stop_not_applicable=sum(x['native_export_complete'] and x['face']=='baseline' for x in rows),
    arms=rows), indent=2), encoding='utf-8')
print(json.dumps(dict(attempts=len(rows),native_started=sum(x['native_started'] for x in rows),
    native_complete=sum(x['native_export_complete'] for x in rows),strict_pass=sum(x['current_zero_queue_stop_pass'] is True for x in rows),
    strict_fail=sum(x['current_zero_queue_stop_pass'] is False for x in rows),
    strict_unknown=sum(x['native_export_complete'] and x['face']=='gateway' and x['current_zero_queue_stop_pass'] is None for x in rows),output=str(out))))
