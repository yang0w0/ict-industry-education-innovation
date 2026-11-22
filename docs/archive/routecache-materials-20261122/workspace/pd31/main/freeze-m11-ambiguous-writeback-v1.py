"""Record only main-owned M11 edits from their verified clean tracked baseline."""
import hashlib
import json
from pathlib import Path
import subprocess
import time
B=Path(__file__).resolve().parents[1]
R=B.parent/'ict-industry-education-innovation-develop'
O=B/'main/m11-ambiguous-writeback-v1'
O.mkdir(exist_ok=False)
sha=lambda data:hashlib.sha256(data).hexdigest()
tracked=['internal/api/server.go','docs/interfaces/api.md']
old={p:subprocess.check_output(['git','show','HEAD:'+p],cwd=R) for p in tracked}
prior=json.loads((B/'main/pdy2-plan.json').read_bytes())['source_hashes'][str(R/'internal/api/server.go')]
assert sha(old[tracked[0]])==prior,'HEAD is not the verified pre-edit M11 source'
forward=subprocess.check_output(['git','diff','--binary','--',*tracked],cwd=R)
reverse=subprocess.check_output(['git','diff','--binary','-R','--',*tracked],cwd=R)
(O/'forward.patch').write_bytes(forward)
(O/'reverse.patch').write_bytes(reverse)
paths=tracked+['internal/api/semantic_writeback_admission_test.go']
receipt=dict(schema='pd31_main_M11_writeback_admission_freeze_v1',created_unix_ns=time.time_ns(),before={p:sha(raw) for p,raw in old.items()},baseline='Both tracked files were clean before main edits; HEAD server bytes match the frozen v6 runner source identity.',after={p:sha((R/p).read_bytes()) for p in paths},new_file='internal/api/semantic_writeback_admission_test.go',forward_sha256=sha(forward),reverse_sha256=sha(reverse),tests_run=False,contract='Pass actual final typed result as a local value to both StoreSemantic paths, including streamCacheCtx. No diagnostics as policy, no shared request state. Four HTTP fixture cases assert real low_margin, complete backend response, exact-cache HIT and queue0/1.')
with (O/'receipt.json').open('x',encoding='utf-8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
print(json.dumps(dict(receipt=str(O/'receipt.json'),sha256=sha((O/'receipt.json').read_bytes()))))
