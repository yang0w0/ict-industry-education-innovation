import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

root = Path(__file__).resolve().parent
repo = Path(sys.argv[1]).resolve()
stamp = time.strftime('%Y%m%d-%H%M%S')
out = root / stamp
out.mkdir()
harness = root / 'semantic_local_minute_stress_test.go'
virtual = repo / 'internal/cache/semantic_local_minute_stress_test.go'
if virtual.exists():
    raise RuntimeError('refusing to overlay an existing source file')
overlay = out / 'overlay.json'
overlay.write_text(json.dumps({'Replace': {str(virtual): str(harness)}}), encoding='utf-8')
files = sorted((repo / 'internal/cache').glob('*.go')) + [repo / 'go.mod', repo / 'go.sum']
hashes = lambda: {p.relative_to(repo).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
before = hashes()
published = json.loads((root.parent / 'core-build-receipt.json').read_text(encoding='utf-8'))['source_files']
drift = [p for p, h in before.items() if p in published and h != published[p]]
env = os.environ.copy()
env['ROUTECACHE_LOCAL_STRESS_OUT'] = str(out)
env['CGO_ENABLED'] = '0'
env['GOWORK'] = 'off'
env['GOFLAGS'] = ''
cmd = ['go', 'test', '-overlay', str(overlay), './internal/cache', '-run', '^TestSemantic(LocalMinuteStress|CompleteDependencyPriorityAndEmbeddingProgress|CompleteDependencyCancellationPreservesOtherOwner)$', '-count=1', '-timeout=100s', '-v']
receipt = {'command':cmd, 'source_hashes_before':before, 'candidate_source_drift':drift, 'harness_sha256':hashlib.sha256(harness.read_bytes()).hexdigest(), 'scope':'local synthetic dependency scheduler stress only', 'server_accessed':False}
(out / 'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print('OUTPUT_DIR=' + str(out), flush=True)
with (out / 'go-test.log').open('w', encoding='utf-8') as log:
    proc = subprocess.Popen(cmd, cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    for line in proc.stdout:
        log.write(line)
        log.flush()
        if 'elapsed=' in line or line.startswith(('=== RUN','--- PASS','--- FAIL','ok ', 'FAIL')):
            print(line.rstrip(), flush=True)
    code = proc.wait()
receipt.update(exit_code=code, source_unchanged=hashes()==before)
(out / 'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
if (out / 'summary.json').exists():
    print((out / 'summary.json').read_text(encoding='utf-8'),flush=True)
else:
    print((out / 'go-test.log').read_text(encoding='utf-8')[-5000:],flush=True)
sys.exit(code)
