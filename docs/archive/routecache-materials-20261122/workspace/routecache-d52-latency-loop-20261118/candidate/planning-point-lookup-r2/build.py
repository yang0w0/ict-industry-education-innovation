"""Build the default-off exact planning point lookup from the sealed 7ff7 gateway."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "steady-pack/src"
CACHE = BASE / "internal/cache"
PARENT = HERE.parent / "rerank-no-speculation/local-verified"
FLAG = "ROUTECACHE_PLANNING_POINT_LOOKUP"
PARENT_SHA = "7ff7c98d323bb107b73dfb23948d47216349e97497fe37984723bc01b3e96048"
OVERLAY_SHA = "f49788f3c134beb46303cb3ed28005962d0140b39de67fff3d996bb3bc237423"


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def replace(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Frozen source anchor changed: {before.strip().splitlines()[0]}")
    return source.replace(before, after, 1)


def patch_lookup(source):
    source = replace(source, "\tvar refreshScope stage1RefreshScope\n", """	var pointGeneration uint64
	if planningPointLookup && planningOK {
		pointGeneration = s.profileGeneration.Load()
	}
	var refreshScope stage1RefreshScope
""")
    before = """	ctx, cancel := bindSyncBudget(parent, s.opts.lookupQueryBudget())
	defer cancel()
	var speculation *semanticRerankSpeculation
"""
    after = """	ctx, cancel := bindSyncBudget(parent, s.opts.lookupQueryBudget())
	defer cancel()
	if planningPointLookup && planningOK {
		entry, releaseSources, proved := s.tryPlanningPoints(ctx, in, q, plan, pointGeneration, planning, planningOrigin, targets.mismatch)
		if proved {
			if releaseSources != nil {
				defer releaseSources()
			}
			s.breaker.succeed()
			decisionComplete = true
			if observation != nil {
				observation.PlanningPointHit = true
			}
			return s.semanticLookupHit(q, entry, plan.Reason, "verified_planning", 0, 0)
		}
		if pointGeneration != s.profileGeneration.Load() {
			return SemanticLookupResult{Shadow: shadow, Stage1: plan.Reason, Reason: semanticReasonNames[semanticReasonSourceChanged]}
		}
	}
	var speculation *semanticRerankSpeculation
"""
    return replace(source, before, after)


def patch_observation(source):
    marker = "type SemanticObservation struct {\n"
    return replace(source, marker, marker + '\tPlanningPointHit bool `json:"planning_point_hit,omitempty"`\n')


def patch_proof(source):
    before = """	mismatch func(semanticEntry) bool) (semanticEntry, func(), bool) {
	var first semanticEntry
"""
    after = """	mismatch func(semanticEntry) bool) (semanticEntry, func(), bool) {
	return s.selectPlanningSources(ctx, q, candidates, task, proof, mismatch,
		func(first, second semanticEntry) (int, func()) {
			return s.confirmSemanticSources(ctx, in, q, vector, first, second)
		})
}

func (s *semanticCache) selectPlanningSources(ctx context.Context, q semanticEntry, candidates []semanticCandidate,
	task planningTask, proof semanticOriginProof, mismatch func(semanticEntry) bool,
	confirm func(first, second semanticEntry) (int, func())) (semanticEntry, func(), bool) {
	var first semanticEntry
"""
    source = replace(source, before, after)
    return replace(source, "reason, release := s.confirmSemanticSources(ctx, in, q, vector, first, entry)",
                   "reason, release := confirm(first, entry)")


def patch_confirmation(source):
    opening = ("func (s *semanticCache) confirmSemanticSources(ctx context.Context, in SemanticInput, "
               "query semanticEntry, vector []float64, first, second semanticEntry) (int, func()) {\n")
    source = replace(source, opening, opening + """	store, ok := s.store.(semanticNarrower)
	if !ok {
		return semanticReasonSourceChanged, nil
	}
	return s.confirmSemanticSourceRead(ctx, in, query, first, second,
		func(ctx context.Context, query semanticEntry, ids []string) ([]semanticEntry, error) {
			found, err := store.SearchWithin(ctx, query, vector, 2, ids)
			return found.Items, err
		})
}

func (s *semanticCache) confirmSemanticSourceRead(ctx context.Context, in SemanticInput, query, first, second semanticEntry,
	read func(context.Context, semanticEntry, []string) ([]semanticEntry, error)) (int, func()) {
""")
    source = replace(source, """	store, ok := s.store.(semanticNarrower)
	if !ok {
		return semanticReasonSourceChanged, release
	}
""", "")
    source = replace(source, "found, err := store.SearchWithin(ctx, query, vector, 2, []string{first.ID, second.ID})",
                     "items, err := read(ctx, query, []string{first.ID, second.ID})")
    source = replace(source, "len(found.Items) != 2", "len(items) != 2")
    return replace(source, "range found.Items", "range items")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    base_overlay = PARENT / "overlay.json"
    if digest(base_overlay) != OVERLAY_SHA or digest(PARENT / "gateway-rerank-no-speculation") != PARENT_SHA:
        raise ValueError("The sealed 7ff7c98d gateway or overlay changed")

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    manifest = json.loads(base_overlay.read_bytes())
    replacements = manifest["Replace"]
    source_hashes = {}
    for name, patch in (("semantic.go", patch_lookup), ("semantic_observation.go", patch_observation),
                        ("semantic_planning_proof.go", patch_proof),
                        ("semantic_corroboration.go", patch_confirmation)):
        key = str(CACHE / name)
        source = Path(replacements.get(key, key))
        target = out / name
        target.write_text(patch(source.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
        replacements[key] = str(target)
        source_hashes[name] = digest(target)
    for name in ("semantic_planning_points.go", "semantic_planning_points_test.go"):
        replacements[str(CACHE / name)] = str(HERE / name)
        source_hashes[name] = digest(HERE / name)
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps(manifest, ensure_ascii=True, indent=2), encoding="utf-8")

    host = {**os.environ, "GOTOOLCHAIN": "go1.27.4", "GOPROXY": "off"}
    for key in ("GOOS", "GOARCH", "CGO_ENABLED"):
        host.pop(key, None)
    for mode in ("0", "1"):
        with (out / f"test-{mode}.log").open("wb") as log:
            subprocess.run(["go", "test", "-mod=readonly", "-overlay", str(overlay), "-count=1", "-v", "-run",
                            "^Test(PlanningPointLookup|VerifiedPlanningLookup|PlanningDeferPreservesFallbackBudgetAndNonPlanningSpeculation|SourceCorroboration|SemanticObservationBoundedJSONAndMissing)",
                            "./internal/cache"], cwd=BASE, env={**host, FLAG: mode, "ROUTECACHE_PLANNING_DEFER_RERANK": "1"},
                           stdout=log, stderr=subprocess.STDOUT, check=True)
    binary = out / "gateway-planning-point-lookup"
    subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-overlay", str(overlay), "-o", str(binary),
                    "./cmd/gateway"], cwd=BASE,
                   env={**host, "GOOS": "linux", "GOARCH": "amd64", "CGO_ENABLED": "0"}, check=True)
    receipt = dict(parent_sha256=PARENT_SHA, candidate_sha256=digest(binary), flag=FLAG, default="0",
                   sources_sha256=source_hashes, overlay_sha256=digest(overlay))
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
