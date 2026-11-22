"""Build an isolated singleton rejection candidate on the verified profile-wait gateway."""

import json
import os
from pathlib import Path
import subprocess

from build_qdrant_diagnostic import replace_one
from build_qdrant_transport import CACHE, GO_BIN
from build_steady_guard import BASE
from replay import sha256


HERE = Path(__file__).resolve().parent
REFERENCE = HERE / "source-profile-wait8"


def main():
    out = HERE / "source-singleton-rerank"
    out.mkdir()
    prior = REFERENCE / "overlay.json"
    baseline = REFERENCE / "gateway-source-diagnostic.exe"
    receipt = json.loads((REFERENCE / "receipt.json").read_bytes())
    if any(sha256(REFERENCE / name) != value for name, value in receipt["output"].items()):
        raise ValueError("profile-wait artifacts changed")
    replacements = json.loads(prior.read_bytes())["Replace"]
    target = str(CACHE / "semantic.go")
    semantic = Path(replacements[target])
    code = semantic.read_text("utf-8")
    code = replace_one(code, "\tvar speculation *semanticRerankSpeculation\n",
                       "\tskipSingletonRerank := s.opts.SourceCorroboration && !shadow && !s.opts.SuppressAmbiguousWriteback\n"
                       "\tvar speculation *semanticRerankSpeculation\n")
    code = replace_one(code, "\tif allowSpeculation && plan.RerankDocument != nil && !targets.mismatch(*plan.RerankDocument) {",
                       "\tif allowSpeculation && (!skipSingletonRerank || len(plan.CandidateIDs) != 1) &&\n"
                       "\t\tplan.RerankDocument != nil && !targets.mismatch(*plan.RerankDocument) {")
    code = replace_one(code, "\trerankStarted := time.Now()\n",
                       """	// Planning hits and the authoritative vector search have already run.
	// This batch cannot supply two distinct origins, regardless of the scores.
	if skipSingletonRerank && len(candidates) == 1 {
		decisionComplete = true
		s.breaker.succeed()
		s.rejections.add(semanticReasonSourceSingleton)
		name := semanticReasonNames[semanticReasonSourceSingleton]
		if ranking != nil {
			ranking.Mode = "source_singleton_veto"
		}
		if trace != nil {
			trace.Add("candidate_validation", map[string]any{"status": "rejected", "reason": name, "source_upper_bound": 1})
			trace.Add("rerank", map[string]any{"status": "not_executed", "reason": name})
			trace.Add("final", map[string]any{"outcome": "MISS", "reason": name, "scores_measured": false})
		}
		return SemanticLookupResult{Stage1: plan.Reason, Reason: name}
	}
	rerankStarted := time.Now()
""")
    edited = out / "semantic.go"
    edited.write_text(code, encoding="utf-8")
    test = HERE / "semantic_singleton_rerank_test.go"
    replacements[str(CACHE / test.name)] = str(test)
    reference_overlay = out / "reference-test-overlay.json"
    reference_overlay.write_text(json.dumps({"Replace": replacements}), encoding="utf-8")
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps({"Replace": replacements | {target: str(edited)}}), encoding="utf-8")
    scratch = out / "go-tmp"
    scratch.mkdir()
    env = os.environ | dict(GOTOOLCHAIN="go1.27.4", GOOS="windows", GOARCH="amd64", CGO_ENABLED="0",
                            GOCACHE=str(scratch / "cache"), GOTMPDIR=str(scratch), TEMP=str(scratch), TMP=str(scratch))
    subprocess.run([GO_BIN / "gofmt.exe", "-w", test], env=env, check=True)
    go = GO_BIN / "go.exe"
    before = out / "reference-go-test.txt"
    exact = "^TestAuditSingleShortlistSkipsRerank$"
    with before.open("xb") as log:
        control = subprocess.run([go, "test", "-mod=readonly", "-overlay", reference_overlay,
                                  "-run", exact, "-count=1", "-v", "./internal/cache"],
                                 cwd=BASE, env=env, stdout=log, stderr=subprocess.STDOUT)
    control_text = before.read_text("utf-8")
    if (control.returncode == 0 or "single authoritative candidate still called reranker" not in control_text or
            "--- PASS: TestAuditSingleShortlistSkipsRerank/scoring_controls_writeback" not in control_text):
        raise ValueError(f"Reference trial failed outside the intended regression check: {before}")
    after = out / "go-test.txt"
    with after.open("xb") as log:
        subprocess.run([go, "test", "-mod=readonly", "-overlay", overlay, "-count=3", "-v", "-run",
                        "^Test(AuditSingleShortlist|AuditSourceConfirmation|AuditProfileReadWait|SourceCorroborationStoredEvidence|PlanningPoint|Semantic.*AmbiguousWriteback)",
                        "./internal/cache"], cwd=BASE, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    binary = out / "gateway-singleton.exe"
    subprocess.run([go, "build", "-mod=readonly", "-overlay", overlay, "-trimpath", "-o", binary, "./cmd/gateway"],
                   cwd=BASE, env=env, check=True)
    result = {"scope": "skip rerank for a singleton authoritative shortlist in enforced dual-origin lookup",
              "pins": {str(path): sha256(path) for path in (Path(__file__), prior, semantic, baseline, test)},
              "outputs": {path.name: sha256(path) for path in (overlay, reference_overlay, edited, before, after, binary)}}
    (out / "receipt.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out / "receipt.json")


if __name__ == "__main__":
    main()
