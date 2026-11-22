import json,pathlib,subprocess,sys,time
R=pathlib.Path(__file__).resolve().parent
deadline=time.monotonic()+2000
while time.monotonic()<deadline:
 p=R/'batch-status.json'
 status=json.loads(p.read_text()) if p.exists() else {}
 if status.get('stage')=='READY' and status.get('target_batch')==8192:
  subprocess.run([sys.executable,str(R/'prepare_c64.py')],check=True);break
 if status.get('stage') in ('ROLLED_BACK','ROLLBACK_FAILED'):raise RuntimeError(status)
 time.sleep(5)
else:raise TimeoutError('Batch change did not complete')
