"""Stage ticket-bound C32 functional+ABBA using existing verified harnesses."""
import ast,hashlib,json,shutil
from pathlib import Path
M=Path(__file__).resolve().parent;TEAM=M.parent;OLD=M/'round05-observation-E02';T=M/'round06-query-facts-native';RUN=TEAM/'r06-query-facts-native'
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
ticket=read(TEAM/'round06-query-facts-native-ticket.json');assert ticket['state']=='FUNCTIONAL_THEN_ABBA_GRANTED' and Path(ticket['artifact_root'])==T and ticket['wall_cap_seconds']==900
assert not T.exists() and not RUN.exists(),'new single-use artifact/runtime required'
assert shutil.disk_usage(TEAM).free>=5*1728783901+512*2**20
T.mkdir();(T/'bin').mkdir();RUN.mkdir();(RUN/'OWNER.json').write_text(json.dumps(dict(coordinator='01a1d86b-4fd9-7db0-9636-bb30999d9ac5',request='round06-query-facts-native',artifact=str(T),INITIAL_ordinary_only=True),indent=2),encoding='utf-8')
for n in ('base.py','helper.py','owned_native.py','console_control_v5.py','mock_judge.py','sample_resources.py'):shutil.copy2(OLD/n,T/n)
shutil.copytree(OLD/'profile',T/'profile')
for label in ('control','candidate'):
    src=Path(ticket[label+'_binary']);assert sha(src)==ticket[label+'_sha256'];shutil.copy2(src,T/'bin'/('gateway-'+label+'.exe'));assert sha(T/'bin'/('gateway-'+label+'.exe'))==sha(src) and (T/'bin'/('gateway-'+label+'.exe')).stat().st_nlink==1
score=read(M/'int4-b-dg-round04/B.json');score.setdefault('metrics',{}).setdefault('latency_phases',{})['enabled']=False
function=read(OLD/'observation-config.template.json');expected=json.loads(json.dumps(score));expected['metrics']['latency_phases']['enabled']=True;assert function==expected
for n,cfg in [('B.json',score),('functional-config.json',function)]: (T/n).write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf-8')
functional=(OLD/'native_controller.py').read_text('utf-8');functional=functional[functional.index('def functional('):functional.index('def run():')]
functional="import base as c\nimport functional_audit as a\nfrom pathlib import Path\nE=Path(__file__).resolve().parent\ndef save(n,x):a.save(n,x)\n"+functional
ast.parse(functional);(T/'functional_gate.py').write_text(functional,encoding='utf-8')
audit=(OLD/'observation_analysis.py').read_text('utf-8').split('def analyze_sample():')[0].replace("E.parent.parent/'r05-e02'","E.parent.parent/'r06-query-facts-native'").replace("c.read(E/'G0.json')","c.read(E/'functional-config.json')")
ast.parse(audit);(T/'functional_audit.py').write_text(audit,encoding='utf-8')
abba=(M/'int4-b-dg-round04/audit.py').read_text('utf-8').replace("side=name[0];a=T/name/side","side='G';a=T/name/side").replace('variant=side','variant=name[0]')
ast.parse(abba);(T/'audit.py').write_text(abba,encoding='utf-8')
receipt=dict(state='STAGED_FUNCTIONAL_AND_C32_ABBA_ONLY',ticket_sha256=sha(TEAM/'round06-query-facts-native-ticket.json'),runtime=str(RUN),artifact=str(T),parent_functional_harness=str(OLD),ABBA_audit_parent=str(M/'int4-b-dg-round04/audit.py'),functional_observation_ON=True,score_observation_OFF_both=True,loggingOFF=True,ordinary_fresh_banks=5,free_E_bytes=shutil.disk_usage(TEAM).free,binaries={n:dict(path=str(T/'bin'/('gateway-'+n+'.exe')),sha256=sha(T/'bin'/('gateway-'+n+'.exe'))) for n in ('control','candidate')},no_build_test_repeated=True,changes='Own runtime paths/binary references and score config observationOFF; client stays original32, all original primes/inputs/GT and gates',sha256={p.name:sha(p) for p in T.iterdir() if p.is_file()})
(T/'preparation.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(dict(status=receipt['state'],runtime=str(RUN),free_E_bytes=receipt['free_E_bytes'])))
