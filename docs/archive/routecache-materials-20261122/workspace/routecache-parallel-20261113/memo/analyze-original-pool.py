"""Read only the approved original request pool; no GT/labels/generators or Go."""
import argparse
import collections
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[1]
POOL=PROJECT/"l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03/r1/inputs.jsonl"
EXPECTED="62af4a2b35902adcaa381db9625706380421c1c4853c93ed8140a1d5b440bb98"
GO_SPACE="\t\n\v\f\r \u0085\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"


def compact(value):return json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True)
def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def trim_content(value):return "\n".join(line.rstrip(" \t\r") for line in value.split("\n")).strip(GO_SPACE)


def normalized_identity(payload):
    assert set(payload)=={"model","messages","temperature","max_tokens","stream"}
    assert isinstance(payload["model"],str) and type(payload["temperature"]) in (int,float)
    assert type(payload["max_tokens"]) is int and type(payload["stream"]) is bool
    assert math.isfinite(payload["temperature"])
    messages=[]
    for message in payload["messages"]:
        assert set(message)=={"role","content"}
        assert isinstance(message["role"],str) and isinstance(message["content"],str)
        messages.append((message["role"],trim_content(message["content"])))
    # Equivalence classes for the observed schema and fixed tenant/revision/Extra.
    # This is not the literal Go SHA-256 serialization (which includes base64).
    return digest(compact([payload["model"],float(payload["temperature"]),payload["max_tokens"],messages]))


def summarize(counter,total):
    multiplicity=collections.Counter(counter.values())
    return dict(records=total,unique=len(counter),duplicate_excess=total-len(counter),duplicate_excess_rate=(total-len(counter))/total if total else None,
                records_belonging_to_repeated_groups=sum(n for n in counter.values() if n>1),repeated_groups=sum(n>1 for n in counter.values()),
                maximum_multiplicity=max(counter.values(),default=0),multiplicity_histogram=dict(sorted(multiplicity.items())))


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",default="original-pool-analysis-v11-01");args=parser.parse_args()
    out=ROOT/args.out;out.mkdir(exist_ok=False)
    raw=POOL.read_bytes();assert hashlib.sha256(raw).hexdigest()==EXPECTED
    literal=collections.Counter();structural=collections.Counter();normalized=collections.Counter();message_texts=collections.Counter()
    cohorts=collections.Counter();fields={k:collections.Counter() for k in ("model","temperature","max_tokens","stream")}
    normalized_by_cohort=collections.defaultdict(collections.Counter);identity_cohorts=collections.defaultdict(set)
    prefixes=[];last={};gaps=[];positions=collections.defaultdict(list);session_ids=set();normalization_changed=0;roles=collections.Counter();schemas=collections.Counter()
    decoder=json.JSONDecoder();rows=raw.decode("utf-8").splitlines();n=len(rows)
    # Fenwick counts one active last occurrence for each identity, for exact LRU
    # reuse distance without a quadratic scan of the 65,536 records.
    tree=[0]*(n+1)
    def add(i,delta):
        while i<=n:tree[i]+=delta;i+=i&-i
    def prefix(i):
        value=0
        while i:value+=tree[i];i-=i&-i
        return value
    distances=[];distinct=0;repeat_sequence=[];first_repeat_index=None
    for index,line in enumerate(rows):
        row=json.loads(line);assert set(row)=={"session_id","payload"}
        sid=row["session_id"];assert sid not in session_ids;session_ids.add(sid)
        cohort=sid.split("-",1)[0];cohorts[cohort]+=1;payload=row["payload"]
        start=line.index('"payload"')+len('"payload"');start=line.index(':',start)+1
        while line[start].isspace():start+=1
        _,end=decoder.raw_decode(line,start)
        literal[digest(line[start:end])]+=1;structural[digest(compact(payload))]+=1
        identity=normalized_identity(payload);normalized[identity]+=1;normalized_by_cohort[cohort][identity]+=1;identity_cohorts[identity].add(cohort)
        if cohort=="REPEAT":repeat_sequence.append(identity)
        positions[identity].append(index)
        for k in fields:fields[k][compact(payload[k])]+=1
        schemas[compact(sorted(payload))]+=1
        for message in payload["messages"]:
            roles[message["role"]]+=1;normalization_changed+=trim_content(message["content"])!=message["content"]
        message_texts[digest(compact(payload["messages"]))]+=1
        current=index+1
        if identity in last:
            if first_repeat_index is None:first_repeat_index=index
            previous=last[identity];gaps.append(current-previous);distances.append(distinct-prefix(previous));add(previous,-1)
        else:distinct+=1
        add(current,1);last[identity]=current
        if current in (128,256,512,1024,2048,4096,8192,16384,32768,65536):
            prefixes.append(dict(prefix_records=current,**{k:v for k,v in summarize(normalized,current).items() if k in ['unique','duplicate_excess','duplicate_excess_rate','repeated_groups']},
                                 nearest_repeat_gap_min=min(gaps,default=None),repeat_pairs_with_gap_le_32=sum(x<=32 for x in gaps)))
    result=dict(status="ORIGINAL_POOL_STATIC_ONLY_NO_NATIVE_TIMING",pool_path=str(POOL),pool_sha256=EXPECTED,pool_bytes=len(raw),records=n,unique_session_ids=len(session_ids),
                literal_payload=summarize(literal,n),structurally_equal_payload=summarize(structural,n),fixed_namespace_full_identity_classes=summarize(normalized,n),
                messages_before_normalization=summarize(message_texts,n),messages_changed_by_conservative_whitespace=normalization_changed,
                payload_schema_histogram=dict(schemas),payload_values={k:dict(v) for k,v in fields.items()},message_roles=dict(roles),cohorts=dict(cohorts),
                identity_by_cohort={k:summarize(v,sum(v.values())) for k,v in normalized_by_cohort.items()},identities_crossing_NEW_REPEAT=sum(len(v)>1 for v in identity_cohorts.values()),prefixes=prefixes,
                adjacent_occurrence_gaps=dict(count=len(gaps),minimum=min(gaps,default=None),maximum=max(gaps,default=None),counts_le={str(t):sum(x<=t for x in gaps) for t in [1,2,4,8,16,32,64,128,256,512,1024,2048,4096]}),
                first_exact_repeat_zero_based_index=first_repeat_index,
                repeat_cohort_periodic_identity=dict(period=2000,entire_sequence_follows_period=all(k==repeat_sequence[i%2000] for i,k in enumerate(repeat_sequence))),
                LRU_static_reuse_distance=dict(count=len(distances),minimum=min(distances,default=None),maximum=max(distances,default=None),counts_lt={str(t):sum(x<t for x in distances) for t in [1,16,32,64,128,256,512,1024,2048,4096]},assumptions="Every raw identity admitted, no TTL/invalidation/exact filtering. This hypothetical is NOT an upper bound for selective real memo admission."),
                limits=["Original request file only; no labels/GT/blind-set/generator read.","Normalized identity equivalence surrogate applies only to asserted text-only 5-field schema, fixed tenant/model-revision/Extra. Not literal Go key hashes.","Distinct wordings or workload REPEAT labels do not prove semantic equivalence; full-identity memo cannot merge paraphrases.","Index gaps are not time, completion order, memo residence, RPC savings, or native hit rates. C32 dispatch/drain/TTL and global publication invalidate opportunities.","Only requests surviving L1/L2, policy, cancellation/version/mutation and diagnostic bypass can probe memo."])
    (out/"SUMMARY.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    groups=[dict(identity_sha256=k,count=len(v),first_index=v[0],last_index=v[-1],minimum_gap=min((b-a for a,b in zip(v,v[1:])),default=None),cohorts=sorted(identity_cohorts[k])) for k,v in positions.items() if len(v)>1]
    (out/"REPEATED-IDENTITIES.json").write_text(json.dumps(groups,indent=2),encoding="utf-8")
    print(json.dumps({k:result[k] for k in ['records','pool_sha256','literal_payload','structurally_equal_payload','fixed_namespace_full_identity_classes','cohorts','messages_changed_by_conservative_whitespace','adjacent_occurrence_gaps','LRU_static_reuse_distance']},ensure_ascii=False))


if __name__=="__main__":main()
