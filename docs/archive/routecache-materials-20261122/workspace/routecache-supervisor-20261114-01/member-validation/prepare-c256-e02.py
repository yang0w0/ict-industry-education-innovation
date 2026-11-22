"""Stage one merged E02 continuation, path/ticket rebind of existing C256 harness."""
import ast,hashlib,json,shutil
from pathlib import Path
M=Path(__file__).resolve().parent;TEAM=M.parent;OLD=M/'int4-c256-user01';T=M/'int4-c256-user01-E02'
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
ticket=read(TEAM/'c256-E02-user-ticket.json');RUNTIME=Path(ticket['runtime_root']);assert ticket['request_id']=='c256-user-01a1d907-E02' and Path(ticket['artifact_root'])==T and RUNTIME.parent==TEAM
assert not T.exists(),'Existing E02 must be inspected, never duplicated'
assert shutil.disk_usage(TEAM).free>=3457567802+512*2**20
if RUNTIME.exists():assert not list(RUNTIME.iterdir()),'Existing nonempty E02 runtime must be inspected'
else:RUNTIME.mkdir()
(RUNTIME/'OWNER.json').write_text(json.dumps(dict(request_id=ticket['request_id'],artifact=str(T),sole_executor='member-validation',canonical_ticket=str(TEAM/'c256-E02-user-ticket.json')),indent=2),encoding='utf-8')
T.mkdir()
for n in ('base.py','helper.py','owned_native.py','console_control_v5.py','mock_judge.py','sample_resources.py','audit.py','B.json','capacity.py'):shutil.copy2(OLD/n,T/n)
shutil.copytree(OLD/'profile',T/'profile')
delta=read(OLD/'adapter-delta.json');delta['runtime_root']=str(RUNTIME);delta['E02_path_rebind_only']=True;(T/'adapter-delta.json').write_text(json.dumps(delta,ensure_ascii=False,indent=2),encoding='utf-8')
script=(OLD/'controller.py').read_text('utf-8')
script=script.replace('import capacity','import capacity\nimport readiness')
script=script.replace("RUNTIME=Path(os.environ['LOCALAPPDATA'])/'Temp/rc-c256-01a1d907'","RUNTIME=TEAM/'r-c256-e02'")
script=script.replace('c256-user-request.json','c256-E02-user-ticket.json').replace("'c256-user-01a1d907'","'c256-user-01a1d907-E02'")
script=script.replace("shutil.disk_usage(RUNTIME).free>8_000_000_000","shutil.disk_usage(RUNTIME).free>=3457567802+512*2**20")
script=script.replace("'bank_on_C'","'bank_on_E02'").replace('Different approved private C runtime','New approved common E-only runtime')
script=script.replace("cfg,xx,yy=prepare();c.setup=setup_monitored;c.close=close_monitored","cfg,xx,yy=prepare();result['preflight']=readiness.run(T,RUNTIME)\n        started=time.monotonic();c.END=started+900\n        c.setup=setup_monitored;c.close=close_monitored")
script=script.replace("request['state']='RUNNING_SINGLE_C256_BATCH'","request['execution_state']='RUNNING_SINGLE_C256_E02_BATCH'")
script=script.replace("request.update(state='CLOSED_'+result['status']","request.update(execution_state='CLOSED_'+result['status']")
old="print(json.dumps(dict(status=result['status'],pairs=result['pairs'],capacities="
new="main=c.read(TEAM/'c256-user-request.json');main['continuation']=dict(request_id=result['request_id'],ticket='c256-E02-user-ticket.json',execution_state='CLOSED_'+result['status'],result=str(T/'c256-result.json'),result_sha256=c.sha(T/'c256-result.json'),all_ports_free=free==c.PORTS);(TEAM/'c256-user-request.json').write_text(json.dumps(main,ensure_ascii=False,indent=2),encoding='utf-8')\n    print(json.dumps(dict(status=result['status'],pairs=result['pairs'],capacities="
assert script.count(old)==1;script=script.replace(old,new)
ast.parse(script);(T/'controller.py').write_text(script,encoding='utf-8')
receipt=dict(state='MERGED_ONE_E02_CONTINUATION_STAGED',request_id=ticket['request_id'],canonical_ticket=str(TEAM/'c256-E02-user-ticket.json'),ticket_sha256=sha(TEAM/'c256-E02-user-ticket.json'),runtime=str(RUNTIME),artifact=str(T),space_receipt=dict(path=str(TEAM/'integration/c256-E-space-recovery.json'),sha256=sha(TEAM/'integration/c256-E-space-recovery.json')),prior_failed_result=dict(path=str(OLD/'c256-result.json'),sha256=sha(OLD/'c256-result.json')),prior_D1_not_reused=True,only_one_empty_Qdrant_preflight=True,controller_parent_sha256=sha(OLD/'controller.py'),controller_new_sha256=sha(T/'controller.py'),same_capacity_observer_sha256=sha(T/'capacity.py'),same_C256_execution_base_sha256=sha(T/'base.py'),request_algorithm_or_Mock_changes=False)
(T/'E02-path-rebind.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(state=receipt['state'],free_E_bytes=shutil.disk_usage(TEAM).free,runtime=str(RUNTIME))))
