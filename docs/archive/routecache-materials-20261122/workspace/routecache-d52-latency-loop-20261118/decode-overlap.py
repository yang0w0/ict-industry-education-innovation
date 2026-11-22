"""Summarize origin TPOT by client-visible decode overlap on verified sibling replicas."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "analysis"))
from analyze_remote import collect

# The shared native reader runs on D52. Only aggregates leave the instance.
REMOTE_ANALYSIS = '''
from bisect import bisect_right

def busy_periods(intervals):
    periods = []
    for start, end in sorted(intervals):
        if periods and start <= periods[-1][1]:
            periods[-1][1] = max(end, periods[-1][1])
        else:
            periods.append([start, end])
    starts = [a for a, _ in periods]
    prior = [0]
    for a, b in periods:
        prior.append(prior[-1] + b - a)
    def integral(t):
        i = bisect_right(starts, t) - 1
        if i < 0:
            return 0
        return prior[i] + min(t, periods[i][1]) - periods[i][0]
    return integral

def active_integral(intervals):
    events = Counter()
    for start,end in intervals:
        events[start] += 1
        events[end] -= 1
    ticks = sorted(events)
    area,active = [0]*len(ticks),[0]*len(ticks)
    for i,t in enumerate(ticks):
        if i:
            area[i] = area[i-1] + active[i-1]*(t-ticks[i-1])
        active[i] = (active[i-1] if i else 0) + events[t]
    def integral(t):
        i = bisect_right(ticks,t)-1
        return area[i]+active[i]*(t-ticks[i]) if i >= 0 else 0
    return integral

def overlap_summary(folder):
    rows, missing = clients(folder)
    assert not missing
    peers = json.loads(PEERS)
    datasets = defaultdict(list)
    spans = []
    for r in rows:
        if not (r['origin'] and r['ok'] and r.get('delivery_tpot_ms') is not None):
            continue
        node = r['backend']
        if node not in peers or r['ttft_ms'] is None:
            raise ValueError('Cannot assign a valid origin measurement to its physical GPU')
        start = r['start_ns'] + round(r['ttft_ms'] * 1e6)
        end = r['end_ns']
        if end <= start:
            raise ValueError('Nonpositive client-visible decode duration')
        datasets[node].append((start, end))
        spans.append((node, start, end, r))
    busy = {n: busy_periods(datasets[n]) for n in peers}
    active = {n: active_integral(datasets[n]) for n in peers}
    groups = defaultdict(list)
    single = defaultdict(list)
    for node, start, end, r in spans:
        timeline = busy[peers[node]]
        duration = timeline(end) - timeline(start)
        assert 0 <= duration <= end - start
        level = 'none' if duration == 0 else ('entire' if duration == end-start else 'partial')
        groups[level].append(r)
        if level == 'none':
            n = (active[node](end)-active[node](start))/(end-start)
            bucket = next((str(v) for v in (8,16,20,24,28,32) if n <= v), 'over32')
            single[bucket].append((n,r))
    return {'origin_requests': len(spans), 'groups': {k: {
        'count': len(v), 'origin_tpot_ms': dist(r['delivery_tpot_ms'] for r in v),
        'output_tokens': dist(r['output_tokens'] for r in v)} for k, v in groups.items()},
        'no_sibling_by_mean_active_decode_upper': {k:{'count':len(v),'mean_active':dist(n for n,r in v),
            'origin_tpot_ms':dist(r['delivery_tpot_ms'] for n,r in v),'output_tokens':dist(r['output_tokens'] for n,r in v)}
            for k,v in single.items()},
        'scope': 'Client-visible generation overlap with the other replica on the same physical GPU. Observational; output lengths and concurrent workloads vary.'}

print(json.dumps(overlap_summary(Path(sys.argv[1])), allow_nan=False))
'''

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("window")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    receipt = ROOT.parent / "routecache-d52-tpot-sampling-20261118" / "services-ready.json"
    physical = json.loads(receipt.read_bytes())["groups"]
    peers = {}
    for node, uuid in physical.items():
        sibling, = [n for n, gpu in physical.items() if gpu == uuid and n != node]
        peers[node] = sibling
    reader = (ROOT / "analysis" / "stage_breakdown.py").read_text(encoding="utf-8")
    source = reader.split('if __name__ == "__main__":')[0]
    source += "\nPEERS = " + repr(json.dumps(peers)) + "\n" + REMOTE_ANALYSIS
    result = collect(args.window, source.encode("utf-8"))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps(result))

if __name__ == "__main__":
    main()
