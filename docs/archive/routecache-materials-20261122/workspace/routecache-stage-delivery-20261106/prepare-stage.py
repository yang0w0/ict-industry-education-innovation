from pathlib import Path
import csv, hashlib, json, shutil, subprocess
here=Path(__file__).resolve().parent
exp=here.parent/'routecache-opt-20261103-01a19fb2'
canonical=here/'canonical'
destinations=[here/'ch15-main',here/'yang-noooow']
release=Path('deliverables/routecache-c30-20261106')
b24=exp/'continuation-20261104-01a1a6b3/candidate-b24'
dg=exp/'scheduler-followup-20261105'
pfix=exp/'dg22-cache-c30-followup-20261105/parser/parser-overlay.patch'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def git(d,*args):return subprocess.run(['git','-C',str(d),*args],capture_output=True,check=True).stdout
def copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,dst)
def store(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
seal=read(b24/'candidate-v24.json')
assert git(canonical,'rev-parse','HEAD').decode().strip()==seal['source_commit']
assert sha(b24/'source-v24.patch')==seal['patch']['sha256']
for name,want in seal['source_files'].items():
    source=b24/'source-v24'/name
    assert sha(source)==want,name
    copy(source,canonical/name)
dgseal=read(dg/'native-dg22/source-candidate.json')
assert len(seal['source_files'])==46
patches={'B24-to-DG22.patch':(dg/'source-dg22-vs-b24.patch','3bda5662231036678eb5efeff32acad7fc530d94b61676082cf693f7715a9847'),'DG22-to-parser-P.patch':(pfix,'55f07d05241e0a47f046fe4672fbc7495f290cb170897432baddf2097653cba1')}
for p,expected in patches.values():assert sha(p)==expected,p
lst=git(canonical,'ls-tree','-r','--name-only','-z','HEAD','--','cmd/gateway','internal','services/mock-backend','tools/loadgen','go.mod','go.sum').decode().split('\x00')
files=set(filter(None,lst)) | set(seal['source_files'])
# Include every pre-existing file to which the optional patches apply so both branches can reconstruct the candidates.
for path in dgseal['candidate_source_files']:
    if (canonical/path).is_file():files.add(path)
for p in ('docs/interfaces/registry.md','docs/interfaces/gateway.md','docs/interfaces/mock-backend.md','docs/interfaces/tooling.md'):
    if (canonical/p).is_file():files.add(p)
identity={
 'format':'routecache-source-stage-v1','baseline':'B24','evidence_scope':'Native C30 AIPerf, fixed Mock. DG22 and parser P are experimental.',
 'historical_base':seal['source_commit'],'b24_historical_patch_sha256':seal['patch']['sha256'],
 'b24_seal_sha256':sha(b24/'candidate-v24.json'),'b24_source_file_count':46,
 'source_hash_policy':'baseline_git_blobs_sha256 uses LF-normalized checkout bytes. The original 46-file seal records working tree bytes separately.',
 'baseline_git_blobs_sha256':{n:hashlib.sha256((canonical/n).read_bytes().replace(b'\r\n',b'\n')).hexdigest() for n in sorted(files)},
 'sealed_46_original_bytes':dict(sorted(seal['source_files'].items())),
 'archived_experimental_patches_sha256':{name:digest for name,(file,digest) in patches.items()},
 'published_experimental_patches_sha256':{name:hashlib.sha256(file.read_bytes().replace(b'\r\n',b'\n')).hexdigest() for name,(file,digest) in patches.items()},
 'historical_binaries_sha256':{'B24':'8aa1304ec46cfbe4899cd64700594838aa84dc7d41f3b8d42600e009db1a4001','DG22':'8337d4dfa68ab23ee6bac1430409fa35c4d10c7c7aa32743a36155496aae09e2','Mock':'9ae942ffad5c35d32fde7824b6c379d620fa81cbf55a8da7135c5845134ce1b7'},
}
assert sha(canonical/'services/mock-backend/main.go').lower()=='249dee8be2ee35164b4bfc9c1d87998e48dff118de201095ffa28a7a2411ddaa'
pf=read(exp/'dg22-parser-pair-20261105/runner-v3/runtime-identity.json')['parser_gateway_binaries']
def match_p_hash(v):
    if isinstance(v,dict):
        for a in v.values():
            result=match_p_hash(a)
            if result:return result
    if isinstance(v,str) and len(v)==64 and v.startswith('2721b8'):return v
identity['historical_binaries_sha256']['parser-P']=match_p_hash(pf)
assert identity['historical_binaries_sha256']['parser-P']
for dst in destinations:
    for n in sorted(files):
        copy(canonical/n,dst/n)
    stage=dst/release;stage.mkdir(parents=True,exist_ok=True)
    (stage/'variants').mkdir(exist_ok=True)
    for name,(file,digest) in patches.items():(stage/'variants'/name).write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
    for p in (here/'evidence').iterdir():
        if p.is_file():copy(p,stage/'evidence'/p.name)
    store(stage/'source-identities.json',identity)
    print(dst.name,len(files),'source files checked, staged deliverable',stage)
