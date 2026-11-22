"""Build the observation-only patch against the sealed source and run isolated Go tests."""
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

here=Path(__file__).resolve().parent
src=here.parent/"src"
files=("semantic_observation.go","semantic_speculation.go","semantic.go","semantic_observation_test.go")


def replace_one(code,old,new):
    if code.count(old)!=1: raise ValueError("Unexpected sealed Go source")
    return code.replace(old,new)


def change(name,code):
    if name=="semantic_observation.go":
        line='\tRerankPool   SemanticPoolObservation       `json:"rerank_pool"`'
        return replace_one(code,line,line+'\n\tSpeculativeRerankWorker *SemanticDependencyObservation `json:"speculative_rerank_worker,omitempty"`')
    if name=="semantic_speculation.go":
        code=replace_one(code,"\telapsed time.Duration\n}","\telapsed time.Duration\n\tworkerObservation *SemanticDependencyObservation\n}")
        code=replace_one(code,"\tscores  []semanticRerankMemoScore\n}","\tscores  []semanticRerankMemoScore\n\tworkerObservation *SemanticDependencyObservation\n}")
        code=replace_one(code,'\t\ts.observeStage("rerank", time.Since(started))',
                         '\t\telapsed := time.Since(started)\n\t\ts.observeStage("rerank", elapsed)\n'
                         '\t\tif observation != nil {\n\t\t\tobservation.Caller = SemanticObservedDuration{NS: elapsed.Nanoseconds(), Observed: true}\n\t\t}')
        code=replace_one(code,"scores: scores, err: err, elapsed: time.Since(started)}",
                         "scores: scores, err: err, elapsed: time.Since(started), workerObservation: observation}")
        return replace_one(code,"\t\ts.elapsed = result.elapsed","\t\ts.elapsed = result.elapsed\n\t\ts.workerObservation = result.workerObservation")
    if name=="semantic.go":
        return replace_one(code,'\t\tranking.Mode = "speculative"','\t\tobservation.SpeculativeRerankWorker = speculation.workerObservation\n\t\tranking.Mode = "speculative"')
    line="\tgot := stats.Classes[semanticSlotSpeculation]\n\tif joined.Mode"
    code=replace_one(code,line,"\tworker := speculation.workerObservation\n"
                       "\tif worker == nil || worker.Mode != \"new\" || !worker.Caller.Observed || !worker.GateWait.Observed || !worker.Work.Observed || !worker.RPCCompleted {\n"
                       "\t\tt.Fatalf(\"speculative worker phase missing: %+v\", worker)\n\t}\n"+line)
    bound='\tt.Logf("frozen 4/32/1024/1s range JSON=%dB", len(encoded))'
    return replace_one(code,bound,bound+'\n\tfull.SpeculativeRerankWorker = &phase\n'
                       '\tfull.Embedding, full.Vector = phase, phase\n\tfull.Admission.Wait, full.Admission.Remaining = observed, observed\n'
                       '\tfull.Rerank = SemanticDependencyObservation{Mode: "speculative", Caller: observed, Status: "completed"}\n'
                       '\tencoded, err = json.Marshal(full)\n\tif err != nil || len(encoded) > 1536 {\n'
                       '\t\tt.Fatalf("speculative worker JSON bytes=%d err=%v", len(encoded), err)\n\t}')


def main():
    patch=[]
    versions={}
    with tempfile.TemporaryDirectory() as td, tarfile.open(here.parent/"base.tar") as sealed:
        tmp=Path(td)
        overlay={}
        for name in files:
            rel="internal/cache/"+name
            local=(src/rel).resolve()
            old=sealed.extractfile(rel).read()
            if local.read_bytes()!=old: raise ValueError("Go cache source differs from control")
            versions[rel]=hashlib.sha256(old).hexdigest()
            original=old.decode()
            output=tmp/name
            output.write_bytes(change(name,original).encode())
            # Keep the original Go file's existing formatting outside the edited declarations.
            updated=output.read_bytes().decode()
            patch.extend(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),"a/"+rel,"b/"+rel))
            overlay[str(local)]=str(output.resolve())
        path=tmp/"overlay.json"
        path.write_text(json.dumps({"Replace":overlay}),encoding="utf8")
        cmd=["go","test","-overlay",str(path),"-count=2","-run","TestSemantic(Observation|Speculation|RerankSpeculation)","./internal/cache"]
        run=subprocess.run(cmd,cwd=src,env={**os.environ,"CGO_ENABLED":"0"},capture_output=True,text=True)
        print(run.stdout.strip())
        run.check_returncode()
    diff="".join(patch).encode()
    (here/"observe-speculative-worker.patch").write_bytes(diff)
    (here/"observer-receipt.json").write_text(json.dumps(dict(control_sources=versions,patch_sha256=hashlib.sha256(diff).hexdigest(),
        go_version=subprocess.check_output(["go","version"],text=True).strip(),go_test=run.stdout.strip(),
        test_selector=cmd[cmd.index("-run")+1],count=2),indent=2),encoding="utf8")


if __name__=="__main__":
    main()
