from pathlib import Path
import sys,json,hashlib,time,subprocess,shutil,psutil
r=Path(__file__).parent;owner=r/'ownership-low-margin-run-v2.json';receipt=r/'low-margin-run-v2.json';o=json.loads(owner.read_text(encoding='utf-8'));target=Path(o['inner_result']);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();start=time.time_ns();before={};after={};ec=None;err=None;timed=False;res=None;result_sha=None;compare=None;available=None;free=None
try:
 available=psutil.virtual_memory().available;free=shutil.disk_usage(r).free
 if receipt.exists() or target.exists():raise RuntimeError('output_exists')
 if available<int(7.5*2**30) or free<34*2**30:raise RuntimeError('resource_precheck_failed')
 before={p:sha(Path(p)) for p in o['read_input_sha256']}
 if before!=o['read_input_sha256']:raise RuntimeError('input_hash_mismatch')
 p=subprocess.run([sys.executable,o['inner_script']],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=o['timeout_seconds']);ec=p.returncode
 if target.exists():
  result_sha=sha(target);res=json.loads(target.read_text(encoding='utf-8'))
 if isinstance(res,dict) and res.get('complete'):
  projection=next(Path(p) for p in o['read_input_sha256'] if Path(p).name=='low-formal-o-projection.json');j=json.loads(projection.read_text(encoding='utf-8'));prior=j['decode_accounting']['gateway'];counts=res.get('counts',{})
  compare={'prior_decoded_lines':prior['lines'],'current_decoded_lines':res.get('decoded_lines'),'decoded_lines_match':prior['lines']==res.get('decoded_lines'),'prior_non_json_lines':j['gateway_non_json_startup_lines'],'current_non_json_lines':counts.get('non_json_lines',0),'non_json_count_match':j['gateway_non_json_startup_lines']==counts.get('non_json_lines',0),'decoded_sha_match':prior['sha256']==res.get('decoded_sha256')}
except subprocess.TimeoutExpired:timed=True;err='child_timeout'
except Exception as e:err=str(e) if isinstance(e,RuntimeError) and str(e) in {'output_exists','resource_precheck_failed','input_hash_mismatch'} else type(e).__name__
finally:
 try:after={p:sha(Path(p)) for p in o['read_input_sha256']}
 except Exception:err=err or 'post_input_hash_failed'
 if target.exists() and result_sha is None:
  try:result_sha=sha(target)
  except Exception:err=err or 'partial_result_hash_failed'
 complete=err is None and ec==0 and isinstance(res,dict) and res.get('schema')=='low_margin_scoring_aggregate_v1' and res.get('complete') is True and before==after==o['read_input_sha256'] and isinstance(compare,dict) and all(compare.get(k) is True for k in ['decoded_lines_match','non_json_count_match','decoded_sha_match'])
 report={'schema':'low_margin_scoring_run_v2','started_unix_ns':start,'ended_unix_ns':time.time_ns(),'owner_sha256':sha(owner),'exit_code':ec,'timed_out':timed,'error':err,'completed_analysis':complete,'inputs_before':before,'inputs_after':after,'inputs_unchanged':bool(before) and before==after,'result_sha256':result_sha,'inner_complete':res.get('complete') if isinstance(res,dict) else None,'inner_error':res.get('error_code') if isinstance(res,dict) else None,'comparison_to_existing_projection':compare,'child_stdout_stderr':'discarded; inner result contains only safe aggregate/limited error code','available_memory_before':available,'free_disk_before':free,'native_capture_or_source_ledger_read':False,'business_load_seconds':0,'note':'child timeout triggers kill attempt; no retry; complete is a bounded pass and source identity, not full joins or answer equivalence'}
 try:
  with receipt.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
 except Exception as e:
  print(json.dumps({'receipt_write_failed':type(e).__name__}),file=sys.stderr);sys.exit(2)
print(json.dumps({'completed':complete,'exit':ec,'error':err,'timed_out':timed,'inputs_unchanged':report['inputs_unchanged'],'result_sha256':result_sha,'receipt_sha256':sha(receipt),'compare':compare},ensure_ascii=True));sys.exit(0 if complete else 1)
