"""Reconcile semantic vector call and RPC counts and same-request tail clocks."""
import argparse
import json
from pathlib import Path
from analyze_remote import HERE, collect

REMOTE = """
import yaml
p = Path(sys.argv[1])
rs,_ = clients(p)
attach_gateway(p,rs)
tail = slow_ttft(rs)
hit_ids = {r['request_id'] for r in tail if not r['origin']}
tail_ids = {r['request_id'] for r in tail}
ids = {r['request_id'] for r in rs}
all_modes = Counter()
hit_modes = Counter()
hit_residual = []
retry_groups = defaultdict(list)
if OBSERVER_SHA:
    assert json.loads((p/'manifest.json').read_bytes())['gateway_sha256'] == OBSERVER_SHA
for line in (p/'gateway.log').open():
    try: evt=json.loads(line)
    except ValueError: continue
    rid = evt.get('request_id')
    if rid not in ids or evt.get('msg')!='request': continue
    vector=(evt.get('semantic_observation') or {}).get('vector') or {}
    if type(vector.get('caller_ns')) is not int: continue
    mode = vector.get('mode') or 'unreported'
    all_modes[mode]+=1
    if OBSERVER_SHA:
        retries = vector.get('refresh_retries', 0)
        elapsed = vector.get('refresh_retry_elapsed_ms')
        assert type(retries) is int and 0 <= retries <= 65535
        assert (elapsed is None and retries == 0) or (type(elapsed) is int and 0 <= elapsed <= 65535 and retries > 0)
        sample = (retries, elapsed, vector['caller_ns'] / 1e6)
        retry_groups['all_vector_calls'].append(sample)
        if rid in tail_ids:
            retry_groups['slow_hits' if rid in hit_ids else 'slow_origins'].append(sample)
    if rid in hit_ids:
        hit_modes[mode]+=1
        if type(vector.get('shared_wait_ns')) is int:
            hit_residual.append((vector['caller_ns']-vector['shared_wait_ns'])/1e6)
files = sorted(f for f in (p/'diagnostics').glob('*-cache.json') if f.name.partition('-')[0].isdecimal())
before = json.loads((p/'cache-after-prime.json').read_bytes())['semantic_l3']
after = json.loads(files[-1].read_bytes())['semantic_l3']
counts = {}
for metric in ('lookups','stores','timeouts','failures'):
    counts[metric]=after[metric]-before[metric]
for metric in ('stage2_runs','stage2_narrowed','stage2_unnarrowed','vector_samples','speculation_reused'):
    counts[metric]=after['stage'][metric]-before['stage'][metric]
for lane in ('lookup','background'):
    for metric in ('embedding','vector_search','rerank'):
        counts[lane+'_'+metric]=after['rpc'][lane][metric]-before['rpc'][lane][metric]
cfg=yaml.safe_load((p/'gateway.yaml').read_bytes())
def retry_summary(rows):
    return {'calls':len(rows),'calls_with_retry':sum(n>0 for n,t,c in rows),
            'recognized_retries':sum(n for n,t,c in rows),'saturated_counts':sum(n==65535 for n,t,c in rows),
            'saturated_elapsed_samples':sum(t==65535 for n,t,c in rows),
            'caller_wall_ms':dist(c for n,t,c in rows),'elapsed_to_last_retry_ms':dist(t for n,t,c in rows if n and t<65535),
            'elapsed_after_last_retry_ms':dist(c-t for n,t,c in rows if n and t<65535)}
print(json.dumps({'window':p.name,'complete_lookup':cfg['cache']['l3']['complete_lookup'],
    'native_requests':len(rs),'elapsed_ms_from_drain_to_last_numeric_snapshot':int(files[-1].name.partition('-')[0])-max(r['end_ns'] for r in rs)/1e6,
    'after_prime_to_last_snapshot_delta':counts,'vector_caller_samples_in_native_records':sum(all_modes.values()),
    'last_vector_mode_all_requests':dict(all_modes),'slow_ttft_tail_n':len(tail),'slow_ttft_tail_hits':len(hit_ids),
    'slow_hit_last_vector_modes':dict(hit_modes),'slow_hit_vector_caller_minus_observed_shared_wait_ms':dist(hit_residual),
    'recognized_refresh_by_request':{group:retry_summary(retry_groups[group]) for group in
        ('all_vector_calls','slow_hits','slow_origins')} if OBSERVER_SHA else None,
    'vector_rpc_minus_completed_vector_outer_calls':counts['lookup_vector_search']-counts['vector_samples'],
    'scope':'RPC counter counts actual HTTP-client invocations including errors/cancels and has independent lookup/background lanes. Its aggregate delta does not identify which request retried, the cause, or how long a refresh took.'},allow_nan=False))
"""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("window")
    p.add_argument("output", type=Path)
    p.add_argument("--observer", action="store_true", help="Verify the instrumented binary before interpreting retry fields.")
    args = p.parse_args()
    funcs = (HERE/"stage_breakdown.py").read_text(encoding="utf-8").split('if __name__ == "__main__":')[0]
    observer_sha = None
    if args.observer:
        receipt = HERE.parent/"candidate/steady-vector-observer/receipt.json"
        observer_sha = json.loads(receipt.read_bytes())["candidate_sha256"]
    result = collect(args.window,(funcs+"\nOBSERVER_SHA = "+repr(observer_sha)+"\n"+REMOTE).encode())
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    print(result["window"],result["after_prime_to_last_snapshot_delta"]["vector_samples"],
          result["after_prime_to_last_snapshot_delta"]["lookup_vector_search"],result["slow_hit_last_vector_modes"])


if __name__ == "__main__":
    main()
