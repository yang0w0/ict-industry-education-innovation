"""Build the private verified planning lookup candidate from frozen b216."""

from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "corroboration-query-close"
BASE = HERE.parent / "steady-pack" / "src"
ARCHIVE = HERE.parents[2] / "routecache-joint4030-local-20261118" / "inputs"
BASELINE_SHA = "b2161d2b7c437c69413eb4da6df449ba38d502662971b6c2859beedc1e5ecea8"
SOURCE_SHA = "124eba096235d0119388edfc5f8dcaef93ee259936d2de7566a60effa95b2805"


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Unexpected b216 source around {before[:85]!r}")
    return source.replace(before, after, 1)


def patch_lookup(source):
    source = once(source, "\ttargets := semanticTargetMemo{query: q}\n",
                  """\ttargets := semanticTargetMemo{query: q}
\tvar planning planningTask
\tvar planningOrigin semanticOriginProof
\tplanningOK := false
\tif s.opts.SourceCorroboration && !shadow && q.Session == "" && q.Evidence == "" {
\t\tplanning, planningOrigin, planningOK = planningQuery(in, planningPolicyDigest)
\t}
""")
    source = once(source, "\tfullCandidates := candidates\n", """\tif planningOK {
\t\tentry, releaseSources, proved := s.provenPlanningSource(ctx, in, q, v, candidates, planning, planningOrigin, targets.mismatch)
\t\tif proved {
\t\t\tif releaseSources != nil {
\t\t\t\tdefer releaseSources()
\t\t\t}
\t\t\ts.breaker.succeed()
\t\t\tdecisionComplete = true
\t\t\treturn s.semanticLookupHit(q, entry, plan.Reason, "verified_planning", 0, 0)
\t\t}
\t}
\tfullCandidates := candidates
""")
    begin = source.index("\ts.hits.Add(1)\n\t// 记下这次回放")
    endpoint = source.index("\n}\n", begin)
    return source[:begin] + """\treturn s.semanticLookupHit(q, best.entry, plan.Reason, "accepted", best.score, margin)
}

func (s *semanticCache) semanticLookupHit(q, entry semanticEntry, stage, reason string, score, margin float64) SemanticLookupResult {
\ts.hits.Add(1)
\ts.rememberReplay(q, entry.Value)
\tif trace := q.diagnostic; trace != nil {
\t\trecordSemanticSourceSelected(trace, q, entry)
\t\ttrace.Add("final", map[string]any{"outcome": "HIT", "reason": reason, "profile_id": entry.ID})
\t}
\treturn SemanticLookupResult{
\t\tsourceID: entry.ID, Hit: true, Layer: "L3", Score: score, Margin: margin, Stage1: stage, Reason: reason,
\t\tEntry: &Entry{Value: append([]byte(nil), entry.Value...), ContentType: entry.ContentType, StoredAt: entry.StoredAt, ExpiresAt: entry.ExpiresAt},
\t}""" + source[endpoint:]


def main():
    parent_binary = PARENT / "gateway-corroboration-query-close"
    parent_source = PARENT / ".build" / "semantic.go"
    if digest(parent_binary) != BASELINE_SHA or digest(parent_source) != SOURCE_SHA:
        raise ValueError("Frozen b216 binary or source differs")
    manifest = json.loads((PARENT / ".build" / "candidate.json").read_text("utf-8"))
    replacement = manifest["Replace"]
    work = HERE / ".build"
    work.mkdir(exist_ok=True)
    changed = work / "semantic.go"
    changed.write_text(patch_lookup(parent_source.read_text("utf-8")), encoding="utf-8", newline="\n")
    replacement[str(BASE / "internal/cache/semantic.go")] = str(changed)
    for name in ("semantic_planning_proof.go", "semantic_planning_proof_test.go"):
        replacement[str(BASE / "internal/cache" / name)] = str(HERE / name)
    overlay = work / "candidate.json"
    overlay.write_text(json.dumps(manifest, ensure_ascii=True, indent=2), encoding="utf-8")
    with (HERE / "tests.log").open("wb") as log:
        subprocess.run(["go", "test", "-mod=readonly", "-overlay", str(overlay), "-count=1", "-v",
                        "-run", "^Test(VerifiedPlanning|SourceCorroboration|QueryClose)", "./internal/cache"],
                       cwd=BASE, env=dict(os.environ, ROUTECACHE_PLANNING_ARCHIVE=str(ARCHIVE)),
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    binary = HERE / "gateway-verified-planning"
    subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-overlay", str(overlay),
                    "-o", str(binary), "./cmd/gateway"], cwd=BASE,
                   env=dict(os.environ, GOOS="linux", GOARCH="amd64", CGO_ENABLED="0"), check=True)
    receipt = {
        "parent_sha256": BASELINE_SHA,
        "candidate_sha256": digest(binary),
        "files_sha256": {name: digest(HERE / name) for name in
                         ("build.py", "semantic_planning_proof.go", "semantic_planning_proof_test.go", "tests.log")},
        "real_effect": "UNMEASURED",
    }
    (HERE / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
