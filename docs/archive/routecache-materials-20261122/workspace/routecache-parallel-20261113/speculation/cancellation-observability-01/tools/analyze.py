"""Join actual same-window lifecycle observations; never fill missing work with zero."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def read(p): return json.loads(p.read_text('utf-8-sig'))


def records(p, prefixed=False):
    with p.open(encoding='utf-8-sig') as f:
        for line in f:
            if prefixed: line=line[line.find('{'):] if '{' in line else ''
            try: yield json.loads(line)
            except json.JSONDecodeError:
                if line.startswith('{'): raise


def unique(rows,key):
    out={}
    for r in rows:
        if r[key] in out: raise ValueError('duplicate identity: '+r[key])
        out[r[key]]=r
    return out


def duration_ms(end,start):
    if not end or not start: return None
    if end['domain']!=start['domain'] or end['frequency']!=start['frequency'] or start['frequency']<=0: return None
    return (end['ticks']-start['ticks'])*1000/start['frequency']


def stats(values):
    a=sorted(v for v in values if v is not None and math.isfinite(v))
    def q(p):
        if not a:return None
        x=(len(a)-1)*p;i=int(x)
        return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(x-i)
    return dict(n=len(a),mean=sum(a)/len(a) if a else None,p50=q(.5),p99=q(.99),max=max(a) if a else None)


def nonnegative_gap(end,start):
    if end is None and start is None:return None,'both_events_missing'
    if end is None:return None,'end_event_missing'
    if start is None:return None,'no_cancel_observation'
    gap=duration_ms(end,start)
    if gap is None:return None,'clock_domain_or_frequency_mismatch'
    if gap<0:return None,'cancel_observed_after_event'
    return gap,None


def analyze(folder,qualify_backend_only=False):
    receipt=read(folder/'RECEIPT.json')
    assert not receipt['forced'] and receipt.get('mock_exit_code')==0, 'native process closure unverified'
    probes=unique(records(folder/'api-probes.jsonl'),'gateway_request_id') if (folder/'api-probes.jsonl').exists() else {}
    raw=list(records(folder/'mock.log',True))
    lifecycle=unique((r for r in raw if r.get('event')=='mock_request_lifecycle_v1'),'request_id')
    stages=unique((r for r in raw if r.get('event')=='mock_request_stages'),'request_id')
    rows=[]
    for gid,p in probes.items():
        m=lifecycle.get(gid);stage=stages.get(gid);g=p['gateway']
        admission=duration_ms(m.get('arrived') if m else None,p.get('do_start'))
        admission_valid=bool(m and admission is not None and admission>=-1000/m['arrived']['frequency'])
        units=m['started_units'] if m else None
        after_started=(m['started_units']-m['started_units_at_cancel']) if m and m['started_units_at_cancel'] is not None else None
        after_completed=(m['completed_units']-m['completed_units_at_cancel']) if m and m['completed_units_at_cancel'] is not None else None
        stop,stop_missing=nonnegative_gap(m.get('generation_stopped') if m else None,m.get('cancel_observed') if m else None)
        release,release_missing=nonnegative_gap(m.get('slot_released') if m else None,m.get('cancel_observed') if m else None)
        release_lo,release_lo_missing=nonnegative_gap(m.get('slot_release_before') if m else None,m.get('cancel_observed') if m else None)
        row=dict(request_id=gid,scenario=p['scenario'],business_do_calls=p['business_do_calls'],
            backend_record_present=m is not None,stage_record_present=stage is not None,
            mock_stage_status=stage.get('status') if stage else None,work_units=units,
            started_after_backend_cancel_observed=after_started,completed_after_backend_cancel_observed=after_completed,
            cancel_observation_source=m.get('cancel_source') if m else None,
            backend_cancel_observed_to_generation_stopped_ms=stop,stop_latency_missing_reason=stop_missing,
            backend_cancel_observed_to_slot_release_lower_ms=release_lo,
            backend_cancel_observed_to_slot_release_upper_ms=release,release_latency_missing_reason=release_missing or release_lo_missing,
            trigger_to_backend_received_ms=duration_ms(m.get('arrived') if m else None,p.get('trigger')),
            adapter_dispatch_clock_valid=admission_valid,
            do_start_to_backend_received_ms=admission if admission_valid else None,
            dispatch_clock_missing_reason=None if admission_valid else 'recorded_dispatch_after_receipt_or_clock_mismatch',
            trigger_to_generation_stopped_ms=duration_ms(m.get('generation_stopped') if m else None,p.get('trigger')),
            adapter_cancel_observed_to_slot_released_ms=duration_ms(m.get('slot_released') if m else None,p.get('adapter_cancel_observed')),
            reader_close_return_to_slot_released_ms=duration_ms(m.get('slot_released') if m else None,p.get('reader_close_return')),
            slot_release_bracket_width_ms=duration_ms(m.get('slot_released') if m else None,m.get('slot_release_before') if m else None),
            local_gateway_cancel_to_work_release_ms=(g['semantic_overlap_work_released_elapsed_ns']-g['semantic_overlap_cancel_requested_elapsed_ns'])/1e6 if g.get('semantic_overlap_cancel_requested_elapsed_ns') is not None else None,
            gateway_cancel_initiation_elapsed_ns=g.get('semantic_overlap_cancel_requested_elapsed_ns'),
            exact_gateway_cancel_initiation_qpc=None,
            lookup_joined=g.get('request_execution_lookup_joined'),selected_outcome=g.get('request_execution_selected_outcome'))
        if m and stage: assert units==stage['output_work_units'], gid+' work unit mismatch'
        if m:
            assert m['arrived']['domain'].startswith('windows-qpc/'), 'cross-process measurement requires same-host QPC'
            if not qualify_backend_only:assert admission_valid, 'clock mismatch or receipt before sole Do'
            assert duration_ms(m['slot_released'],m['generation_stopped'])>=0, gid+' release before stop'
            assert duration_ms(m['slot_released'],m['slot_release_before'])>=0
            assert m['completed_units']<=m['started_units']
        assert p['business_do_calls']==1 and g['request_execution_lookup_joined'] is True
        rows.append(row)
    summary=dict(requests=len(rows),expected_requests=12,missing_probe_requests=max(0,12-len(rows)),functional_run_success=receipt.get('success'),missing_lifecycle=len(probes.keys()-lifecycle.keys()),
        extra_lifecycle_ids=sorted(lifecycle.keys()-probes.keys()),missing_stage=len(probes.keys()-stages.keys()),
        lifecycle_log_drops=receipt['final_status']['lifecycle_dropped'],
        actual_atomic_acquire_inflight_peak=max((m['slot_acquire_inflight'] for m in lifecycle.values()),default=None),
        peak_complete=(len(probes)==len(lifecycle)==receipt['final_status']['lifecycle_recorded']==12 and receipt['final_status']['lifecycle_dropped']==0),
        clock_domains=sorted({m['arrived']['domain'] for m in lifecycle.values()}),scenarios={})
    for scenario in sorted({r['scenario'] for r in rows}):
        rr=[r for r in rows if r['scenario']==scenario]
        summary['scenarios'][scenario]=dict(n=len(rr),known_work_records=sum(r['work_units'] is not None for r in rr),
            observed_work_units=sum(r['work_units'] for r in rr if r['work_units'] is not None),
            completed_after_cancel_observed_units=(sum(r['completed_after_backend_cancel_observed'] for r in rr if r['completed_after_backend_cancel_observed'] is not None) if any(r['completed_after_backend_cancel_observed'] is not None for r in rr) else None),
            cancellation_work_samples=sum(r['completed_after_backend_cancel_observed'] is not None for r in rr),
            missing_stop_reasons=dict(Counter(r['stop_latency_missing_reason'] for r in rr if r['stop_latency_missing_reason'])),
            stop_ms=stats([r['backend_cancel_observed_to_generation_stopped_ms'] for r in rr]),
            slot_release_upper_ms=stats([r['backend_cancel_observed_to_slot_release_upper_ms'] for r in rr]),
            slot_release_bracket_width_ms=stats([r['slot_release_bracket_width_ms'] for r in rr]))
    summary['backend_measurements_complete']=bool(receipt.get('success') and len(rows)==12 and
        summary['missing_lifecycle']==summary['missing_stage']==summary['lifecycle_log_drops']==0 and
        not summary['extra_lifecycle_ids'] and summary['peak_complete'])
    summary['invalid_adapter_dispatch_clocks']=sum(not r['adapter_dispatch_clock_valid'] for r in rows)
    summary['evidence_complete']=bool(summary['backend_measurements_complete'] and summary['invalid_adapter_dispatch_clocks']==0 and not qualify_backend_only)
    summary['analysis_scope']='BACKEND_ONLY_WITH_DISPATCH_DEFECT' if qualify_backend_only else 'FULL_ALIGNMENT'
    with (folder/'requests-aligned.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['request_id','scenario','backend_record_present','work_units']);w.writeheader();w.writerows(rows)
    (folder/'SUMMARY.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in [folder/'RECEIPT.json',folder/'api-probes.jsonl',folder/'mock.log']}
    (folder/'INPUTS-SHA256.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False))
    return summary['evidence_complete']


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--folder',type=Path,required=True);ap.add_argument('--qualify-backend-only',action='store_true');args=ap.parse_args()
    folder=args.folder.resolve();assert folder.is_relative_to(ROOT);raise SystemExit(0 if analyze(folder,args.qualify_backend_only) else 2)
