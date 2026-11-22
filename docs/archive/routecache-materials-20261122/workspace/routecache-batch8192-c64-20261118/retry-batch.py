import json,pathlib,subprocess,sys,time
import psutil
R=pathlib.Path(__file__).resolve().parent
for p in psutil.process_iter(['cmdline']):
 if p.info['cmdline']==[sys.executable,str(R/'after_batch.py')]:p.terminate()
deadline=time.monotonic()+1000
while time.monotonic()<deadline:
 status=json.loads((R/'batch-status.json').read_text())
 if status.get('stage')=='ROLLED_BACK' and status.get('restored_batch')==4096:
  time.sleep(2);break
 if status.get('stage')=='ROLLBACK_FAILED':raise RuntimeError(status)
 time.sleep(3)
else:raise TimeoutError('Original rollback not finished')
(R/'first-startup-error.json').write_text(json.dumps(status,indent=2))
subprocess.run([sys.executable,str(R/'set_batch.py'),'8192'],check=True)
subprocess.run([sys.executable,str(R/'prepare_c64.py')],check=True)
