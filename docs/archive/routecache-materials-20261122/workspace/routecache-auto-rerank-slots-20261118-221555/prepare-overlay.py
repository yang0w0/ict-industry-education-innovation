
import hashlib
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
root = Path(sys.argv[2])
base = root / "steady-pack/src"
parent = root / "planning-point-lookup-r2/local-verified/overlay.json"
files = out / "source"
overlay = json.loads(parent.read_text(encoding="utf-8"))


def replace_one(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new)


def patch(name, replacements):
    target = base / "internal/cache" / name
    source = Path(overlay["Replace"].get(str(target), str(target)))
    content = source.read_text(encoding="utf-8")
    for old, new in replacements:
        content = replace_one(content, old, new)
    updated = files / name
    updated.write_text(content, encoding="utf-8", newline="\n")
    overlay["Replace"][str(target)] = str(updated)


patch("semantic.go",[
    ("sem                     chan struct{}\n", "sem                     chan struct{}\n\trerankSlots             *semanticRerankSlots\n"),
    ("if opts.CompleteLookup {\n\t\ts.initCompleteWorkflows()\n\t}",
     "if opts.CompleteLookup {\n\t\ts.initCompleteWorkflows()\n\t\tif opts.VectorStore.Driver == \"qdrant\" {\n\t\t\ts.rerankSlots = newSemanticRerankSlots(opts.Reranker, cap(s.sem))\n\t\t}\n\t}"),
    ("candidates, observation, pool, s.dependencyAdmission())",
     "candidates, observation, pool,\n\t\ts.rerankCandidateAdmission(len(candidates), false, s.dependencyAdmission()))"),
    ("_ = s.rerankMemo.prime(rankCtx, s.opts, semanticRerankQuery(base.Question), []semanticCandidate{{entry: e}})",
     "_ = s.rerankMemo.prime(rankCtx, s.opts, semanticRerankQuery(base.Question), []semanticCandidate{{entry: e}},\n\t\t\ts.rerankCandidateAdmission(1, true, nil))"),
])
patch("semantic_speculation.go",[
    ("candidates, observation, s.speculativeDependencyAdmission())",
     "candidates, observation,\n\t\t\ts.rerankCandidateAdmission(len(candidates), true, s.speculativeDependencyAdmission()))")
])
patch("semantic_rerank_memo.go",[
    ("candidates []semanticCandidate) error {\n\tif opts.CanonicalRerankOrder",
     "candidates []semanticCandidate, admission ...semanticDependencyAdmission) error {\n\tif opts.CanonicalRerankOrder"),
    ("m.prime(ctx, opts, query, ordered)", "m.prime(ctx, opts, query, ordered, admission...)"),
    ("semanticRerankMemoKey(opts.Reranker, query, candidates), generation)",
     "semanticRerankMemoKey(opts.Reranker, query, candidates), generation, admission...)"),
])
for name in ("semantic_rerank_slots.go","semantic_rerank_slots_test.go"):
    overlay["Replace"][str(base/"internal/cache"/name)] = str(files/name)
(out/"overlay.json").write_text(json.dumps(overlay,indent=2)+"\n",encoding="utf-8")
(out/"parent-overlay-sha256.txt").write_text(hashlib.sha256(parent.read_bytes()).hexdigest()+"\n",encoding="utf-8")
