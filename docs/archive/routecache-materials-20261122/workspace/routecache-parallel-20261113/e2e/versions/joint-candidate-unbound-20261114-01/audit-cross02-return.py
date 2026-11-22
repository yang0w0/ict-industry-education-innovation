"""Read-only post-return evidence audit; a native event gate failure stays FAIL."""
from pathlib import Path
import hashlib,json,sys,traceback
ROOT=Path(__file__).resolve().parent;W=ROOT.with_name('joint-sse-capacity-cross-20261114-02');OUT=W/'runs/cross-01'
sys.path.insert(0,str(W))
from cross_artifact_gate import evaluate
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def inventory(p):return {x.relative_to(p).as_posix():sha(x) for x in p.rglob('*') if x.is_file()}
def emit(name,value):
    p=ROOT/name
    with p.open('x',encoding='utf-8',newline='\n') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
    return {'path':str(p),'sha256':sha(p)}
r=read(OUT/'RESULT.json');ret=read(OUT/'WINDOW-RETURN.json');binary=read(OUT/'TEST-BINARY-RECEIPT.json');exit=read(OUT/'TEST-BINARY-EXIT.json')
assert r['status']=='FAIL' and not r['functional_gate_passed'] and ret['functional_result']=='FAIL'
assert ret['original_actor_exited'] and ret['job_active_processes']==0 and r['runtime']['all_job_processes_terminal']
assert ret['result_sha256']==sha(OUT/'RESULT.json')
assert exit['actual_exit_code']==0 and exit['binary_sha256_after']==binary['binary_sha256']==sha(W/'bin/api-cross.test.exe')
source=inventory(W/'source');assert source==read(W/'FILES-SHA256.json') and len(source)==903
gomap={n:h for n,h in source.items() if n.endswith('.go') or n in ['go.mod','go.sum']};assert gomap==read(W/'GO-SHA256.json') and len(gomap)==519
assert inventory(W/'raw')==read(W/'RAW-SHA256.json') and len(read(W/'PRODUCT-FILES-SHA256.json'))==900
try:artifact_audit=evaluate(OUT/'cases/capacity-ordinary-cross',binary['product_manifest_sha256'],binary['fixture_manifest_sha256'])
except BaseException:artifact_audit={'status':'FAIL_ADDITIONAL_ARTIFACT_GATE','first_error':traceback.format_exc()}
raw=emit('CROSS02-NATIVE-AND-ARTIFACT-SHA256-01.json',{'logs':inventory(OUT/'logs'),'case_artifacts':inventory(OUT/'cases/capacity-ordinary-cross'),
 'binary_buildinfo':{n:sha(OUT/n) for n in ['TEST-BINARY-BUILDINFO.stdout.log','TEST-BINARY-BUILDINFO.stderr.log','TEST-BINARY-RECEIPT.json','TEST-BINARY-EXIT.json','PHASE-CLOCK.json','TARGET-RESULT.json']},'actual_test_binary_sha256':binary['binary_sha256']})
audit=emit('CROSS02-POST-RETURN-AUDIT-01.json',{'status':'FAIL_RETURNED_NATIVE_EVENT_GATE_MISSING','run_id':ret['run_id'],'result_sha256':sha(OUT/'RESULT.json'),'window_return_sha256':sha(OUT/'WINDOW-RETURN.json'),
 'source_product_files':900,'derived_source_files_verified':903,'Go_module_entries_verified':519,'raw_files_verified':8,'actual_binary':binary,'actual_binary_exit':exit,
 'native_Go_root_exit_codes':[{k:x.get(k) for k in ['name','exit_code','forced']} for x in r['runtime']['steps']],
 'native_JSON_target_gate':read(OUT/'TARGET-RESULT.json'),'independent_artifact_only_audit':artifact_audit,'raw_manifest':raw,
 'execution_vs_observation':'The native API test.exe really exited0 and wrote both cases+summary. Native Go JSON contains package start/output/pass only, not the preregistered named Test run/pass events. These events are NOT_OBSERVED, not proof tests did not run. No events are manufactured from artifacts.',
 'qualification':'FAIL; artifact-only audit cannot replace missing preregistered native named events; originalP069 NOT_RUN; no retry',
 'runtime':{k:r['runtime'].get(k) for k in ['actor','first_failure','job_forced_at_any_time','all_job_processes_terminal','cleanup_job_termination_required','unknown_creation_identities','natural_job_settlement','peak']},
 'phase_clock_sha256':sha(OUT/'PHASE-CLOCK.json'),'phase_clock':read(OUT/'PHASE-CLOCK.json'),'root_cause':'UNKNOWN; lost child stdout/Windows stdio inheritance is an inference to investigate, not established product failure'})
external=emit('CROSS02-EXTERNAL-EXEC-RECEIPT-01.json',{'run_id':ret['run_id'],'ticket_sha256':ret['ticket_sha256'],'controller_exec':{'session_id':38125,'terminal_tool_chunk_id':'1ab69f','actual_exit_code':1},
 'external_finalize':{'terminal_tool_chunk_id':'c92553','actual_exit_code':0,'state':'RELEASED'},'result_sha256':sha(OUT/'RESULT.json'),'window_return_sha256':sha(OUT/'WINDOW-RETURN.json'),'audit':audit,'raw_manifest':raw})
print(json.dumps({'audit':audit,'external':external,'raw':raw,'RESULT':sha(OUT/'RESULT.json'),'RETURN':sha(OUT/'WINDOW-RETURN.json'),'artifact_only_status':artifact_audit['status'],'actual_binary_sha256':binary['binary_sha256'],'phase_clock_sha256':sha(OUT/'PHASE-CLOCK.json')},ensure_ascii=False))
