"""Independent post-exit read-only audit. No new native execution."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parent;W=ROOT.with_name('joint-public-w1r2-20261114-02');OUT=W/'runs/public-run-all-01'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def inventory(p):return {x.relative_to(p).as_posix():sha(x) for x in p.rglob('*') if x.is_file()}
def emit(name,value):
    p=ROOT/name
    with p.open('x',encoding='utf-8',newline='\n') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
    return {'path':str(p),'sha256':sha(p)}
r=read(OUT/'RESULT.json');ret=read(OUT/'WINDOW-RETURN.json');runtime=r['runtime']
assert r['status']=='PASS' and r['functional_gate_passed'] and all(r[n] for n in ['source_unchanged','SDK_unchanged','ports_free'])
assert ret['functional_result']=='PASS' and ret['original_actor_exited'] and ret['job_active_processes']==0
assert ret['result_sha256']==sha(OUT/'RESULT.json') and runtime['all_job_processes_terminal']
assert not runtime['job_forced_at_any_time'] and not runtime['cleanup_job_termination_required']
assert all(x['exit_code']==0 and not x['forced'] for x in runtime['steps'])
assert r['original_run_all_invocations']==1 and r['suites']['passed'] and r['SDK']['passed'] and r['SDK']['pass']==13 and len(r['signals'])==4
assert r['command_clock']['full_go']==1 and r['command_clock']['full_vet']==1
target=r['target'];assert target['state']=='PASS' and target['root_count']==4 and target['leaf_count']==6 and len(target['events'])==7
phases=read(OUT/'PHASE-CLOCK.json')['phases'];assert len(phases)==10
assert all(x['state']=='COMPLETED' and x['callback_joined'] for x in phases)
source=inventory(W/'source');sdk=inventory(W/'runtime/sdk')
assert source==read(W/'FILES-SHA256.json') and len(source)==900
gomap={n:h for n,h in source.items() if n.endswith('.go') or n in ['go.mod','go.sum']}
assert gomap==read(W/'GO-SHA256.json') and len(gomap)==516
assert sdk==read(W/'SDK-FILES-SHA256.json') and len(sdk)==1357
logs=emit('W1R2-NATIVE-LOGS-SHA256-01.json',inventory(OUT/'logs'))
audit=emit('W1R2-POST-RETURN-AUDIT-01.json',{'state':'PASS_RETURNED','run_id':ret['run_id'],'result_sha256':sha(OUT/'RESULT.json'),'window_return_sha256':sha(OUT/'WINDOW-RETURN.json'),
 'source_files_verified':900,'Go_module_entries_verified':516,'SDK_files_verified':1357,'binaries_fresh_native_build':r['binaries'],'native_logs_manifest':logs,
 'target_roots':4,'target_leaves':6,'target_test_events':7,'original_suites':r['suites'],'SDK':r['SDK'],'signal_count':4,'signal_receipts':r['signals'],
 'command_clock':r['command_clock'],'phase_clock_sha256':sha(OUT/'PHASE-CLOCK.json'),'phase_clock':phases,
 'target_result_sha256':sha(OUT/'TARGET-RESULT.json'),'native_clock_sha256':sha(OUT/'NATIVE-CLOCK.jsonl'),
 'retained_root_count':len(runtime['steps']),'all_retained_roots_actual_exit0':True,'job_forced_at_any_time':False,'job_active_processes':0,
 'natural_job_settlement':runtime['natural_job_settlement'],'unknown_creation_identities':runtime['unknown_creation_identities'],'sampled_peak':runtime['peak'],
 'runtime_actor':runtime['actor'],'functional_scope':'revision02 product-only fixed-Mock original public qualification; no overlay/cross/handler or real-model qualification',
 'actual_CGO1_race':'NOT_RUN','formal_performance':'NOT_RUN','Redis':'NOT_VALIDATED','prior_W1_FAIL_preserved':True})
external=emit('W1R2-EXTERNAL-EXEC-RECEIPT-01.json',{'run_id':ret['run_id'],'controller_exec':{'session_id':20484,'terminal_tool_chunk_id':'98281b','actual_exit_code':0},
 'external_finalize':{'terminal_tool_chunk_id':'a62158','actual_exit_code':0,'state':'RELEASED'},'audit':audit,'logs_manifest':logs,'ticket_sha256':ret['ticket_sha256'],
 'result_sha256':sha(OUT/'RESULT.json'),'window_return_sha256':sha(OUT/'WINDOW-RETURN.json')})
print(json.dumps({'audit':audit,'external':external,'logs':logs,'RESULT':sha(OUT/'RESULT.json'),'WINDOW_RETURN':sha(OUT/'WINDOW-RETURN.json'),'roots':len(runtime['steps']),'unknown_creation_identities':runtime['unknown_creation_identities'],'binaries':r['binaries'],'phase_clock_sha256':sha(OUT/'PHASE-CLOCK.json')},ensure_ascii=False))
