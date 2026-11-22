"""Attribute completed arms using recorded vLLM Prometheus counters and sampled queue gauges."""
import argparse
import json
from pathlib import Path
from analyze_remote import collect, HERE

REMOTE = """
import re
STAGES = ('request_queue_time_seconds', 'request_prefill_time_seconds', 'time_to_first_token_seconds',
          'request_decode_time_seconds', 'inter_token_latency_seconds')
GAUGES = ('num_requests_running', 'num_requests_waiting')
SPEC = ('spec_decode_num_drafts_total', 'spec_decode_num_draft_tokens_total',
        'spec_decode_num_accepted_tokens_total')
SPEC_POSITION = 'spec_decode_num_accepted_tokens_per_pos_total'
NAMES = {m+s for m in STAGES for s in ('_sum','_count')} | set(GAUGES) | set(SPEC)
LINE = re.compile(r'^vllm:([a-z_]+)(?:\\{([^\\n]+)\\})?\\s+([\\d.+eE-]+)')
POSITION = re.compile(r'(?:^|,)position="([0-9]+)"(?=,|$)')

def metric_file(path):
    collected = Counter()
    positions = Counter()
    with path.open() as f:
        for line in f:
            if not line.startswith('vllm:'):
                continue
            m = LINE.match(line)
            if m and m[1] in NAMES:
                collected[m[1]] += float(m[3])
            elif m and m[1] == SPEC_POSITION:
                position = POSITION.search(m[2] or '')
                assert position is not None, f'Missing speculative position label: {path}'
                positions[int(position[1])] += float(m[3])
    if positions:
        collected[SPEC_POSITION] = dict(positions)
    return dict(collected)

def engines(folder):
    rows,missing = clients(folder)
    assert not missing
    first=min(r['start_ns'] for r in rows)/1e6
    end=max(r['end_ns'] for r in rows)/1e6
    snapshots=defaultdict(dict)
    for p in (folder/'prometheus').glob('*.prom'):
        ts, _, port = p.stem.partition('-')
        if ts.isdecimal() and port in ('19011','19012','19013','19014'):
            snapshots[int(ts)][port]=p
    ticks=sorted(t for t,paths in snapshots.items() if len(paths)==4)
    def frame(t):
        per_engine = [metric_file(p) for p in snapshots[t].values()]
        return {k:sum(s[k] for s in per_engine) for k in NAMES if all(k in s for s in per_engine)}
    before=max(t for t in ticks if t<first)
    after=max(ticks)
    a,b=frame(before),frame(after)
    timings={}
    for stage in STAGES:
        suffixes=[stage+'_sum',stage+'_count']
        if not all(k in a and k in b for k in suffixes): continue
        seconds,count=(b[k]-a[k] for k in suffixes)
        assert seconds>=0 and count>=0
        timings[stage]={'count':int(count),'mean_ms':1000*seconds/count if count else None}
    sampled={t:frame(t) for t in ticks if first<=t<=end}
    def gauges(ts):
        return {k:dist(sampled[t].get(k) for t in ts) | {'max':max((sampled[t][k] for t in ts if k in sampled[t]),default=None)} for k in GAUGES}
    first_terminal = min(r['end_ns'] for r in rows)/1e6
    origins = [r for r in rows if r['ok'] and r['origin']]
    later = [r['end_ns']/1e6 for r in origins if r['start_ns']/1e6 >= first_terminal]
    opening = sum(r['start_ns']/1e6 < first_terminal for r in origins)
    early = None
    if later:
        candidates = []
        for t in ticks:
            if t < first_terminal or t >= min(later) - 250:
                continue
            written = max(p.stat().st_mtime*1000 for p in snapshots[t].values())
            if first_terminal <= written < min(later)-250:
                candidates.append((t,written))
        if candidates:
            t,written = max(candidates)
            current = frame(t)
            metrics = {}
            for key in ('request_queue_time_seconds','request_prefill_time_seconds'):
                total,count = key+'_sum',key+'_count'
                if total in current and total in a and count in current and count in a:
                    n = current[count]-a[count]
                    if 0 < n <= opening:
                        metrics[key] = {'count':int(n),'mean_ms':1000*(current[total]-a[total])/n}
            early = {'opening_origins':opening,'last_scrape_write_offset_ms':written-first,
                     'next_cohort_first_origin_end_offset_ms':min(later)-first,
                     'native_origin_completions_by_last_write':sum(r['end_ns']/1e6<=written for r in origins),
                     'histogram_delta':metrics,'scope':'Four engine counters before the first later client origin '
                     'completed, with a 250 ms margin. Individual engine-to-client matches are not available.'}
    speculative = None
    if all(k in a and k in b for k in SPEC):
        assert after >= end
        per_port = {}
        for port in sorted(snapshots[before]):
            initial = metric_file(snapshots[before][port])
            final = metric_file(snapshots[after][port])
            counts = [final[k]-initial[k] for k in SPEC]
            assert all(v >= 0 and v.is_integer() for v in counts) and counts[2] <= counts[1]
            per_port[port] = dict(zip(('drafts','draft_tokens','accepted_tokens'),map(int,counts)))
            start_positions = initial.get(SPEC_POSITION, {})
            end_positions = final.get(SPEC_POSITION, {})
            if start_positions or end_positions:
                assert start_positions.keys() == end_positions.keys(), f'Speculative positions changed on {port}'
                deltas = {pos: end_positions[pos]-start_positions[pos] for pos in sorted(start_positions)}
                assert all(v >= 0 and v.is_integer() for v in deltas.values()), port
                assert sum(deltas.values()) == counts[2], f'Speculative position deltas disagree with total on {port}'
                per_port[port]['accepted_tokens_per_position'] = {pos: int(v) for pos, v in deltas.items()}
        drafted = sum(r['draft_tokens'] for r in per_port.values())
        accepted = sum(r['accepted_tokens'] for r in per_port.values())
        speculative = {'engines':per_port,'draft_tokens':drafted,'accepted_tokens':accepted,
                       'acceptance_fraction':accepted/drafted if drafted else None,
                       'one_token_drafting_observed_on_all_four': all(
                           r['draft_tokens'] == r['drafts'] and r['drafts'] > 0 for r in per_port.values())}
    return {'before_vs_start_ms':before-first,'last_scrape_vs_drain_ms':after-end,
            'successful_origin':sum(r['ok'] and r['origin'] for r in rows),'window_histogram_delta':timings,
            'speculative_decode':speculative,
            'early_completed_origins':early,
            'first_3s_sampled_gauges':gauges([t for t in sampled if t<first+3000]),'all_sampled_gauges':gauges(sampled)}
base=Path(sys.argv[1])
print(json.dumps({role:engines(Path(str(base)+'-'+role)) for role in ('D','G')},allow_nan=False))
"""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("window_stem")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    functions = (HERE/"stage_breakdown.py").read_text(encoding="utf-8").split('if __name__ == "__main__":')[0]
    result = collect(args.window_stem, (functions+REMOTE).encode())
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print({k:v['window_histogram_delta'] for k,v in result.items()})


if __name__ == "__main__":
    main()
