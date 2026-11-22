"""Run serial 60s module comparisons against a checkout with the V3 patch."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent
repo=Path(sys.argv[1]).resolve()
harness=root/'semantic_local_minute_stress_test.go'
frozen=json.loads((root/'frozen-workload.json').read_text(encoding='utf-8'))
if hashlib.sha256(harness.read_bytes()).hexdigest()!=frozen['harness_sha256']:
    raise RuntimeError('workload changed')
env=os.environ.copy();env.update(CGO_ENABLED='0',GOWORK='off',GOFLAGS='')
virtual=repo/'internal/cache/semantic_local_minute_stress_test.go'
if virtual.exists():raise RuntimeError('refusing to mask an existing test')
for label in ['v1-legacy','v2-priority','v3-service']:
    mapping={str(virtual):str(harness)}
    if label!='v3-service':mapping[str(repo/'internal/cache/semantic_dependency_admission.go')]=str(root/(label+'-admission.go'))
    overlay=root/(label+'-overlay.json')
    overlay.write_text(json.dumps({'Replace':mapping}),encoding='utf-8')
    subprocess.run(['go','test','-c','-overlay',str(overlay),'-o',str(root/(label+'.test.exe')),'./internal/cache'],cwd=repo,env=env,check=True)
for label in ['v1-legacy','v2-priority','v3-service']:
    subprocess.run([sys.executable,str(root/'run_executable.py'),label],env=env,check=True)
subprocess.run([sys.executable,str(root/'analyze_comparison.py')],env=env,check=True)
