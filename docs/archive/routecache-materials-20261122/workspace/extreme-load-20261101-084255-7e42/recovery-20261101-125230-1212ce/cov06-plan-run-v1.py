from pathlib import Path
import sys,os,json,hashlib,time,subprocess,shutil,psutil
r=Path(__file__).parent;owner=r/'ownership-cov06-plan-run-v1.json';receipt=r/'cov06-plan-run-v1.json';o=json.loads(owner.read_text(encoding='utf-8'));target=Path(o['inner_result']);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();start=time.time_ns();before={};after={};ec=None;err=None;timed=False;res=None;result_sha=None;available=None;free=None
try:
 available=psutil.virtual_memory().available;free=shutil.disk_usage(r).free
 if receipt.exists() or target.exists():raise RuntimeError('output_exists')
 if available<int(7.5*2**30) or free<34*2**30:raise RuntimeError('resource_precheck_failed')
 before={p:sha(Path(p)) for p in o['read_input_sha256']}
 if before!=o['read_input_sha256']:raise RuntimeError('input_hash_mismatch')
 env=os.environ.copy();env.update({'PYTHONIOENCODING':'utf-8','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'});p=subprocess.run([sys.executable,o['inner_script']],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=o['timeout_seconds']);ec=p.returncode
 if target.exists():result_sha=sha(target);res=json.loads(target.read_text(encoding='utf-8'))
except subprocess.TimeoutExpired:timed=True;err='child_timeout'
except Exception as e:err=str(e) if isinstance(e,RuntimeError) and str(e) in {'output_exists','resource_precheck_failed','input_hash_mismatch'} else type(e).__name__
finally:
 try:after={p:sha(Path(p)) for p in o['read_input_sha256']}
 except Exception:err=err or 'post_input_hash_failed'
 if target.exists() and result_sha is None:
  try:result_sha=sha(target)
  except Exception:err=err or 'partial_result_hash_failed'
 complete=err is None and ec==0 and isinstance(res,dict) and res.get('schema')=='offline_cov06_actual_make_plan_fixture_v1' and res.get('snapshot_before')==res.get('snapshot_after') and before==after==o['read_input_sha256']
 report={'schema':'cov06_plan_fixture_run_v1','started_unix_ns':start,'ended_unix_ns':time.time_ns(),'owner_sha256':sha(owner),'exit_code':ec,'timed_out':timed,'error':err,'completed_analysis':complete,'inputs_before':before,'inputs_after':after,'inputs_unchanged':bool(before) and before==after,'result_sha256':result_sha,'available_memory_before':available,'free_disk_before':free,'real_plan_or_approval':False,'sha_mock_scope':'synthetic growth paths and in-memory saved plan path','business_load_seconds':0}
 try:
  with receipt.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
 except Exception as e:print(json.dumps({'receipt_write_failed':type(e).__name__}),file=sys.stderr);sys.exit(2)
print(json.dumps({'completed':complete,'exit':ec,'error':err,'inputs_unchanged':report['inputs_unchanged'],'result_sha256':result_sha,'receipt_sha256':sha(receipt)},ensure_ascii=True));sys.exit(0 if complete else 1)
