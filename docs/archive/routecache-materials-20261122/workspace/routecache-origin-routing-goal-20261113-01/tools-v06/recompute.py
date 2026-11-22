"""Read-only native/request-ID audit. All outputs stay under --out."""
import argparse
import collections
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT.parent / 'l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03'


def lines(path):
    with path.open(encoding='utf-8-sig') as f:
        for line in f:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def percentile(values, p):
    a = sorted(v for v in values if v is not None and math.isfinite(v))
    if not a:
        return None
    x = (len(a) - 1) * p
    lo = int(x)
    return a[lo] + (a[min(lo + 1, len(a) - 1)] - a[lo]) * (x - lo)


def stats(a):
    a = [x for x in a if x is not None]
    return dict(n=len(a), p50=percentile(a, .5), p95=percentile(a, .95),
                p99=percentile(a, .99), mean=sum(a)/len(a) if a else None)


def index_unique(items, key):
    result, duplicates = {}, []
    for item in items:
        k = key(item)
        if k in result:
            duplicates.append(k)
        result[k] = item
    return result, duplicates


def audit_arm(arm, labels_path, target=None, request_logs=None):
    native, dup_native = index_unique(lines(arm/'aiperf/profile_export.jsonl'),
                                      lambda d: d['metadata']['x_request_id'])
    raw, dup_raw = index_unique(lines(arm/'aiperf/profile_export_raw.jsonl'),
                                lambda d: d['metadata']['x_request_id'])
    logs, dup_log = index_unique((d for d in (request_logs if request_logs is not None else lines(arm/'instance/gateway.log'))
                                  if d.get('msg') == 'request'), lambda d: d['request_id'])
    labels, dup_labels = index_unique(lines(labels_path), lambda d: d['session_id'])
    rows, missing_logs, missing_raw, differences = [], [], [], []
    for cid, d in native.items():
        m, trace, meta = d['metrics'], d.get('trace_data', {}), d['metadata']
        headers = {k.lower(): v for k, v in trace.get('response_headers', {}).items()}
        gid = headers.get('x-request-id')
        log = logs.get(gid, {})
        if not log:
            missing_logs.append(cid)
        sid = meta.get('conversation_id')
        label = labels.get(sid, {})
        metric = m.get('time_to_first_token', {})
        assert not metric or metric['unit'] == 'ms', metric
        ttft = metric.get('value')
        raw_ttft, answer, invalid, done = None, '', 0, False
        rd = raw.get(cid)
        if rd is None:
            missing_raw.append(cid)
        else:
            for event in rd.get('responses', []):
                for packet in event.get('packets', []):
                    val = packet.get('value', '')
                    if val == '[DONE]':
                        done = True
                        continue
                    try:
                        msg = json.loads(val)
                    except (ValueError, TypeError):
                        invalid += 1
                        continue
                    for choice in msg.get('choices', []):
                        content = choice.get('delta', {}).get('content')
                        if content:
                            if raw_ttft is None:
                                raw_ttft = (event['perf_ns'] - rd['start_perf_ns']) / 1e6
                            answer += content
        if raw_ttft is not None and ttft is not None and abs(raw_ttft-ttft) > .001:
            differences.append(dict(cid=cid, native_ms=ttft, raw_body_ms=raw_ttft))
        visible = log.get('first_visible_ttft_ns')
        dispatch = log.get('gateway_dispatch_started_elapsed_ms')
        # Same request and elapsed clock; Microseconds()/1000 truncates <0.001ms.
        phase = visible/1e6-dispatch if visible is not None and dispatch is not None else None
        guard = log.get('decode_guard_decision') or {}
        cache = headers.get('x-cache-status', log.get('cache_status', 'UNKNOWN'))
        layer = headers.get('x-cache-layer', log.get('cache_layer', ''))
        selected = log.get('backend_id', '')
        row = dict(client_id=cid, gateway_id=gid, session_id=sid,
                   cohort=label.get('cohort', 'UNKNOWN'), cache=cache, layer=layer,
                   node=selected, native_ttft_ms=ttft, raw_body_ttft_ms=raw_ttft,
                   dispatch_to_first_body_ms=phase,
                   dispatch_elapsed_ms=dispatch, first_body_elapsed_ns=visible,
                   native_over_target=ttft > target if ttft is not None and target else None,
                   dispatch_over_target=phase > target if phase is not None and target else None,
                   itl_ms=m.get('inter_token_latency', {}).get('value'),
                   http_status=trace.get('response_status_code', rd.get('status') if rd else None),
                   done=done, invalid_sse=invalid,
                   correct_reuse=label.get('cohort') == 'REPEAT' and cache in ('HIT', 'MERGED') and answer.strip() == label.get('expected_answer', '').strip(),
                   wrong_reuse=cache in ('HIT', 'MERGED') and (label.get('cohort') != 'REPEAT' or answer.strip() != label.get('expected_answer', '').strip()),
                   route_strategy=log.get('route_strategy', ''), guard_reason=guard.get('reason', ''),
                   guard_redirected=guard.get('redirected', False),
                   guard_fast_max_inflight=max((n['projected_inflight'] for n in guard.get('nodes', [])
                                               if n['instance_id'].endswith(('-1', '-2'))), default=None))
        rows.append(row)
    groups = []
    for node, cohort, cache in sorted(set((r['node'], r['cohort'], r['cache']) for r in rows)):
        rr = [r for r in rows if (r['node'], r['cohort'], r['cache']) == (node, cohort, cache)]
        groups.append(dict(node=node, cohort=cohort, cache=cache, n=len(rr),
                           ttft=stats([r['native_ttft_ms'] for r in rr]),
                           over=sum(r['native_over_target'] is True for r in rr) if target else None,
                           dispatch_over=sum(r['dispatch_over_target'] is True for r in rr) if target else None))
    summary = dict(arm=str(arm), target_ms=target, n=len(rows),
                   ttft=stats([r['native_ttft_ms'] for r in rows]),
                   duplicate_native=dup_native, duplicate_raw=dup_raw,
                   duplicate_native_sessions=[k for k,v in collections.Counter(d['metadata'].get('conversation_id') for d in native.values()).items() if v>1],
                   unmapped_session_ids=[d['metadata'].get('conversation_id') for d in native.values() if d['metadata'].get('conversation_id') not in labels],
                   duplicate_gateway_logs=dup_log, duplicate_labels=dup_labels,
                   missing_gateway_logs=missing_logs, missing_raw=missing_raw,
                   native_raw_id_difference=list(set(native)^set(raw)),
                   raw_native_first_body_differences=differences,
                   duplicate_joined_gateway_ids=[k for k,v in collections.Counter(r['gateway_id'] for r in rows).items() if v>1],
                   native_over=sum(r['native_over_target'] is True for r in rows) if target else None,
                   slow_NEW_dispatch_over=sum(r['cohort']=='NEW' and r['node'].endswith(('-3','-4')) and r['dispatch_over_target'] is True for r in rows) if target else None,
                   correct_l3=sum(r['correct_reuse'] and r['layer']=='L3' for r in rows),
                   wrong_reuse=sum(r['wrong_reuse'] for r in rows),
                   new_reuse=sum(r['cohort']=='NEW' and r['cache'] in ('HIT','MERGED') for r in rows),
                   http_errors=sum(r['http_status'] != 200 for r in rows),
                   sse_errors=sum(not r['done'] or r['invalid_sse']>0 for r in rows),
                   route_strategies=dict(collections.Counter(r['route_strategy'] for r in rows)),
                   guard_reasons=dict(collections.Counter(r['guard_reason'] for r in rows)),
                   groups=groups,
                   units={'native_ttft':'ms as exported; raw perf_ns delta / 1e6',
                          'dispatch_phase':'first_visible_ttft_ns / 1e6 - gateway_dispatch_started_elapsed_ms; <0.001ms dispatch truncation',
                          'causal_limit':'dispatch-to-body includes upstream waiting and gateway delivery; no subtraction of unrelated requests'},
                   inputs={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in
                           [arm/'aiperf/profile_export.jsonl', arm/'aiperf/profile_export_raw.jsonl', arm/'instance/gateway.log', labels_path]})
    return rows, summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--history', type=Path, default=HISTORY)
    ap.add_argument('--out', type=Path, default=ROOT/'analysis/historical')
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result, allrows = {}, []
    for rnd in ['r1', 'r2']:
        _, base = audit_arm(args.history/rnd/'baseline', args.history/rnd/'labels.jsonl')
        target = .60*base['ttft']['p99']
        rows, summary = audit_arm(args.history/rnd/'gateway', args.history/rnd/'labels.jsonl', target)
        result[rnd] = dict(baseline=base, gateway=summary)
        allrows += [dict(round=rnd, **r) for r in rows]
    result['combined'] = dict(n=len(allrows), slow_NEW_dispatch_over=sum(x['gateway']['slow_NEW_dispatch_over'] for x in result.values()),
                              ttft=stats([r['native_ttft_ms'] for r in allrows]))
    (args.out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    with (args.out/'requests.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=allrows[0]);w.writeheader();w.writerows(allrows)
    print(json.dumps({k: {x:v['gateway'][x] for x in ['n','target_ms','slow_NEW_dispatch_over','native_over','correct_l3','http_errors','sse_errors']} for k,v in result.items() if k!='combined'},ensure_ascii=False))
    print(json.dumps(result['combined']))


if __name__=='__main__':
    main()
