"""Compare model-delivered TPOT for common input occurrences from two completed arms."""
import argparse
import json
from pathlib import Path
from analyze_remote import collect, HERE


REMOTE = """
def index_rows(rows):
    by_payload = defaultdict(list)
    for r in rows:
        assert r['payload_sha256'] and r['session_num'] is not None
        by_payload[r['payload_sha256']].append(r)
    return {(h,i):r for h,rs in by_payload.items()
            for i,r in enumerate(sorted(rs, key=lambda row: row['session_num']))}

def tpot_summary(pairs):
    result = {'pairs':len(pairs)}
    for arm,slot in (('direct',0),('gateway',1)):
        rs = [p[slot] for p in pairs]
        result[arm] = {'origin_tpot_ms': dist(r['delivery_tpot_ms'] for r in rs),
                       'output_tokens': dist(r['output_tokens'] for r in rs)}
    result['within_pair_tpot_delta_ms'] = dist(g['delivery_tpot_ms']-d['delivery_tpot_ms'] for d,g in pairs)
    return result

folder = Path(sys.argv[1])
ds, dm = clients(Path(str(folder)+'-D'))
gs, gm = clients(Path(str(folder)+'-G'))
assert not dm and not gm
direct, gateway = index_rows(ds), index_rows(gs)
origins = {k:r for k,r in gateway.items() if r['ok'] and r['origin'] and r.get('delivery_tpot_ms') is not None}
pairs = [(direct[k],r) for k,r in origins.items() if k in direct and direct[k]['ok']
         and direct[k]['origin'] and direct[k].get('delivery_tpot_ms') is not None]
same = [(d,g) for d,g in pairs if d['answer_sha256']==g['answer_sha256'] and d['output_tokens']==g['output_tokens']]
steady = [(d,g) for d,g in same if min(d['start_ns']-ds[0]['start_ns'],g['start_ns']-gs[0]['start_ns']) >= 10**9]
result = {'direct_requests': len(ds), 'gateway_requests': len(gs), 'gateway_origin_tpot_valid':len(origins),
          'common_input_occurrences': tpot_summary(pairs), 'equal_output_and_tokens': tpot_summary(same),
          'equal_output_and_tokens_after_opening_second': tpot_summary(steady),
          'scope':'Diagnostic only. Input content hash and occurrence within native session order match. D/G were run in different time windows and may have different co-runners.'}
print(json.dumps(result,allow_nan=False))
"""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("window_stem")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    reader = (HERE / "stage_breakdown.py").read_text(encoding="utf-8").split('if __name__ == "__main__":')[0]
    result = collect(args.window_stem, (reader + REMOTE).encode("utf-8"))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(result["equal_output_and_tokens_after_opening_second"])


if __name__ == "__main__":
    main()
