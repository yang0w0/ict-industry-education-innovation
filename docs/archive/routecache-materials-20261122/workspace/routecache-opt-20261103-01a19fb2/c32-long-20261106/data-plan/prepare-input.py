"""Prepare the C32 600s finite sequential Mooncake trace. This starts no services."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / "dg30v2/data"
OUT = HERE / "data"
COUNT = 48000
SOURCE_PREFIX = {"requests": "61bda10304cc1f13da277e4d34c6008bd5b1b3544b135f6e2ccab0582b777363",
                 "labels": "1beffcd638da4ef628f723303d04884c61a221277d4d5e9b761c1ffe0a06693d"}
GRAMMAR = "1be7d77222256ed7e3f36da2207410c844ec9244c7e6e25fd1983eecd9cfd870"
SHUFFLE = 2026110501
EXTENSION = 2026110601


def digest(b):
    return hashlib.sha256(b).hexdigest()


def record(v):
    return (json.dumps(v, ensure_ascii=False, separators=(",", ":")) + "\r\n").encode("utf-8")


def grammar():
    assert digest((ROOT / "workload.py").read_bytes()) == GRAMMAR
    sys.path.insert(0, str(ROOT))
    import workload
    assert digest(workload.SOURCE.read_bytes()) == workload.SOURCE_SHA256
    return workload


def records(g):
    prefix = {}
    for name in SOURCE_PREFIX:
        raw = (BASE / f"{name}.jsonl").read_bytes()
        assert digest(raw) == SOURCE_PREFIX[name]
        prefix[name] = raw.splitlines(keepends=True)
    n0 = len(prefix["requests"])
    assert n0 == len(prefix["labels"]) == 6000
    used_repeat = set()
    flip = random.Random(SHUFFLE)
    for i in range(0, n0, 2):
        left=bool(flip.getrandbits(1))
        assert (json.loads(prefix["labels"][i])["cohort"] == "REPEAT") == left
        for k in (i, i+1):
            lr = json.loads(prefix["labels"][k])
            if lr["cohort"] == "REPEAT":
                used_repeat.add(lr["REPEAT_source_index"])
            yield prefix["requests"][k],prefix["labels"][k]
    pairs0, pairs1 = n0//2, COUNT//2
    family_len = (pairs1-pairs0)//4
    novel_orders = []
    repeat_orders = []
    for group in range(4):
        candidates = [j for j in range(group, 32768, 4) if j not in used_repeat]
        repeat_orders.append(random.Random(EXTENSION+100+group).sample(candidates,family_len))
        novel_orders.append(random.Random(EXTENSION+10+group).sample(range(1000000+pairs0+group,1000000+pairs1,4),family_len))
    for pair in range(pairs0,pairs1):
        grp, idx = pair%4,(pair-pairs0)//4
        novel_i, repeat_i = novel_orders[grp][idx], repeat_orders[grp][idx]
        new, facts = g.novel_prompt(novel_i)
        intent,repeat = g.repeat_prompt(repeat_i)
        texts = [("NEW",new,f"NEW-{facts['operation']}-{novel_i}",facts),
                 ("REPEAT",repeat,intent,{"prime_intent_id":intent})]
        if flip.getrandbits(1):
            texts.reverse()
        for k,(cohort,text,ident,extra) in enumerate(texts):
            sid = f"MX1-{cohort}-{pair:06d}"
            req={"session_id":sid,"payload":{"model":g.MODEL,"messages":[{"role":"user","content":text}],
                                             "temperature":0,"max_tokens":512,"stream":True}}
            label={"sequence_index":2*pair+k,"pair_index":pair,"session_id":sid,"cohort":cohort,
                   "intent_id":ident,"prompt":text,"prompt_sha256":digest(text.encode()),"generator_seed":EXTENSION,
                   "NEW_source_index":novel_i if cohort=="NEW" else None,
                   "REPEAT_source_index":repeat_i if cohort=="REPEAT" else None,"semantic_expectation":
                   "unseen numeric facts requiring a distinct answer" if cohort=="NEW" else
                   "same fixed configuration fact as labelled prime, natural rephrasing",**extra,
                   "original_sequence_index":2*pair+(cohort=="REPEAT")}
            yield record(req),record(label)


def walk(write=False):
    g=grammar(); prime={g.normalize(json.loads(x)["prompt"]) for x in g.SOURCE.read_text(encoding="utf-8").splitlines() if x.strip()}
    assert len(prime)==4
    counters={k:Counter() for k in ("cohort","operations","repeat_intents","parity0","parity1")}
    ids=set(); seen=set(); answers=set(); source_indexes={"NEW":set(),"REPEAT":set()}
    hashes=[hashlib.sha256(),hashlib.sha256()]; sizes=[0,0]
    if write and OUT.exists():raise FileExistsError(OUT)
    if write:OUT.mkdir()
    handles=[(OUT/f"{name}.jsonl").open('xb') for name in ("requests","labels")] if write else []
    try:
        for i,rr in enumerate(records(g)):
            req,lab=(json.loads(x) for x in rr); sid=req['session_id']; cohort=lab['cohort']; text=req['payload']['messages'][0]['content']; norm=g.normalize(text)
            assert lab['sequence_index']==i and lab['pair_index']==i//2 and sid==lab['session_id']==f'MX1-{cohort}-{i//2:06d}'
            assert sid not in ids and norm not in seen and norm not in prime and lab['prompt']==text and lab['prompt_sha256']==digest(text.encode())
            assert req=={"session_id":sid,"payload":{"model":g.MODEL,"messages":[{"role":"user","content":text}],"temperature":0,"max_tokens":512,"stream":True}}
            ids.add(sid);seen.add(norm);counters['cohort'][cohort]+=1;counters[f'parity{i%2}'][cohort]+=1
            j=lab[f'{cohort}_source_index']; assert j not in source_indexes[cohort]; source_indexes[cohort].add(j)
            if cohort=='NEW':
                expect,fa=g.novel_prompt(j);assert expect==text and lab['expected_integer_answer']==fa['expected_integer_answer'] not in answers
                answers.add(fa['expected_integer_answer']);counters['operations'][fa['operation']]+=1
            else:
                it,expect=g.repeat_prompt(j);assert it==lab['prime_intent_id']==lab['intent_id'] and expect==text
                counters['repeat_intents'][it]+=1
            for h,(digest_s,raw) in enumerate(zip(hashes,rr)):
                digest_s.update(raw);sizes[h]+=len(raw)
                if write:handles[h].write(raw)
        assert len(ids)==len(seen)==COUNT and len(answers)==COUNT//2
        assert all(n==COUNT//8 for n in counters['operations'].values()) and all(n==COUNT//8 for n in counters['repeat_intents'].values())
    finally:
        for f in handles:f.close()
    d={"schema":"C32_600s_shared_finite_mooncake_v1","passed":True,"requests":COUNT,"planned_cohorts":dict(counters['cohort']),
       "input_sha256":hashes[0].hexdigest(),"labels_sha256":hashes[1].hexdigest(),
       "input_bytes":sizes[0],"labels_bytes":sizes[1],"logical_payload_bytes":sum(sizes),
       "prefix_count":6000, "byte_identical_prefix_sha256":SOURCE_PREFIX,
       "finite_cap_rps_at_600s":COUNT/600, "require_native_window": "If cap reached before 600s, classify invalid; never loop or truncate.",
       "pair_direction_seed":SHUFFLE,"extension_without_replacement_seed":EXTENSION,"shape":{k:dict(v) for k,v in counters.items()},
       "normalized_unique_texts":len(seen),"unique_ids":len(ids),"distinct_NEW_expected_answers":len(answers),"prime_source_sha256":g.SOURCE_SHA256,
       "prime_count":len(prime),"exact_prime_overlap":0,"model":g.MODEL,"max_tokens":512,"temperature":0,"stream":True,
       "labels_reach_model":False,"grammar_sha256":GRAMMAR,"builder_sha256":digest(Path(__file__).read_bytes()),
       "native_sequence":"AIPerf Mooncake trace sequential, one user message/session, no timestamps, no loops, no assigned-node labels."}
    if write: (OUT/"workload-audit.json").write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    return d


if __name__=="__main__":
    arg=argparse.ArgumentParser();arg.add_argument("--write",action="store_true")
    result=walk(arg.parse_args().write)
    print(json.dumps(result,ensure_ascii=False))
