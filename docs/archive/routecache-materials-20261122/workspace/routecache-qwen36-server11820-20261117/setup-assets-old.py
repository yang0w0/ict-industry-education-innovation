from pathlib import Path
import json,os,subprocess,urllib.request,time,hashlib,tarfile,shutil,traceback,ssl
ROOT=Path(__file__).resolve().parent
STATE={}
def save(**kw):
 STATE.update(kw);STATE['updated_unix']=time.time()
 p=ROOT/'setup-status.json';q=p.with_suffix('.tmp');q.write_text(json.dumps(STATE,indent=2));q.replace(p)
 print(json.dumps(STATE),flush=True)
try:
 e=subprocess.check_output(['bash','-c','source /etc/network_turbo >/dev/null && env'],text=True)
 proxy={k:v for k,v in (line.split('=',1) for line in e.splitlines() if '=' in line) if k.lower() in ('http_proxy','https_proxy','no_proxy')}
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({k[:-6]:v for k,v in proxy.items() if k in ('http_proxy','https_proxy')}),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile='/etc/ssl/certs/ca-certificates.crt')))
 assets=json.loads((ROOT/'resources.lock.json').read_text())['assets']
 (ROOT/'downloads').mkdir(exist_ok=True);(ROOT/'native').mkdir(exist_ok=True);(ROOT/'models').mkdir(exist_ok=True)
 verified=[]
 for a in assets:
  if a.get('optional_ci_only'):continue
  p=ROOT/'downloads'/a['id']
  save(stage='DOWNLOADING_L3',asset=a['id'],verified=verified)
  ok=False
  for attempt in range(3):
   try:
    h=hashlib.sha256();n=0;start=time.monotonic()
    with opener.open(a['url'],timeout=45) as res,p.open('wb') as out:
     while True:
      b=res.read(1024*1024)
      if not b:break
      n+=len(b)
      if n>a['maximum_bytes']:raise RuntimeError('Asset exceeds size bound')
      out.write(b);h.update(b)
      if time.monotonic()-start>600:raise TimeoutError('Asset transfer budget')
    if h.hexdigest()!=a['sha256']:raise RuntimeError('Asset SHA256 mismatch: '+a['id'])
    ok=True;break
   except Exception as ex:
    save(stage='DOWNLOAD_RETRY',asset=a['id'],attempt=attempt+1,error=type(ex).__name__+': '+str(ex)[:180])
    time.sleep(2)
  if not ok:raise RuntimeError('Asset download failed: '+a['id'])
  verified.append({'id':a['id'],'bytes':n,'sha256':h.hexdigest()})
  if a['kind'].endswith('_archive'):
   dest=ROOT/'native'/a['id'];dest.mkdir(exist_ok=True)
   with tarfile.open(p) as t:t.extractall(dest,filter='data')
  else:shutil.copy2(p,ROOT/a['path'])
 save(stage='L3_ASSETS_VERIFIED',verified=verified)
except Exception as ex:
 save(stage='FAILED',error=type(ex).__name__+': '+str(ex));traceback.print_exc();raise
