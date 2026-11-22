import json
from pathlib import Path
import shutil
import sys

root=Path(__file__).resolve().parent
repo=Path(sys.argv[1]).resolve()
files=['internal/cache/semantic.go','internal/cache/semantic_types.go','internal/cache/semantic_dependency_admission.go','internal/cache/semantic_profile_priority.go','internal/config/config.go','cmd/gateway/semantic_dependencies.go','cmd/gateway/semantic_dependencies_test.go','config/config.l3-complete.example.yaml','docs/interfaces/cache.md','docs/interfaces/config.md','docs/interfaces/gateway.md']
dest=root/'v3-before'
dest.mkdir()
for rel in files:
    p=dest/rel
    p.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(repo/rel,p)
bench=root/'local-ab-v3'
bench.mkdir()
src=(root/'local-minute-stress/semantic_local_minute_stress_test.go').read_text(encoding='utf-8')
src=src.replace('const window = 60 * time.Second','const window = 60 * time.Second\n\tembedService, rerankService := make(chan struct{}, 1), make(chan struct{}, 1)')
src=src.replace('var response string','var response string\n\t\tvar service chan struct{}')
src=src.replace('embedCalls.Add(1)','embedCalls.Add(1)\n\t\t\tservice = embedService')
src=src.replace('rerankCalls.Add(1)','rerankCalls.Add(1)\n\t\t\tservice = rerankService')
src=src.replace('320*time.Millisecond','80*time.Millisecond')
src=src.replace('peak(&rpcPeak, rpcActive.Add(1))','select {\n\t\tcase service <- struct{}{}:\n\t\tcase <-r.Context().Done(): return\n\t\t}\n\t\tdefer func(){ <-service }()\n\t\tpeak(&rpcPeak, rpcActive.Add(1))')
src=src.replace('"synthetic_rerank_ms":320','"synthetic_rerank_ms":80, "synthetic_service_parallelism_each":1')
(bench/'semantic_local_minute_stress_test.go').write_text(src,encoding='utf-8')
overlay={str(repo/'internal/cache/semantic_local_minute_stress_test.go'):str(bench/'semantic_local_minute_stress_test.go')}
(bench/'current-overlay.json').write_text(json.dumps({'Replace':overlay}),encoding='utf-8')
legacy=dict(overlay)
legacy[str(repo/'internal/cache/semantic_dependency_admission.go')]=str(root/'core-before/internal/cache/semantic_dependency_admission.go')
(bench/'legacy-overlay.json').write_text(json.dumps({'Replace':legacy}),encoding='utf-8')
print('frozen_files='+str(len(files)))
