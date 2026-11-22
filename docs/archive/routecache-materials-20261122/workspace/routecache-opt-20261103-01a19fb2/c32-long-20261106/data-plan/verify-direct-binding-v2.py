"""Verify one completed direct arm against actual per-request Mock evidence, without issuing load."""
import argparse
from collections import Counter
from contextlib import ExitStack
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODES = ("mock-a", "mock-b")


def open_text(path):
    with path.open('rb') as probe:
        compressed = probe.read(2) == b'\x1f\x8b'
    return gzip.open(path, 'rt', encoding='utf-8-sig') if compressed else path.open(encoding='utf-8-sig')


def direct_bind(raw, fast_log, slow_log):
    stages={}
    leftovers=Counter()
    for node,path in zip(NODES,(fast_log,slow_log),strict=True):
        with open_text(path) as f:
            for l in f:
                if '"mock_request_stages"' not in l:continue
                z=json.loads(l[l.index('{'):])
                assert z['backend_id']==node
                rid=z['request_id']
                if rid in stages:raise ValueError('duplicate Mock stage id')
                stages[rid]=z
    expected={}; seen=set(); order={};counts=Counter(); work=Counter(); strata=Counter();physical_vs_parity_disagreement=0
    with open_text(HERE/'data/labels.jsonl') as f:
        for seq,l in enumerate(f):
            x=json.loads(l);expected[x['session_id']]=x;order[x['session_id']]=seq
    with open_text(raw) as f:
        for l in f:
            row=json.loads(l);md=row['metadata'];sid=md['conversation_id'];rid=md['x_request_id']
            assert row['status']==200 and sid in expected and sid not in seen and rid==row['request_headers']['X-Request-ID']
            req=stages.pop(rid);assert req['status']=='completed' and not md.get('was_cancelled'); seen.add(sid)
            node=req['backend_id']; counts[node]+=1;work[node]+=req['output_work_units']
            lab=expected[sid];assert row['payload']['messages'][0]['content']==lab['prompt']
            strata[node,lab['cohort']]+=1
            if NODES[order[sid]%2]!=node: physical_vs_parity_disagreement+=1
    assert seen=={sid for sid,seq in order.items() if seq<len(seen)},'issued conversations must form finite prefix'
    for z in stages.values():leftovers[z['backend_id'],z['status']]+=1
    return {'schema':'C32_direct_native_actual_binding_v1','passed_join':True,'complete_issued_count':len(seen),
            'actual_mock_stage_by_node':dict(counts),'cohorts_by_node':{node:{co:strata[node,co] for co in ('NEW','REPEAT')} for node in NODES},
            'output_work_by_node':dict(work),'RR_absolute_count_delta':abs(counts[NODES[0]]-counts[NODES[1]]),
            'observed_payload_to_canonical_parity_disagreements':physical_vs_parity_disagreement,
            'unmatched_stage_counts':{node:{status:cnt for (n,status),cnt in leftovers.items() if n==node} for node in NODES},
            'Unmatched_stage_IDs':list(stages),'note':'Separately bind every unmatched stage to actual allowed priming/nonbusiness receipt; actual join and startup receipt are prerequisites, no assumption from CLI or log order.'}


if __name__=='__main__':
    arg=argparse.ArgumentParser(description=__doc__)
    for p in ('raw','fast','slow'):arg.add_argument(p,type=Path)
    a=arg.parse_args()
    print(json.dumps(direct_bind(a.raw,a.fast,a.slow),ensure_ascii=True))
