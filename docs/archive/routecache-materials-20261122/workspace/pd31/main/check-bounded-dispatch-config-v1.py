import ast,copy,difflib,hashlib,json,subprocess,sys,time
from pathlib import Path
import yaml
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop';D=B/'main/routing-queue-candidate-v1'
sys.path.insert(0,str(R/'tests/l3-acceptance'))
from perf_day_stack import merged
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
read=lambda p:json.loads(Path(p).read_bytes())
idn=read(B/'main/gateway-admission-identity.json');assert all(sha(p)==h for p,h in idn['go_sources_sha256'].items());assert sha(idn['path'])==idn['sha256']
c=read(B/'main/candidate-bounded-dispatch-v1.json');old=read(B/'main/candidate-ambiguous-writeback-v1.json');assert c['cache']==old['cache'] and set(c)==set(old)|{'routing'}
pol=B/'c/series-bounded-dispatch-supplement-v11.json';j=read(pol);assert j['candidate_overlay_sha256']==sha(B/'main/candidate-bounded-dispatch-v1.json') and j['routing_override']==c['routing'] and j['gateway_binary_sha256']==idn['sha256']
assert c['routing']=={'max_concurrency_per_instance':16,'queue':{'enabled':True}}
ast.parse((B/'main/register-native-batch.py').read_bytes())
original=yaml.safe_load((B.parent/'pdh2/run/native-stack/business.yaml').read_text(encoding='utf8'));cfg=merged(original,{'routing':c['routing']});assert cfg['cache']==original['cache']
original_other=copy.deepcopy(original);configured_other=copy.deepcopy(cfg);original_other.pop('routing');configured_other.pop('routing');assert original_other==configured_other
fixture=B/'temp/go-env/bounded-dispatch-config-176';fixture.mkdir();cp=fixture/'candidate.yaml';cp.write_text(yaml.safe_dump(cfg,allow_unicode=True,sort_keys=False),encoding='utf8')
rows=[]
for label,cmd in [('config-check',[idn['path'],'-config',str(cp),'-check-config']),('registrar-help',[sys.executable,'-X','utf8','-B',str(B/'main/register-native-batch.py'),'--help']),('structure',[str(B/'bin/structurecheck-preserved.exe'),'-root',str(R)]),('diff',['git','diff','--check'])]:
 with (fixture/(label+'.log')).open('xb') as log:
  proc=subprocess.Popen(cmd,cwd=R,stdout=log,stderr=subprocess.STDOUT);rc=proc.wait(timeout=30)
 rows.append(dict(label=label,command=cmd,pid=proc.pid,exit_code=rc,original_instance_exited=proc.poll() is not None,forced=False))
 if rc:break
passed=len(rows)==4 and all(x['exit_code']==0 for x in rows);before=(D/'register-native-batch.py.before').read_text(encoding='utf8');after=(B/'main/register-native-batch.py').read_text(encoding='utf8')
with (D/'reverse.patch').open('x',encoding='utf8') as f:f.write(''.join(difflib.unified_diff(after.splitlines(True),before.splitlines(True),fromfile='register-native-batch.py',tofile='register-native-batch.py')))
receipt=dict(passed=passed,commands=rows,config_fixture=dict(path=str(cp),sha256=sha(cp),source_actual_v8_config=str(B.parent/'pdh2/run/native-stack/business.yaml')),unchanged_Go_source_count=len(idn['go_sources_sha256']),binary_sha256=idn['sha256'],candidate_sha256=sha(B/'main/candidate-bounded-dispatch-v1.json'),routing_policy_sha256=sha(pol),registrar_sha256=sha(B/'main/register-native-batch.py'),missing_policy_rejection=read(D/'missing-supplement-receipt.json'),business_chat_actual=0,HTTP_actual=0,real_services_actual=0,queue_defaults='Omitted queue numeric fields retain original M0/M7 resolution; no queue capacities/wait/retry/redispatch/token/aging override.',Go_rebuild='not_run_no_Go_changes_exact353_source_identity',github_CI='not_run',created_unix_ns=time.time_ns())
with (D/'validation-v1.json').open('x',encoding='utf8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
print(json.dumps(dict(passed=passed,source_count=receipt['unchanged_Go_source_count'])));sys.exit(0 if passed else 1)
