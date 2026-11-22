"""Count real returned-request cache reasons without changing acceptance logic."""
from collections import Counter
import json
from pathlib import Path

IMPL = Path(__file__).resolve().parent.parent
ROOT = IMPL.parent/'rc4030-perf/c64-r005-02'
ROUND = IMPL/'handoff-c64/rounds/C64-R005'


def read(p):
    return json.loads(p.read_text('utf-8'))


def main():
    assert read(ROOT/'runtime-ended.json')['complete'] is True
    windows, pools = [], {a:Counter() for a in ('A','B')}
    for arm in read(ROOT/'manifest.json')['arms']:
        folder = ROOT/'runs'/arm['name']
        audited = {r['request_id']:r for r in read(folder/'requests-audited.json')}
        reasons, seen = Counter(), set()
        for line in (folder/'gateway.log').open(encoding='utf-8'):
            if not line.startswith('{'):
                continue
            v = json.loads(line)
            rid = v.get('request_id')
            if v.get('msg')!='request' or rid not in audited:
                continue
            assert rid not in seen
            seen.add(rid)
            r = audited[rid]
            key = (r['cohort'],r['cache_status'],v.get('semantic_reason','UNAVAILABLE'))
            reasons[key] += 1
            pools[arm['arm']][key] += 1
        assert len(seen)==len(audited)
        windows.append(dict(window=arm['name'],arm=arm['arm'],requests=len(seen),
            reasons=[dict(cohort=k[0],cache_status=k[1],semantic_reason=k[2],count=n) for k,n in sorted(reasons.items())]))
    out = dict(schema='c64-r005-cache-reason-audit-v1',windows=windows,
        pools={a:[dict(cohort=k[0],cache_status=k[1],semantic_reason=k[2],count=n) for k,n in sorted(c.items())] for a,c in pools.items()},
        cache_selected_source_correctness='UNKNOWN; reason labels and NEW-zero checks do not bind the stored answer source',
        factual_answer_correctness='Independent config factual audit remains separate; no expected_answer_id retrofit',
        task_complete=False)
    with (ROUND/'cache-reasons.json').open('x',encoding='utf-8') as f:
        json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps(out['pools'],ensure_ascii=False))


if __name__=='__main__':
    main()
