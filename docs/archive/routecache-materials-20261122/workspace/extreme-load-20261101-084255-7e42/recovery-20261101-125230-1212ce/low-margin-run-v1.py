from pathlib import Path
import sys,json,hashlib,time,subprocess,shutil,psutil
r=Path(__file__).parent;owner=r/'ownership-low-margin-run-v1.json';receipt=r/'low-margin-run-v1.json';o=json.loads(owner.read_text(encoding='utf-8'));target=Path(o['inner_result']);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();start=time.time_ns();before={};after={};ec=None;err=None;timed=False;res=None;out=b'';serr=b'';available=psutil.virtual_memory().available;free=shutil.disk_usage(r).free
try:
 assert not receipt.exists() and not target.exists() and available>=int(7.5*2**30) and free>=34*2**30
 before={p:sha(Path(p)) for p in o['read_input_sha256']};assert before==o['read_input_sha256']
 p=subprocess.run([sys.executable,o['inner_script']],capture_output=True,timeout=o['timeout_seconds']);ec=p.returncode;out=p.stdout;serr=p.stderr
except subprocess.TimeoutExpired as e:timed=True;err='child_timeout';out=e.stdout or b'';serr=e.stderr or b''
except Exception as e:err=type(e).__name__
try: after={p:sha(Path(p)) for p in o['read_input_sha256']}
except Exception as e: err=err or 'post_input_hash_failed'
result_sha=None
if target.exists():
 result_sha=sha(target)
 try: res=json.loads(target.read_text(encoding='utf-8'))
 except Exception: err=err or 'result_invalid_json'
complete=err is None and ec==0 and isinstance(res,dict) and res.get('schema')=='low_margin_scoring_aggregate_v1' and res.get('complete') is True and before==after and before==o['read_input_sha256']
projection=next((Path(p) for p in o['read_input_sha256'] if Path(p).name=='low-formal-o-projection.json'),None);compare=None
if isinstance(res,dict) and res.get('complete') and projection:
 j=json.loads(projection.read_text(encoding='utf-8')); prior=j['decode_accounting']['gateway'];compare={'prior_decoded_lines':prior['lines'],'current_decoded_lines':res.get('decoded_lines'),'decoded_lines_match':prior['lines']==res.get('decoded_lines'),'prior_non_json_lines':j['gateway_non_json_startup_lines'],'current_non_json_lines':res.get('counts',{}).get('non_json_lines',0),'non_json_count_match':j['gateway_non_json_startup_lines']==res.get('counts',{}).get('non_json_lines',0),'decoded_sha_match':prior['sha256']==res.get('decoded_sha256')}
 complete=complete and compare['decoded_lines_match'] and compare['decoded_sha_match']
report={'schema':'low_margin_scoring_run_v1','started_unix_ns':start,'ended_unix_ns':time.time_ns(),'owner_sha256':sha(owner),'exit_code':ec,'timed_out':timed,'error':err,'completed_analysis':complete,'inputs_before':before,'inputs_after':after,'inputs_unchanged':bool(before) and before==after,'result_sha256':result_sha,'inner_complete':res.get('complete') if isinstance(res,dict) else None,'inner_error':res.get('error_code') if isinstance(res,dict) else None,'comparison_to_existing_projection':compare,'stdout_sha256':hashlib.sha256(out).hexdigest(),'stderr_sha256':hashlib.sha256(serr).hexdigest(),'stdout_bytes':len(out),'stderr_bytes':len(serr),'available_memory_before':available,'free_disk_before':free,'native_capture_or_source_ledger_read':False,'business_load_seconds':0,'note':'timeout kill is attempted by subprocess; no repeat on failure; complete means bounded pass/identity, not full join or answer equivalence'}
with receipt.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
print(json.dumps({'completed':complete,'exit':ec,'error':err,'timed_out':timed,'inputs_unchanged':report['inputs_unchanged'],'result_sha256':result_sha,'receipt_sha256':sha(receipt),'compare':compare},ensure_ascii=True));sys.exit(0 if complete else 1)
