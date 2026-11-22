import hashlib,json,os,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent
repo=Path(sys.argv[1]).resolve()
source=root.parents[1]/'local-ab-v3/semantic_local_minute_stress_test.go'
src=source.read_text(encoding='utf-8')
src=src.replace('"sort"','"sort"\n\t"strconv"')
src=src.replace('const workers, capacity = 64, 4','const workers = 64\n\tcapacity, parseErr := strconv.Atoi(os.Getenv("ROUTECACHE_SHARED_SLOTS"))\n\tif parseErr != nil || (capacity != 4 && capacity != 16) { t.Fatal("ROUTECACHE_SHARED_SLOTS must be 4 or 16") }')
src=src.replace('if os.Getenv("ROUTECACHE_SERVICE_LIMITS") == "1" {\n\t\t\topts.Embedding.MaxConcurrentRequests = 1\n\t\t\topts.Reranker.MaxConcurrentRequests = 1\n\t\t}', 'opts.Embedding.MaxConcurrentRequests = 0\n\t\topts.Reranker.MaxConcurrentRequests = 0')
src=src.replace('"service_limits_enabled":os.Getenv("ROUTECACHE_SERVICE_LIMITS")=="1"','"service_limits_enabled":false')
src=src.replace('opts.Embedding.Timeout, opts.Reranker.Timeout = 2*time.Second, 2*time.Second','opts.Embedding.Timeout, opts.Reranker.Timeout = time.Second, time.Second')
src=src.replace('"model_capacity":capacity,','"model_capacity":capacity, "service_http_timeout_ms":1000,')
src=src.replace('rpcPeak.Load() <= capacity','rpcPeak.Load() <= int64(capacity)').replace('peakSlots.Load() <= capacity','peakSlots.Load() <= int64(capacity)')
stress=root/'semantic_local_pool_stress_test.go'
stress.write_text(src,encoding='utf-8')
virtual=repo/'internal/cache/semantic_local_pool_stress_test.go'
direct=repo/'internal/cache/semantic_local_pool_capacity_test.go'
assert not virtual.exists() and not direct.exists()
overlay={'Replace':{str(virtual):str(stress),str(direct):str(root/'semantic_local_pool_capacity_test.go')}}
(root/'overlay.json').write_text(json.dumps(overlay),encoding='utf-8')
env=os.environ.copy();env.update(CGO_ENABLED='0',GOWORK='off',GOFLAGS='')
source_files={p.relative_to(repo).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((repo/'internal/cache').glob('*.go'))}
cmd=['go','test','-c','-overlay',str(root/'overlay.json'),'-o',str(root/'pool.test.exe'),'./internal/cache']
result=subprocess.run(cmd,cwd=repo,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
(root/'build.log').write_text(result.stdout+result.stderr,encoding='utf-8')
if result.returncode:raise RuntimeError(result.stdout+result.stderr)
unchanged=all(hashlib.sha256((repo/p).read_bytes()).hexdigest()==h for p,h in source_files.items())
assert unchanged
frozen={'scope':'M8 model HTTP workers and scheduler only; no gateway HTTP, Qdrant search, real-model TTFT/TPOT or quality claim',
        'duration_seconds':60,'concurrency':64,'pool_arms':[4,16],'service_parallelism_each':1,'embedding_ms':40,'rerank_ms':80,
        'service_limits':[0,0],'service_http_timeout_ms':1000,'gomaxprocs':4,'mix':'alternating unique embedding-only / embedding+rerank (50/50 by dispatch ID)',
        'harness_sha256':hashlib.sha256(stress.read_bytes()).hexdigest(),'binary_sha256':hashlib.sha256((root/'pool.test.exe').read_bytes()).hexdigest(),
        'source_hashes':source_files,'source_unchanged_during_build':unchanged,'command':cmd}
(root/'frozen-workload.json').write_text(json.dumps(frozen,indent=2),encoding='utf-8')
result=subprocess.run([str(root/'pool.test.exe'),'-test.run=^TestSemanticLocalPoolCapacity','-test.v','-test.timeout=20s'],capture_output=True,text=True,encoding='utf-8',errors='replace')
(root/'capacity-tests.log').write_text(result.stdout+result.stderr,encoding='utf-8')
print(result.stdout+result.stderr)
sys.exit(result.returncode)
