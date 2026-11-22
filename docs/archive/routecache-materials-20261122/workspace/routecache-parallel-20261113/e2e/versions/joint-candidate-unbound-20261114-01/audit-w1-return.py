"""Post-exit read-only W1 audit; no native commands or source changes."""
import hashlib, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent
W1 = ROOT.parent/'joint-public-w1-20261114-01'
OUT = W1/'runs/public-run-all-01'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def inventory(p): return {str(x.relative_to(p)).replace('\\','/'):sha(x) for x in p.rglob('*') if x.is_file()}
r = read(OUT/'RESULT.json'); ret = read(OUT/'WINDOW-RETURN.json')
assert r['status']=='FAIL' and ret['functional_result']=='FAIL'
assert ret['result_sha256']==sha(OUT/'RESULT.json')
assert ret['original_actor_exited'] and ret['job_active_processes']==0
assert r['runtime']['all_job_processes_terminal']
source = inventory(W1/'source'); sdk = inventory(W1/'runtime/sdk')
assert source==read(W1/'FILES-SHA256.json') and len(source)==900
gomap={n:h for n,h in source.items() if n.endswith('.go') or n in ['go.mod','go.sum']}
assert gomap==read(W1/'GO-SHA256.json') and len(gomap)==516
assert sdk==read(W1/'SDK-FILES-SHA256.json') and len(sdk)==1357
logs=inventory(OUT/'logs')
audit={
    'state':'FAIL_RETURNED_NO_RETRY', 'run_id':ret['run_id'],
    'external_controller_exec_exit_code':1, 'external_finalize_exit_code':0,
    'result_sha256':sha(OUT/'RESULT.json'), 'window_return_sha256':sha(OUT/'WINDOW-RETURN.json'),
    'source_members_verified':900, 'Go_module_members_verified':516, 'SDK_members_verified':1357,
    'native_log_sha256':logs,
    'first_native_failure':read(OUT/'FIRST-NATIVE-FAILURE.json'),
    'native_clock_sha256':sha(OUT/'NATIVE-CLOCK.jsonl'),
    'first_native_failure_sha256':sha(OUT/'FIRST-NATIVE-FAILURE.json'),
    'original_run_all_root':next(x for x in r['runtime']['steps'] if x['name']=='original-run-all'),
    'runtime_first_failure':r['runtime']['first_failure'],
    'owned_Job_forced_at_any_time':r['runtime']['job_forced_at_any_time'],
    'unknown_creation_identities':r['runtime']['unknown_creation_identities'],
    'functional_failure':'TestAmplificationGuardRequiresBothConditions/并发越拐点但尾延迟正常: InAmpGuard=true; tail=22.750ms base=10ms threshold=0.85, inflight=8 knee=6',
    'later_public_suites_SDK13_signals4':'NOT_RUN_STOPPED_AT_FIRST_TRUE_FAILURE',
    'later_W2_W3_W4_W5_dispatch':'STOPPED_PENDING_LEADER_REVIEW',
    'actual_CGO1_race':'NOT_RUN', 'failure_cause':'UNKNOWN_NO_RETRY_OR_SOURCE_EDIT',
    'formal_performance':'NOT_RUN', 'Redis':'NOT_VALIDATED',
}
p=ROOT/'W1-POST-RETURN-AUDIT-01.json'
with p.open('x',encoding='utf-8',newline='\n') as f: json.dump(audit,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'audit':str(p),'sha256':sha(p),'native_log_files':len(logs),'source':900,'Go_module':516,'SDK':1357,'result':audit['result_sha256'],'return':audit['window_return_sha256']},ensure_ascii=False))
