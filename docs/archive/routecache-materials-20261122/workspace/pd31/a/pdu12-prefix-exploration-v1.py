"""Offline 200s exploration only; parent runs after candidate closure and C audit."""
import argparse
import collections
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import time

CAPS = dict(aux_file=16*1024*1024, aux_total=96*1024*1024,
            gzip_encoded=16*1024*1024, gzip_decoded=128*1024*1024,
            line=256*1024, gateway_lines=100000, output=4*1024*1024,
            wall_seconds=120, prefix_rows=4800, prefix_NEW=2400)
READS = []
USAGE = collections.Counter()
START = None


def guard():
    if time.monotonic()-START > CAPS['wall_seconds']:
        raise ValueError('analysis wall cap exceeded')


def read(path, category='aux'):
    guard()
    if not path.is_absolute() or not path.is_file():
        raise ValueError('input must be an existing absolute file: '+str(path))
    size = path.stat().st_size
    limit = CAPS['aux_file'] if category == 'aux' else CAPS['gzip_encoded']
    total = CAPS['aux_total'] if category == 'aux' else CAPS['gzip_encoded']
    if size > limit or USAGE[category]+size > total:
        raise ValueError('input byte cap exceeded: '+str(path))
    with path.open('rb') as handle:
        data = handle.read(size+1)
    if len(data) != size:
        raise ValueError('input changed during read')
    USAGE[category] += size
    READS.append(dict(path=str(path), bytes=size, sha256=hashlib.sha256(data).hexdigest()))
    return data


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def num(row, key):
    value = row.get(key)
    if value in (None, ''):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def ttft(row):
    value = num(row, 'first_content_elapsed_ns')
    return value/1e6 if row.get('first_content_observed') == 'true' and value is not None else None


def generation(row):
    if any(row.get(k) != v for k, v in dict(generation_state='valid', output_units_valid='true',
            terminal_class='success', response_complete='true', first_content_observed='true').items()):
        return None
    first, last, units = (num(row, k) for k in
                         ('first_content_elapsed_ns', 'last_content_elapsed_ns', 'completion_tokens'))
    if first is None or last is None or units is None or units <= 1 or last < first:
        return None
    return (last-first)/1e6/(units-1)


def dist(values):
    valid = sorted(v for v in values if v is not None)
    return dict(expected=len(values), observed=len(valid), missing=len(values)-len(valid),
                method='nearest_rank', p99=valid[math.ceil(.99*len(valid))-1] if valid else None)


def counts(rows, key):
    return dict(sorted(collections.Counter(str(r.get(key, '<missing>')) for r in rows).items()))


def stats(rows):
    new = [r for r in rows if r['kind'] == 'novel']
    repeat = [r for r in rows if r['kind'] == 'semantic_rewrite']
    return dict(planned=len(rows), NEW=len(new), REPEAT=len(repeat),
                terminal_counts=counts(rows, 'terminal_class'), cache_status=counts(rows, 'cache_status'),
                transport_errors=counts(rows, 'transport_error_class'),
                TTFT_all_ms=dist([ttft(r) for r in rows]),
                NEW_generation_window_ms_per_workunit=dist([generation(r) for r in new]),
                by_population={name:dict(planned=len(group), cache_status=counts(group, 'cache_status'),
                    TTFT_ms=dist([ttft(r) for r in group])) for name, group in
                    [('NEW', new), ('REPEAT', repeat), ('HIT', [r for r in rows if r['cache_status']=='HIT']),
                     ('MISS', [r for r in rows if r['cache_status']=='MISS'])]})


def load_case(label, root, full_count):
    plan = json.loads(read(root/'run/frozen-plan.json').decode('utf-8-sig'))
    arm = plan['arm']
    expected_arm = 'D' if label == 'v6_D2' else 'O'
    if arm != expected_arm:
        raise ValueError(label+': unexpected frozen plan arm')
    phase = next(p for p in plan['phases'] if p['name'] == 'formal')
    if arm == 'D':
        trace_path = Path(phase['trace_path'])
        if not trace_path.is_absolute():
            raise ValueError(label+': frozen formal trace_path must be absolute')
    else:
        trace_path = root/'run/formal/trace.jsonl'
    raw = read(trace_path)
    if hashlib.sha256(raw).hexdigest() != phase['trace_sha256']:
        raise ValueError(label+': trace differs from frozen plan')
    trace_rows = [json.loads(line) for line in raw.decode('utf-8-sig').splitlines() if line]
    trace = {int(r['i']): r for r in trace_rows}
    rows = list(csv.DictReader(io.StringIO(read(root/'run/formal/requests.csv').decode('utf-8-sig'))))
    by_id = {int(r['trace_index']): r for r in rows}
    if len(trace_rows) != full_count or len(trace) != full_count or len(rows) != full_count or len(by_id) != full_count or set(trace) != set(by_id):
        raise ValueError(label+': original full denominator or identity mismatch')
    # Direct exposes no per-HTTP request ID; its identity is the original
    # trace_index -> i join and full frozen trace SHA, never a synthesized ID.
    if arm != 'D':
        if len({r['request_id'] for r in rows}) != full_count or any(not r['request_id'] for r in rows):
            raise ValueError(label+': invalid CSV request IDs')
    ordered = sorted(trace.values(), key=lambda r: (int(r['at_ms']), int(r['i'])))
    prefix = ordered[:4800]
    ids = [int(r['i']) for r in prefix]
    if set(ids) != {int(r['i']) for r in ordered if 0 <= int(r['at_ms']) < 200000}:
        raise ValueError(label+': first 4800 must equal fixed [0,200s) schedule')
    selected = [by_id[i] for i in ids]
    for row in rows:
        original = trace[int(row['trace_index'])]
        if row['kind'] != original['kind'] or row['intent_id'] != original['intent_id']:
            raise ValueError(label+': CSV kind/intent differs from original trace')
    if sum(r['kind']=='novel' for r in prefix) != 2400:
        raise ValueError(label+': prefix NEW denominator differs from 2400')
    report = dict(label=label, arm=arm, original_rows=full_count, prefix_rows=4800,
                  identity_basis='original trace_index -> i plus full frozen trace SHA',
                  actual_HTTP_request_IDs_complete_unique_checked=(arm != 'D'),
                  Direct_per_HTTP_ID_proof_available=False if arm == 'D' else None,
                  gateway_cache_classification_applicable=(arm != 'D'),
                  original_trace_sha256=hashlib.sha256(raw).hexdigest(), prefix_trace_sha256=fingerprint(prefix),
                  prefix_ids_sha256=fingerprint(ids), NEW_ids_sha256=fingerprint([r['i'] for r in prefix if r['kind']=='novel']),
                  overall=stats(selected), by_S={s:stats([r for r in selected if r['intent_id']==s]) for s in ('S1','S2','S3','S4')},
                  buckets20s=[])
    for at in range(0, 200000, 20000):
        bucket = [r for r in selected if at <= int(trace[int(r['trace_index'])]['at_ms']) < at+20000]
        report['buckets20s'].append(dict(from_ms=at, to_ms=at+20000, statistics=stats(bucket),
            S1=stats([r for r in bucket if r['intent_id']=='S1'])))
    return report, prefix, selected


def gateway_audit(path, rows):
    raw = read(path, 'gzip')
    lookup = {r['request_id']:r for r in rows}
    joined = {}; decoded = 0; lines = 0; digest = hashlib.sha256()
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as handle:
        while True:
            guard()
            line = handle.readline(CAPS['line']+1)
            if not line:
                break
            decoded += len(line); lines += 1; digest.update(line)
            if len(line)>CAPS['line'] or decoded>CAPS['gzip_decoded'] or lines>CAPS['gateway_lines']:
                raise ValueError('gateway decoded byte/line cap exceeded')
            start = line.find(b'{')
            if start < 0:
                continue
            event = json.loads(line[start:])
            if event.get('msg') != 'request' or event.get('request_id') not in lookup:
                continue
            request_id = event['request_id']; row = lookup[request_id]
            if request_id in joined:
                raise ValueError('duplicate joined gateway request ID')
            diag = event.get('l3_diagnostic') or {}
            if diag.get('request_id') != request_id:
                raise ValueError('diagnostic request ID mismatch')
            if event.get('trace_index') is not None and int(event['trace_index']) != int(row['trace_index']):
                raise ValueError('gateway trace index mismatch')
            enqueues = []
            final = []
            for stage in diag.get('stages', []):
                if stage.get('stage') == 'final':
                    final.append({k:stage.get(k) for k in ('outcome','reason')})
                if isinstance(stage.get('profile_enqueue'), dict):
                    enqueues.append(stage['profile_enqueue'])
                elif stage.get('stage') == 'profile_enqueue':
                    enqueues.append({k:v for k,v in stage.items() if k!='stage'})
            compact = [{k:e.get(k) for k in ('accepted','suppressed','reason','persisted','visible',
                       'actual_point_id','full_value_sha256','value_bytes')} for e in enqueues]
            joined[request_id] = dict(trace_index=int(row['trace_index']), semantic_reason=event.get('semantic_reason'),
                                     cache_status=row['cache_status'], final=final, profile_enqueue=compact)
    targets = {}
    for target in (242,249):
        row = next((r for r in rows if int(r['trace_index'])==target), None)
        item = joined.get(row['request_id']) if row else None
        entries = item['profile_enqueue'] if item else []
        observed = bool(item and item['cache_status']=='MISS' and item['semantic_reason']=='low_margin'
            and len(entries)==1 and entries[0].get('accepted') is False
            and entries[0].get('suppressed') is True and entries[0].get('reason')=='ambiguous_writeback_suppressed')
        targets[str(target)] = dict(request_id=row['request_id'] if row else None,
            suppression_observed=observed, accepted_enqueue_observed=any(e.get('accepted') is True for e in entries),
            request_observation=item)
    all_entries = [e for item in joined.values() for e in item['profile_enqueue']]
    return dict(expected_formal_requests=len(rows), joined=len(joined), missing=len(rows)-len(joined),
        decoded_bytes=decoded, decoded_sha256=digest.hexdigest(), lines=lines, targets=targets,
        all_formal_semantic_reason=counts(list(joined.values()),'semantic_reason'),
        profile_enqueue_observations=len(all_entries),
        suppressed=sum(e.get('suppressed') is True and e.get('reason')=='ambiguous_writeback_suppressed' for e in all_entries),
        accepted=sum(e.get('accepted') is True for e in all_entries),
        source_proof_established=False, persisted_or_visible_proof_established=False)


def improvement(candidate, baseline, key):
    a, b = candidate['overall'][key], baseline['overall'][key]
    eligible = a['missing']==0 and b['missing']==0 and b['p99'] is not None and b['p99']>0
    return dict(candidate=a, baseline=b, reduction_percent=100*(1-a['p99']/b['p99']) if eligible else None,
                complete_observations=eligible)


def main():
    global START
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('candidate-root','o2-root','d2-root','gateway-gzip','out'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--run', required=True, help='candidate run label, e.g. pdu12')
    args = parser.parse_args()
    if not args.run or args.run in ('v6_O2', 'v6_D2'):
        parser.error('run must be a nonempty candidate label distinct from historical cases')
    if not args.out.is_absolute() or args.out.exists() or not args.out.parent.is_dir():
        parser.error('out must be new absolute file in existing owned directory')
    START = time.monotonic()
    report = dict(schema='pd31_A_pdu12_prefix_exploration_v1', candidate_run=args.run, caps=CAPS,
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), errors=[],
        formal_qualification=False, formal_rounds_completed=0,
        boundaries=['200s exploration only; no formal 600s qualification or 3-round result.',
            'Historical O2/D2 statistics are recomputed from their original formal first 4800/NEW2400 only.',
            'All prefix rows retained, including errors and missing observations; schedule defines 20s buckets.',
            'Direct has no per-HTTP ID proof; identity uses original trace_index/i and full frozen trace SHA. Blank cache status is retained, never relabelled MISS.',
            'Only Gateway cases require actual unique request_id; only the candidate run joins gateway logs.',
            'Gateway suppression logs show enqueue decisions, not physical provenance or persisted/visible absence.',
            'Parent must independently close/audit candidate source, resources and correctness before running this helper.',
            'A 200s window cannot establish prevention of the historical post-340s degradation.'])
    try:
        cases = {}; prefixes = {}; data = {}
        for label,root,count in [(args.run,args.candidate_root,4800),('v6_O2',args.o2_root,14400),('v6_D2',args.d2_root,14400)]:
            cases[label], prefixes[label], data[label] = load_case(label,root,count)
        report['cases'] = cases
        report['same_trace_prefix_per_ID'] = all(prefixes[args.run]==prefixes[label] for label in ('v6_O2','v6_D2'))
        if not report['same_trace_prefix_per_ID']:
            raise ValueError('original trace prefix differs: refuse cross-run comparison')
        report['comparisons'] = {label:{key:improvement(cases[args.run],cases[label],key)
            for key in ('TTFT_all_ms','NEW_generation_window_ms_per_workunit')} for label in ('v6_O2','v6_D2')}
        report['candidate_gateway'] = gateway_audit(args.gateway_gzip,data[args.run])
    except Exception as exc:
        report['errors'].append(dict(type=type(exc).__name__,message=str(exc)))
    report['inputs_read'] = READS
    report['elapsed_seconds'] = time.monotonic()-START
    encoded = (json.dumps(report,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()
    if len(encoded)>CAPS['output']:
        raise ValueError('output cap exceeded; no output written')
    with args.out.open('xb') as handle:
        handle.write(encoded)
    print(json.dumps(dict(out=str(args.out),bytes=len(encoded),errors=report['errors'])))
    return 1 if report['errors'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
