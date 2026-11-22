"""Seal the one online routing candidate after its required checks pass."""
import argparse,datetime,difflib,hashlib,json,pathlib,subprocess
HERE=pathlib.Path(__file__).resolve().parent
BASE=HERE.parent
NATIVE=HERE/'native-dg22'
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(pathlib.Path(p).read_text('utf-8'))
def save(p,v):
 if p.exists():raise FileExistsError(p)
 p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n','utf-8')
ap=argparse.ArgumentParser();ap.add_argument('--source',required=True);a=ap.parse_args()
source=pathlib.Path(a.source);assert source.is_absolute()
oldsource=pathlib.Path(read(BASE/'scheduler-s2-20261105/source-candidate.json')['source_root'])
parent=BASE/'continuation-20261104-01a1a6b3/candidate-b24/candidate-v24.json';seal=read(parent)
validation=read(HERE/'online-validation.json')
assert validation['build_all_exit_code']==validation['go_test_all_exit_code']==validation['structure_exit_code']==0
allowed_prefixes=('internal/config/','internal/routing/','internal/api/','cmd/gateway/')
allowed_docs={'docs/interfaces/config.md','docs/interfaces/routing.md','docs/interfaces/api.md','docs/interfaces/gateway.md','config/config.example.yaml'}
names=subprocess.run(['git','status','--porcelain','-z'],cwd=source,capture_output=True,check=True).stdout.decode('utf-8').split('\0')
changed=[]
for row in names:
 if not row:continue
 name=row[3:]
 if name in seal['source_files'] and sha(source/name)==seal['source_files'][name]:continue
 assert name.startswith(allowed_prefixes) or name in allowed_docs,name
 changed.append(name)
parts=[]
for name in sorted(changed):
 p=source/name
 if name=='internal/routing/scheduler.go':before=(BASE/'scheduler-c64-20261105/source/scheduler-b24.go').read_text('utf-8')
 elif name in seal['source_files']:
  assert sha(oldsource/name)==seal['source_files'][name],name
  before=(oldsource/name).read_text('utf-8')
 else:
  result=subprocess.run(['git','show',seal['source_commit']+':'+name],cwd=source,capture_output=True)
  before=result.stdout.decode('utf-8') if result.returncode==0 else ''
 after=p.read_text('utf-8')
 parts.append(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+name if before else '/dev/null',tofile='b/'+name)))
patch=HERE/'source-dg22-vs-b24.patch';assert not patch.exists();patch.write_text(''.join(parts),'utf-8')
previous=read(BASE/'scheduler-c64-20261105/source-candidate.json')['runtime']
candidate=NATIVE/'gateway-dg22.exe';assert candidate.is_file()
runtime={'control':previous['control'],'mock':previous['mock'],'candidate':{'path':str(candidate),'sha256':sha(candidate)}}
for v in runtime.values():assert sha(v['path'])==v['sha256']
save(NATIVE/'candidate-runtime.json',runtime)
out={'schema':'S1_DG22_online_source_seal_v1','at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'source_root':str(source),'base_commit':seal['source_commit'],'parent_b24_seal_sha256':sha(parent),
 'candidate':'S1-DG22','candidate_source_files':{n:sha(source/n) for n in sorted(changed)},
 'patch':{'path':str(patch),'sha256':sha(patch)},'validation':validation,
 'scope':'S1 routing + one conditional DG22 redirect + necessary M0/M11/M12 observation/lifecycle wiring; Mock/cache/chunks/workload unchanged',
 'control_frozen_B24':runtime['control'],'offline_registration_sha256':sha(HERE/'preregistration.json'),
 'diagnostic_screen_sha256':sha(HERE/'guard-screen.json'),'not_a_S2_reopening':True}
save(NATIVE/'source-candidate.json',out)
save(NATIVE/'native-admission.json',{'root_admitted':True,'online_tests_passed':True,'only_routing_difference':True,
 'source_seal_sha256':sha(NATIVE/'source-candidate.json'),'runtime_sha256':sha(NATIVE/'candidate-runtime.json'),
 'offline_signal_gate':True,'single_candidate':True,'new_arms_authorized':4,'conditional_precharge_seconds':1000,
 'frozen_state_concentration_risk':'685/750 diagnostic run lengths; not a newly introduced rejection gate; online feedback unknown'})
print(json.dumps({'sealed':True,'changed_files':len(changed),'candidate_sha256':runtime['candidate']['sha256']}))
