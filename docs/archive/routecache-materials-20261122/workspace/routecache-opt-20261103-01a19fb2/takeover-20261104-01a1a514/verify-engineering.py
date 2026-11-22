"""Finite engineering checks, outside performance collection."""
import json
import os
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parent
source = root.parent.parent/'routecache-main-integration-20261102-5c07abf'
env = os.environ.copy()
env.update({'CGO_ENABLED':'0','GOMAXPROCS':'4','MAAS_GATEWAY_PROJECT_ROOT':str(source)})
checks = [('build-all',['go','build','./...']),('test-all',['go','test','./...']),
          ('structure',['go','run','./tools/structurecheck','-root',str(source)])]
results = []
for name, argv in checks:
    with (root/(name+'.log')).open('xb') as out:
        result = subprocess.run(argv,cwd=source,env=env,stdout=out,stderr=subprocess.STDOUT)
    results.append({'check':name,'argv':argv,'exit_code':result.returncode})
    print(json.dumps(results[-1]),flush=True)
with (root/'engineering-checks.json').open('x',encoding='utf-8') as out:
    json.dump({'checks':results,'passed':all(r['exit_code']==0 for r in results)},out,indent=2)
raise SystemExit(0 if all(r['exit_code']==0 for r in results) else 1)
