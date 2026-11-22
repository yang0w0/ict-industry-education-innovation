"""Add classified Qdrant read errors to an isolated copy of the frozen r3 overlay."""

import argparse
import json
import os
from pathlib import Path
import subprocess

from build_steady_guard import BASE, OVERLAY, REFERENCE
from replay import sha256


HERE = Path(__file__).resolve().parent
CACHE = BASE / "internal/cache"


def replace_one(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Archived Qdrant source differs at {old[:95]!r}")
    return source.replace(old, new)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--dedup-shared-failure", action="store_true",
                        help="Test charging a shared Qdrant failure to the breaker once per actual call")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir()

    replacements = json.loads(OVERLAY.read_bytes())["Replace"]
    source = Path(replacements[str(CACHE / "semantic.go")])
    code = source.read_text(encoding="utf-8")
    method = "func (s *qdrantSemanticStore) doWithClient("
    before, after = code.split(method)
    old = "\tsemanticRecordRPC(ctx, semanticVectorRPCKind(method, path))\n\tresp, err := doSemanticHTTP(client, req)"
    after = replace_one(after, old, "\tsemanticRecordRPC(ctx, semanticVectorRPCKind(method, path))\n"
                                  "\tif req.Close {\n\t\treturn doObservedQdrantQuery(client, req, s.opts.MaxResponseBytes, target)\n\t}\n"
                                  "\tresp, err := doSemanticHTTP(client, req)")
    old = '"error": safeSemanticError(err)})\n\t\t}\n\t\tresult := s.lookupFailure(ctx, err, plan.Reason)'
    start = before.index('trace.Add("qdrant", map[string]any{"status": "failed"')
    before = before[:start] + replace_one(before[start:], old,
                                         '"error": safeSemanticError(err), "query_failure": qdrantQueryFailureFields(err)})'
                                         '\n\t\t}\n\t\tresult := s.lookupFailure(ctx, err, plan.Reason)')
    edited = out / "semantic.go"
    edited.write_text(before + method + after, encoding="utf-8")
    replacements[str(CACHE / edited.name)] = str(edited)

    helpers = [HERE / name for name in ("qdrant_query_diagnostic.go", "qdrant_query_diagnostic_test.go")]
    if args.dedup_shared_failure:
        helpers.append(HERE / "qdrant_breaker_dedup_test.go")
    for path in helpers:
        target = str(CACHE / path.name)
        if target in replacements or Path(target).exists():
            raise ValueError(f"Source already exists for {target}")
        replacements[target] = str(path)
    env = os.environ | dict(GOTOOLCHAIN="go1.27.4", GOOS="windows", GOARCH="amd64", CGO_ENABLED="0")
    if args.dedup_shared_failure:
        reference_overlay = out / "reference-test-overlay.json"
        reference_overlay.write_text(json.dumps({"Replace": replacements}), encoding="utf-8")
        rejected = out / "reference-test.txt"
        with rejected.open("xb") as log:
            control = subprocess.run(["go", "test", "-mod=readonly", "-overlay", str(reference_overlay),
                                      "-run", "^TestAuditSharedQdrantFailureChargesBreakerOnce$", "-count=1",
                                      "-v", "./internal/cache"], cwd=BASE, env=env, stdout=log, stderr=subprocess.STDOUT)
        if control.returncode == 0 or "one physical Qdrant failure opened the breaker with 64 joined callers" not in rejected.read_text("utf-8"):
            raise ValueError(f"Reference did not fail at the expected breaker check: {rejected}")

        query_code = helpers[0].read_text("utf-8")
        query_code = replace_one(query_code, '\t"net/http"\n', '\t"net/http"\n\t"sync/atomic"\n')
        query_code = replace_one(query_code, "type qdrantQueryError struct {",
                                 "type qdrantQueryError struct {\n\tbreakerCounted atomic.Bool")
        query_code += """
func countQdrantQueryFailure(err error) bool {
	var failure *qdrantQueryError
	return !errors.As(err, &failure) || failure.breakerCounted.CompareAndSwap(false, true)
}
"""
        query = out / "qdrant_query_dedup.go"
        query.write_text(query_code, encoding="utf-8")
        subprocess.run(["gofmt", "-w", str(query)], env=env, check=True)
        replacements[str(CACHE / helpers[0].name)] = str(query)
        chosen = out / "semantic_dedup.go"
        chosen.write_text(replace_one(edited.read_text("utf-8"),
                                     "if !budgetExpired {\n\t\ts.breaker.fail",
                                     "if !budgetExpired && countQdrantQueryFailure(err) {\n\t\ts.breaker.fail"),
                          encoding="utf-8")
        replacements[str(CACHE / edited.name)] = str(chosen)
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps({"Replace": replacements}), encoding="utf-8")
    flags = ["-mod=readonly", "-overlay", str(overlay)]
    pattern = "^Test(AuditQdrant|AuditSharedQdrant|SemanticQueryBudgetDoesNotOpenDependencyBreaker|SemanticLiveQueryDependencyFailuresStillOpenBreaker)"
    with (out / "go-test.txt").open("xb") as log:
        subprocess.run(["go", "test", *flags, "-run", pattern, "-count=3", "-v", "./internal/cache"],
                       cwd=BASE, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    gateway = out / "gateway-diagnostic.exe"
    subprocess.run(["go", "build", *flags, "-trimpath", "-o", str(gateway), "./cmd/gateway"],
                   cwd=BASE, env=env, check=True)
    receipt = {"scope": "local diagnostic and coalesced breaker accounting" if args.dedup_shared_failure
                        else "local diagnostic for POST /points/query; unchanged retry and breaker policy",
               "pins": {str(path): sha256(path) for path in (OVERLAY, REFERENCE, source, *helpers)},
               "output": {path.name: sha256(path) for path in (gateway, edited, overlay, out / "go-test.txt")}}
    if args.dedup_shared_failure:
        receipt["output"].update({path.name: sha256(path) for path in (query, chosen, rejected, reference_overlay)})
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(out / "receipt.json")


if __name__ == "__main__":
    main()
