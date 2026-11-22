import hashlib,json
from pathlib import Path
import sys
root=Path(__file__).resolve().parent
repo=Path(sys.argv[1]).resolve()
path=root/'semantic_local_minute_stress_test.go'
src=path.read_text(encoding='utf-8')
src=src.replace('opts.CompleteLookup = true','opts.CompleteLookup = true\n\t\tif os.Getenv("ROUTECACHE_SERVICE_LIMITS") == "1" {\n\t\t\topts.Embedding.MaxConcurrentRequests = 1\n\t\t\topts.Reranker.MaxConcurrentRequests = 1\n\t\t}')
src=src.replace('if err == nil {\n\t\t\t\t\terr = s.timedRerankObserved','if err == nil && id%2 == 1 {\n\t\t\t\t\terr = s.timedRerankObserved')
src=src.replace('!row.Embedding.GateWait.Observed || !row.Rerank.GateWait.Observed || row.Embedding.Status != "completed" || row.Rerank.Status != "completed"','!row.Embedding.GateWait.Observed || row.Embedding.Status != "completed" || (row.ID%2 == 1 && (!row.Rerank.GateWait.Observed || row.Rerank.Status != "completed"))')
src=src.replace('rerankCalls.Load() == seq.Load()','rerankCalls.Load() == (seq.Load()+1)/2')
src=src.replace('peakSlots.Load() == capacity','peakSlots.Load() > 0 && peakSlots.Load() <= capacity && len(s.embeddingSem) == 0 && len(s.rerankerSem) == 0')
src=src.replace('"unique_inputs":true','"unique_inputs":true, "mix":"alternating embedding_only / embedding_rerank", "service_limits_enabled":os.Getenv("ROUTECACHE_SERVICE_LIMITS")=="1", "remaining_embedding_slots":len(s.embeddingSem), "remaining_rerank_slots":len(s.rerankerSem)')
path.write_text(src,encoding='utf-8')
base={str(repo/'internal/cache/semantic_local_minute_stress_test.go'):str(path)}
for label,old in [('v1-legacy',root.parent/'core-before/internal/cache/semantic_dependency_admission.go'),('v2-priority',root.parent/'v3-before/internal/cache/semantic_dependency_admission.go'),('v3-service',None)]:
    mapping=dict(base)
    if old: mapping[str(repo/'internal/cache/semantic_dependency_admission.go')]=str(old)
    (root/(label+'-overlay.json')).write_text(json.dumps({'Replace':mapping}),encoding='utf-8')
(root/'frozen-workload.json').write_text(json.dumps({'harness_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'duration_seconds':60,'concurrency':64,'total_model_slots':4,'embedding_ms':40,'rerank_ms':80,'service_parallelism_each':1,'mix':'50% unique embedding-only; 50% unique embedding+rerank; fixed alternating sequence','scope':'M8 module; HTTP model simulators; not gateway TTFT/TPOT'},indent=2),encoding='utf-8')
