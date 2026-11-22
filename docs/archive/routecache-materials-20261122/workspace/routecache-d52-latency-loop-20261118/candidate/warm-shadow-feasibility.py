"""Evaluate one warm sibling-choice variant on completed gateway logs. Export aggregates only."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(ROOT))
from analyze_remote import collect
from decode_overlap import REMOTE_ANALYSIS

REMOTE = '''
import yaml
import re

def valid_ttft(s, age_limit):
    age = s['ttft_signal_age_ms']
    return s['ttft_signal_valid'] and age is not None and 0 <= age <= age_limit

def evaluate(folder):
    rows, missing = clients(folder)
    assert not missing
    seeds_end = min(r['end_ns'] for r in rows)
    selected = {r['request_id']: r for r in rows if r['ok'] and r['origin'] and r.get('delivery_tpot_ms') is not None}
    assert len(selected) == sum(r['ok'] and r['origin'] and r.get('delivery_tpot_ms') is not None for r in rows)
    conf_path = folder/'private-gateway.yaml'
    if not conf_path.exists():
        conf_path = next(folder.glob('*.yaml'))
    jc = yaml.safe_load(conf_path.read_bytes())['routing']['first_token_joint']
    actual = jc.get('shared_gpu', {})
    grouped = bool(actual) and set(actual) == set(PEERS) and all(actual[n] == actual[p] for n,p in PEERS.items()) and len(set(actual.values())) == 2
    max_age = jc.get('max_signal_age_ms') or 5000
    streams = defaultdict(list)
    ranges = {}
    for rid, r in selected.items():
        start = r['start_ns'] + round(r['ttft_ms']*1e6)
        end = r['end_ns']
        assert end > start
        streams[r['backend']].append((start, end))
        ranges[rid] = (start, end)
    occupancy = {n: busy_periods(intervals) for n,intervals in streams.items()}
    counts, changes_by_overlap, origin_by_overlap, strategy = Counter(), Counter(), Counter(), Counter()
    missing_reason = Counter()
    opening_origins = 0
    why_unavailable = Counter()
    margins, feasible_margin = [], []
    amount = defaultdict(list)
    complete_loads = []
    seen = set()
    for raw in (folder/'gateway.log').open():
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        rid = event.get('request_id')
        if event.get('msg') != 'request' or rid not in selected:
            continue
        assert rid not in seen
        seen.add(rid)
        r = selected[rid]
        opening_origins += r['start_ns'] < seeds_end
        base = r['backend']
        sib = PEERS[base]
        lo,hi = ranges[rid]
        overlap = occupancy[sib](hi)-occupancy[sib](lo)
        group = 'none' if overlap == 0 else ('entire' if overlap == hi-lo else 'partial')
        origin_by_overlap[group] += 1
        decisions = event.get('route_decision_evidence') or []
        if len(decisions) != 1:
            why_unavailable['not_single_decision'] += 1
            continue
        d = decisions[0]
        if d.get('selected_backend') != base or not d.get('decision_backend_matches_scheduler_choice'):
            why_unavailable['chosen_mismatch'] += 1
            continue
        scores = {c['backend_id']: c for c in d['candidate_scores']}
        fields = {n: {} for n in scores}
        for f in d['fields']:
            if f['source']=='local_ledger' and f['valid'] and not f['fallback_used']:
                fields[f['candidate_backend_id']][f['field']] = f['value']
        if base not in scores or sib not in scores or any(not {'active_decode','effective_inflight'} <= set(fields[n]) for n in (base,sib)):
            why_unavailable['peer_or_ledger_missing'] += 1
            why = set()
            for rejected in d.get('rejected_candidates') or []:
                if rejected.get('InstanceID') != sib:
                    continue
                codes = [str(rejected.get(k) or 'unspecified') for k in ('Stage','Gate','Dimension','Reason')]
                why.add('/'.join(v if re.fullmatch('[A-Za-z0-9._ -]{1,70}',v) else 'other' for v in codes))
            if sib in scores:
                missing_reason['candidate_present_unusable_ledger'] += 1
            else:
                missing_reason[' | '.join(sorted(why)) if why else 'candidate_absent_no_recorded_reason'] += 1
            continue
        assert scores[base]['selected_by_scheduler']
        a, b = scores[base], scores[sib]
        x, y = fields[base], fields[sib]
        counts['scored_origin'] += 1
        is_opening = r['start_ns'] < seeds_end
        if is_opening:
            counts['opening_scored'] += 1
        if set(scores)==set(PEERS) and all({'active_decode','effective_inflight'}<=set(v) for v in fields.values()):
            total = sum(v['effective_inflight'] for v in fields.values())
            complete_loads.append(total)
        else:
            counts['partial_topology_snapshot'] += 1
        if max(x['active_decode'],y['active_decode']) == 0:
            why_unavailable['no_ongoing_decode_on_card'] += 1
            continue
        counts['card_decoding'] += 1
        if min(x['active_decode'],y['active_decode'])>0:
            counts['both_decoding_at_pick'] += 1
        reason = a['selection_strategy']
        strategy[reason] += 1
        if 'probe' in reason or 'cold_gpu' in reason:
            why_unavailable['protected_probe_or_cold_pick'] += 1
            continue
        if y['active_decode'] <= x['active_decode']:
            why_unavailable['sibling_not_decoding_more'] += 1
            continue
        if y['effective_inflight'] >= SLOTS:
            why_unavailable['sibling_at_native_capacity'] += 1
            continue
        counts['decoding_more_with_headroom'] += 1
        if not (valid_ttft(a,max_age) and valid_ttft(b,max_age)):
            why_unavailable['insufficient_fresh_ttft'] += 1
            continue
        counts['fresh_candidates'] += 1
        assert a['cost_unit'] == b['cost_unit']
        margin = b['cost']-a['cost']
        margins.append(margin)
        if margin>0:
            why_unavailable['higher_first_token_cost'] += 1
            continue
        if b['predicted_ttft_ms'] > a['predicted_ttft_ms']:
            why_unavailable['higher_predicted_ttft'] += 1
            continue
        if bool(b['conservative_ttft_ms']) != bool(a['conservative_ttft_ms']):
            why_unavailable['incomparable_conservative_ttft'] += 1
            continue
        if b['conservative_ttft_ms'] > a['conservative_ttft_ms']:
            why_unavailable['higher_conservative_ttft'] += 1
            continue
        counts['shadow_change'] += 1
        if is_opening:
            counts['opening_shadow_change'] += 1
        if x['effective_inflight'] == 0:
            counts['shadow_prevent_idle_replica_activation'] += 1
        if x['active_decode'] > 0:
            counts['shadow_drain_lighter_already_decoding_replica'] += 1
        changes_by_overlap[group] += 1
        feasible_margin.append(margin)
        for name,s in [('selected',a),('sibling',b)]:
            for k in ['predicted_ttft_ms','conservative_ttft_ms','cost']:
                amount[name+'_'+k].append(s[k])
    assert seen == set(selected)
    assert len(seen) == sum(why_unavailable.values())+counts['shadow_change']
    argv = json.loads((folder/'native/command.json').read_bytes())['argv']
    return {'window':str(folder),'client_concurrency':int(argv[argv.index('--concurrency')+1]),'joint_mode':jc['mode'],
            'base_yaml_contains_matching_shared_gpu':grouped,'base_yaml_shared_gpu_entries':len(actual),
            'native_slot_limit_per_replica':SLOTS,'fresh_ttft_limit_ms':max_age,'client_rows':len(rows),
            'successful_origin_tpot_rows':len(seen),'opening_origin_total':opening_origins,
            'missing_peer_explanations':dict(missing_reason),'matched_origin_by_observed_overlap':dict(origin_by_overlap),
            'counts':dict(counts),'exclusions_disjoint':dict(why_unavailable),'card_decoding_routes':dict(strategy),
            'shadow_changes_by_observed_overlap':dict(changes_by_overlap),'fresh_sibling_minus_base_cost':dist(margins),
            'shadow_sibling_minus_base_cost':dist(feasible_margin),'shadow_candidate_scores':{k: dist(v) for k,v in amount.items()},
            'full_snapshot_inflight':{**dist(complete_loads),'max':max(complete_loads,default=None),
                'at_least_64':sum(v>=64 for v in complete_loads),'at_least_127':sum(v>=127 for v in complete_loads)}}
try:
    print(json.dumps(evaluate(Path(sys.argv[1])), allow_nan=False))
except Exception as err:
    import traceback
    print(json.dumps({'error':type(err).__name__,'frames':[(f.name,f.lineno) for f in traceback.extract_tb(err.__traceback__)],
                      'missing_field':str(err) if isinstance(err,KeyError) else None}))
'''

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('window')
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    receipt = json.loads((ROOT.parent / 'routecache-d52-tpot-sampling-20261118/services-ready.json').read_bytes())
    groups = receipt['groups']
    peers = {n: next(k for k,v in groups.items() if k != n and v == gpu) for n,gpu in groups.items()}
    limits = {e['slots'] for e in receipt['engines']}
    assert len(peers) == 4 and limits == {32}
    shared = (ROOT/'analysis/stage_breakdown.py').read_text(encoding='utf-8').split('if __name__ == "__main__":')[0]
    common = REMOTE_ANALYSIS.split('def overlap_summary')[0]
    source = shared + common + '\nPEERS = ' + repr(peers) + '\nSLOTS = 32\n' + REMOTE
    result = collect(args.window, source.encode())
    if 'error' in result:
        print(json.dumps(result))
        raise SystemExit(1)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)+'\n', encoding='utf-8')
    print(json.dumps(result['counts']))

if __name__ == '__main__':
    main()
