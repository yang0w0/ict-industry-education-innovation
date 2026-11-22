"""Count dispatches with a visible choice between a prefill cohort and a decoding GPU."""
import argparse
import json
from pathlib import Path

from analyze_remote import collect


REMOTE = """
from collections import Counter
from datetime import datetime
import calendar, json, re, sys
from pathlib import Path

def unix_ns(iso):
    stamp = re.fullmatch(r'(.{19})(?:[.]([0-9]{1,9}))?(Z|[+-][0-9]{2}:[0-9]{2})', iso)
    if stamp is None:
        raise ValueError("invalid exposure timestamp")
    second, fraction, offset = stamp.groups()
    base = datetime.fromisoformat(second + ('+00:00' if offset == 'Z' else offset))
    return calendar.timegm(base.utctimetuple()) * 10**9 + int((fraction or '').ljust(9, '0'))

def summarize(folder, physical):
    native = {r['request_id']:r for r in map(json.loads, (folder/'requests-audited.jsonl').open())
              if r['ok'] and r['cache_status'] not in ('HIT', 'MERGED')}
    seen, events = set(), []
    counts = Counter()
    for line in (folder/'gateway.log').open():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        rid = row.get('request_id')
        if row.get('msg') != 'request' or rid not in native:
            continue
        assert rid not in seen
        seen.add(rid)
        node = row['backend_id']
        enter = row['handler_enter_unix_ns']
        dispatch = enter + row['upstream_attempt_dispatch_elapsed_ns']
        first = enter + row['first_visible_ttft_ns']
        end = unix_ns(row['decode_load_exposure']['ended_at'])
        assert node in physical and dispatch <= first <= end
        events.extend(((dispatch, 2, node), (first, 1, node), (end, 0, node)))
    assert set(native) == seen and events
    prefills, decodes = Counter(), Counter()
    start = min(r['start_ns'] for r in native.values())
    for stamp, phase, node in sorted(events):
        if phase == 0:
            decodes[node] -= 1
        elif phase == 1:
            prefills[node] -= 1
            decodes[node] += 1
        else:
            if stamp >= start + 10**9:
                counts['post_first_second_dispatches'] += 1
                groups = set(physical.values())
                free = {physical[n] for n in physical if prefills[n] + decodes[n] < 32}
                if free == groups:
                    counts['both_gpus_have_visible_slot'] += 1
                    pre = {g:sum(prefills[n] for n in physical if physical[n] == g) for g in groups}
                    dec = {g:sum(decodes[n] for n in physical if physical[n] == g) for g in groups}
                    mixed = [g for g in groups if pre[g] > 0]
                    if len(mixed) == 1:
                        target, = mixed
                        other, = groups - {target}
                        if dec[other] > 0:
                            counts['one_gpu_prefill_other_decode_only'] += 1
                            counts['already_routed_to_prefill_gpu' if physical[node] == target
                                   else 'routed_to_decode_only_gpu'] += 1
                            target_load, other_load = pre[target] + dec[target], dec[other]
                            if physical[node] != target and target_load < 32:
                                counts['alternative_prefill_card_total_below_native_cap'] += 1
                                if target_load <= other_load:
                                    counts['alternative_prefill_card_no_busier'] += 1
                                if target_load <= other_load + 1:
                                    counts['alternative_prefill_card_at_most_one_busier'] += 1
            prefills[node] += 1
    assert not any(prefills.values()) and not any(decodes.values())
    return {'successful_origins': len(native), 'counts': dict(counts)}

folder = Path(sys.argv[1])
print(json.dumps({f.name:summarize(f, PHYSICAL) for f in sorted(folder.glob('C*-G')) if f.is_dir()}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("remote_job")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    ready = Path(__file__).resolve().parents[2] / "routecache-d52-tpot-sampling-20261118" / "services-ready.json"
    physical = json.loads(ready.read_bytes())["groups"]
    assert len(physical) == 4 and sorted(list(physical.values()).count(g) for g in set(physical.values())) == [2, 2]
    data = collect(args.remote_job, ("PHYSICAL = " + repr(physical) + "\n" + REMOTE).encode())
    evidence = {"windows": data, "scope": "Gateway dispatch, first-visible and end-of-decode exposure timestamps. Visible slots approximate actual registry availability. The alternative route and its effect on TPOT are unmeasured."}
    args.output.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(data))


if __name__ == "__main__":
    main()
