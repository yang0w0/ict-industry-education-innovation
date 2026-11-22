import hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def emit(name,obj):
    p=ROOT/name
    with p.open('x',encoding='utf-8',newline='\n') as f: json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
    return {'path':str(p),'sha256':sha(p)}
audit_path=ROOT/'W1-POST-RETURN-AUDIT-01.json'
a=json.loads(audit_path.read_text(encoding='utf-8'))
logs=emit('W1-NATIVE-LOGS-SHA256-01.json',a['native_log_sha256'])
receipt=emit('W1-EXTERNAL-EXEC-RECEIPT-01.json',{
    'owner_thread':'01a1d356-9a61-7e83-856d-6fbbf3f7fe90',
    'run_id':a['run_id'], 'ticket_sha256':'258e657865a3898ae2384b96e4f3db224849abc7f7b959d11ac94258a5a32b06',
    'controller_exec':{'session_id':40908,'terminal_tool_chunk_id':'899498','actual_exit_code':1,'output':''},
    'finalize_exec':{'terminal_tool_chunk_id':'5b25d7','actual_exit_code':0,'state':'RELEASED'},
    'native_go_test_exit_code':1,
    'original_run_all_root_retained_handle_exit_code':a['original_run_all_root']['exit_code'],
    'original_run_all_root_forced':a['original_run_all_root']['forced'],
    'root_exit_distinction':'The controller exited1. The owned original-run-all root was terminated125 by first-native-failure policy after native go test returned1; no claim of normal run-all exit.',
    'post_return_audit':{'path':str(audit_path),'sha256':sha(audit_path)},
    'native_logs_manifest':logs, 'result_sha256':a['result_sha256'], 'window_return_sha256':a['window_return_sha256'],
    'retry_or_new_native_command':False,
})
print(json.dumps({'external_receipt':receipt,'logs_manifest':logs},ensure_ascii=False))
