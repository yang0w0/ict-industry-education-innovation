from pathlib import Path
import sys,os,json,csv,hashlib,time,subprocess,shutil,psutil
r=Path(__file__).parent;owner=r/'ownership-mock-body-run-v1.json';receipt=r/'mock-body-run-v1.json';o=json.loads(owner.read_text(encoding='utf-8'));target=Path(o['inner_result']);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();start=time.time_ns();before={};after={};ec=None;err=None;timed=False;res=None;result_sha=None;available=None;free=None;empty_request_ids=0
try:
 available=psutil.virtual_memory().available;free=shutil.disk_usage(r).free
 if receipt.exists() or target.exists():raise RuntimeError('output_exists')
 if available<int(7.5*2**30) or free<34*2**30:raise RuntimeError('resource_precheck_failed')
 before={p:sha(Path(p)) for p in o['read_input_sha256']}
 if before!=o['read_input_sha256']:raise RuntimeError('input_hash_mismatch')
 for p in o['read_input_sha256']:
  if Path(p).name=='requests.csv':
   with Path(p).open(encoding='utf-8-sig',newline='') as f:empty_request_ids+=sum(1 for row in csv.DictReader(f) if not row.get('request_id'))
 if empty_request_ids:raise RuntimeError('empty_request_ids')
 env=os.environ.copy();env.update({'PYTHONIOENCODING':'utf-8','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'});p=subprocess.run([sys.executable,o['inner_script']],env=env,capture_output=True,timeout=o['timeout_seconds']);ec=p.returncode
 if len(p.stdout)>100000 or len(p.stderr)>100000:raise RuntimeError('child_output_limit')
 if ec==0:
  res=json.loads(p.stdout);expected=json.loads(Path(o['inner_owner']).read_text(encoding='utf-8'))['inputs_sha256']
  if res.get('schema')!='offline_mock_content_duplicate_v1' or res.get('input_hashes')!=expected or res.get('script_sha256')!=sha(Path(o['inner_script'])):raise RuntimeError('result_binding_invalid')
except subprocess.TimeoutExpired:timed=True;err='child_timeout'
except Exception as e:err=str(e) if isinstance(e,RuntimeError) and str(e) in {'output_exists','resource_precheck_failed','input_hash_mismatch','empty_request_ids','child_output_limit','result_binding_invalid'} else type(e).__name__
finally:
 try:after={p:sha(Path(p)) for p in o['read_input_sha256']}
 except Exception:err=err or 'post_input_hash_failed'
 complete=err is None and ec==0 and isinstance(res,dict) and before==after==o['read_input_sha256']
 if complete:
  try:
   with target.open('x',encoding='utf-8') as f:json.dump(res,f,ensure_ascii=False,indent=2)
   result_sha=sha(target)
  except Exception:err='result_write_failed';complete=False
 report={'schema':'offline_mock_body_run_v1','started_unix_ns':start,'ended_unix_ns':time.time_ns(),'owner_sha256':sha(owner),'exit_code':ec,'timed_out':timed,'error':err,'completed_analysis':complete,'inputs_before':before,'inputs_after':after,'inputs_unchanged':bool(before) and before==after,'result_sha256':result_sha,'empty_request_ids':empty_request_ids,'available_memory_before':available,'free_disk_before':free,'capture_log_or_source_ledger_read':False,'business_load_seconds':0,'note':'Body is reconstructed under recorded assumptions, not observed stored candidate pairs or semantic truth.'}
 try:
  with receipt.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
 except Exception as e:print(json.dumps({'receipt_write_failed':type(e).__name__}),file=sys.stderr);sys.exit(2)
print(json.dumps({'completed':complete,'exit':ec,'error':err,'inputs_unchanged':report['inputs_unchanged'],'result_sha256':result_sha,'receipt_sha256':sha(receipt)},ensure_ascii=True));sys.exit(0 if complete else 1)
