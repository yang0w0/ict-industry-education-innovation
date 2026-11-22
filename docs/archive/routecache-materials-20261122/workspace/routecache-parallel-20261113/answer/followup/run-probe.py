import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import zipfile

root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('--grant-file',type=Path,required=True)
parser.add_argument('--go',default=os.environ.get('MAAS_GATEWAY_GO_BIN','go'))
args=parser.parse_args()
assert args.grant_file.is_file() and args.grant_file.read_text(encoding='utf-8-sig').strip()
run=root/'runs'/time.strftime('%Y%m%d-%H%M%S');run.mkdir(parents=True,exist_ok=False)
source=root/'source'; sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
file_map={p.relative_to(source).as_posix():sha(p) for p in source.rglob('*') if p.is_file()}
baseline=json.loads((root/'BASELINE.json').read_text())
with zipfile.ZipFile(baseline['source_zip']) as z:
 for name in z.namelist():assert sha(source/name)==hashlib.sha256(z.read(name)).hexdigest(),name
go_binary=Path(shutil.which(args.go) or args.go).resolve()
receipt={'source_sha256':file_map,'production_files_match_v7':True,'baseline':baseline,'grant':str(args.grant_file),'grant_sha256':sha(args.grant_file),'go_binary':str(go_binary),'go_binary_sha256':sha(go_binary),'scope':'public development M8 stage attribution; no holdout data/GT/native performance'}
receipt['dependencies']={'worker':'actual production RunSemantic','store':'in-memory semanticStore interface; counted Put and readback, not native Qdrant persistence','models':'localhost constant3/hash32 embedding and fixed-logit rerank; no real BGE','reviewer':'explicit protocol-control HTTP responses; no GT fed to decision path'}
shutil.copyfile(source/'internal/cache/answer_followup_diagnostic_test.go',run/'answer_followup_diagnostic_test.go')
(run/'FROZEN.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
cmd=[shutil.which(args.go) or args.go,'test','./internal/cache','-run','^TestAnswerFollowup','-count=1','-v','-timeout=90s']
window={'state':'OWNED','pid':os.getpid(),'phase':'answer followup development attribution','run':str(run),'started_unix':time.time()}
(root/'performance-window.json').write_text(json.dumps(window,indent=2),encoding='utf-8')
(root.parent/'performance-window.json').write_text(json.dumps(window,indent=2),encoding='utf-8')
terminal=False
try:
 start=time.time()
 with (run/'go-test.log').open('wb') as out: result=subprocess.run(cmd,cwd=source,env=dict(os.environ,GOMAXPROCS='2',GOFLAGS='-p=2'),stdout=out,stderr=subprocess.STDOUT,timeout=150)
 terminal=True
 assert {p.relative_to(source).as_posix():sha(p) for p in source.rglob('*') if p.is_file()}==file_map,'source changed during probe'
 rows=[]
 for line in (run/'go-test.log').read_text(encoding='utf-8',errors='replace').splitlines():
  if 'FOLLOWUP_RESULT ' in line:rows.append(json.loads(line.split('FOLLOWUP_RESULT ',1)[1]))
 (run/'observations.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding='utf-8')
 receipt.update(command=cmd,exit_code=result.returncode,seconds=time.time()-start,rows=len(rows),log_sha256=sha(run/'go-test.log'),observations_sha256=sha(run/'observations.json'))
 (run/'RESULT.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 print(json.dumps({'run':str(run),'exit':result.returncode,'seconds':receipt['seconds'],'rows':len(rows)}))
finally:
 window.update(state='HELD_FOR_REVIEW' if terminal else 'NEEDS_CLEANUP',all_subprocesses_terminal=terminal,phase_ended_unix=time.time())
 (root/'performance-window.json').write_text(json.dumps(window,indent=2),encoding='utf-8')
 (root.parent/'performance-window.json').write_text(json.dumps(window,indent=2),encoding='utf-8')
