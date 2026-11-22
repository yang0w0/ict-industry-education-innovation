"""Offline artifact assembly only. No Go/build/gofmt/service/HTTP execution."""
from pathlib import Path
import datetime
import difflib
import hashlib
import json

ROOT=Path(__file__).resolve().parent
WORK=ROOT.parents[2]
PAR=WORK/'routecache-parallel-20261113'
sha=lambda b:hashlib.sha256(b).hexdigest()

def save(n,value):
    p=(ROOT/n).resolve();assert p.is_relative_to(ROOT.resolve())
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))

specs={
 '891':(PAR/'e2e/versions/final-replay-guard-v12-891-04/source',PAR/'e2e/versions/final-replay-guard-v12-891-04/FILES-SHA256.json',None),
 '893':(WORK/'l3-lifecycle-goal-20261113-01/development-v13-891-observability-01/source',WORK/'l3-lifecycle-goal-20261113-01/development-v13-891-observability-01/delivery/FILES-SHA256.json','681691340721fd56fa0a71b7f81d3c9425180e85a66984559372986bc1b864b8'),
 '892':(PAR/'answer/ordinary-lifecycle-candidate-01/source',PAR/'answer/ordinary-lifecycle-candidate-01/SOURCE-MAP.json','fed3d4f5f47d7331cfeb23668f6c8cb18e431b79756edb185f2d29243bb1c398'),
 'c07':(PAR/'routing-capacity-observer-891-01/collector-tested-source-c07',PAR/'routing-capacity-observer-891-01/collector-evidence-c07/routing-capacity-collector-c07-a3ea885d36/tested-source-after.json','1e744b538ba76999518b1e938ef8120c6631394f26b3300427dce32a993d3df2'),
}

def prepare():
    assert not (ROOT/'source').exists(),'do not overwrite a prepared tree'
    maps={};bindings=[]
    for label,(tree,path,expected) in specs.items():
        raw=path.read_bytes();h=sha(raw)
        if expected:assert h==expected,(label,h)
        doc=json.loads(raw.decode('utf-8-sig'))
        mapping={x['path']:x['sha256'] for x in doc['files']} if label=='892' else doc
        assert all(isinstance(n,str) and isinstance(v,str) and len(v)==64 for n,v in mapping.items())
        maps[label]=mapping
        dest=ROOT/'inputs'/label/'SOURCE-MAP.original.json';dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
        assert sha(path.read_bytes())==h
        bindings.append({'input':label,'root':str(tree),'map_path':str(path),'map_sha256':h,'files':len(mapping)})
    baseline=maps['891'];changes={k:[n for n in sorted(set(baseline)|set(v)) if baseline.get(n)!=v.get(n)] for k,v in maps.items() if k!='891'}
    union=sorted(set().union(*(set(v) for v in maps.values())))
    overlap=[n for n in union if sum(n in changes[k] for k in changes)>1]
    assert {k:len(v) for k,v in changes.items()}=={'893':6,'892':5,'c07':20}
    assert overlap==['docs/interfaces/api.md','internal/api/server.go']
    rows=[]
    for n in union:
        assert not Path(n).is_absolute() and '..' not in Path(n).parts
        origins=[k for k in changes if n in changes[k]]
        if len(origins)>1:
            for k in specs:
                b=(specs[k][0]/n).read_bytes();assert sha(b)==maps[k][n]
                p=ROOT/'inputs'/k/'overlap'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
            for k in ('893','892','c07'):
                before=(ROOT/'inputs/891/overlap'/n).read_bytes().decode('utf-8-sig').replace('\r','')
                after=(ROOT/'inputs'/k/'overlap'/n).read_bytes().decode('utf-8-sig').replace('\r','')
                p=ROOT/'input-diffs'/(k+'__'+n.replace('/','__')+'.patch');p.parent.mkdir(exist_ok=True)
                p.write_text(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='891/'+n,tofile=k+'/'+n,n=4)),encoding='utf-8')
            rows.append({'path':n,'state':'PENDING_SEMANTIC_MERGE','changed_inputs':origins,'before':baseline.get(n),'input_hashes':{k:v.get(n) for k,v in maps.items()},'joint_sha256':None})
        else:
            owner=origins[0] if origins else '891';b=(specs[owner][0]/n).read_bytes();assert sha(b)==maps[owner][n]
            p=ROOT/'source'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
            rows.append({'path':n,'state':'EXACT_INPUT_BYTES','origin':owner,'before':baseline.get(n),'joint_sha256':sha(b)})
    audit=PAR/'cache-lead/joint-integration-01/INPUT-AUDIT.json'
    assert sha(audit.read_bytes())=='527e35a95e3050fd910b08930de11da7c8509bd0238dedb9de3e139f79edca7a'
    save('INPUT-BINDINGS.json',{'captured_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'inputs':bindings,
        'independent_cache_lead_audit':{'path':str(audit),'sha256':sha(audit.read_bytes()),'scope':'Lead reports3573 files exact; assembler verifies copied selected bytes and every overlap version'},
        'difference_counts':{k:len(v) for k,v in changes.items()},'differences':changes,'cross_changed':overlap,
        'union_paths':len(union),'source_owner':'This integrator only','binary':'NOT_BUILT','Go_build_gofmt_HTTP_native':0})
    save('PRELIMINARY-SOURCE-MAP.json',{'state':'ASSEMBLED898_PENDING2_OVERLAPS_NOT_RUNNABLE_FINAL','union_paths':len(union),
        'copied_files':sum(x['state']=='EXACT_INPUT_BYTES' for x in rows),'pending':overlap,'files':rows,'binary':'NOT_BUILT'})
    print(json.dumps({'root':str(ROOT),'maps':[{'input':x['input'],'sha256':x['map_sha256'],'files':x['files']} for x in bindings],
        'differences':{k:len(v) for k,v in changes.items()},'union':len(union),'copied':len(rows)-len(overlap),'pending':overlap,
        'preliminary_map_sha256':sha((ROOT/'PRELIMINARY-SOURCE-MAP.json').read_bytes())},ensure_ascii=True))

if __name__=='__main__':prepare()
