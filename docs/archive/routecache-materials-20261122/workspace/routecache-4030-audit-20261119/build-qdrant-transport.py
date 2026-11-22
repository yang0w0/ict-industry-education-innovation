"""Build a single Mock instrumented gateway with a frozen query-reuse switch."""

import json
import os
from pathlib import Path
import subprocess

from build_qdrant_diagnostic import replace_one
from build_steady_guard import BASE
from replay import sha256


HERE = Path(__file__).resolve().parent
PRIOR = HERE / "source-profile-wait8" / "overlay.json"
CACHE = BASE / "internal/cache"
GO_BIN = HERE.parent / "tools/go127/bin"


def main():
    out = HERE / "qdrant-transport-probe"
    out.mkdir()
    replacements = json.loads(PRIOR.read_bytes())["Replace"]
    semantic, orchestrator = (Path(replacements[str(CACHE / name)]) for name in ("semantic.go", "orchestrator.go"))
    source = semantic.read_text("utf-8")
    source = replace_one(source, "type qdrantSemanticStore struct {",
                         "type qdrantSemanticStore struct {\n\tqueryReuse bool\n\tqueryTransport qdrantQueryTransportProbe")
    source = replace_one(source, "\treturn &qdrantSemanticStore{opts: opts, timeout: timeout, client: client}",
                         '\treturn &qdrantSemanticStore{opts: opts, timeout: timeout, client: client,\n'
                         '\t\tqueryReuse: os.Getenv("ROUTECACHE_AUDIT_QDRANT_QUERY_REUSE") == "true"}')
    source = replace_one(source, '\treq.Close = method == http.MethodPost && path == "/points/query"',
                         '\tisQuery := method == http.MethodPost && path == "/points/query"\n\treq.Close = isQuery && !s.queryReuse')
    source = replace_one(source, "\tif req.Close {\n\t\treturn doObservedQdrantQuery(client, req, s.opts.MaxResponseBytes, target)",
                         "\tif isQuery {\n\t\treturn s.queryTransport.query(client, req, s.opts.MaxResponseBytes, target)")
    orchestrator_code = replace_one(orchestrator.read_text("utf-8"), "type SemanticStats struct {",
                                    'type SemanticStats struct {\n\tQdrantTransport *qdrantTransportSnapshot `json:"qdrant_query_transport,omitempty"`')
    orchestrator_code = replace_one(orchestrator_code, "\t\tRPC:             s.rpc.snapshot(),",
                                    "\t\tRPC:             s.rpc.snapshot(),\n\t\tQdrantTransport: s.qdrantTransportSnapshot(),")
    helpers = [HERE / "qdrant_query_transport_probe.go", HERE / "qdrant_query_transport_probe_test.go"]
    edits = {out / "semantic.go": source, out / "orchestrator.go": orchestrator_code}
    for path, contents in edits.items():
        path.write_text(contents, encoding="utf-8")
    replacements.update({str(CACHE / path.name): str(path) for path in (*edits, *helpers)})
    scratch = out / "go-tmp"
    scratch.mkdir()
    env = os.environ | dict(GOTOOLCHAIN="go1.27.4", GOOS="windows", GOARCH="amd64", CGO_ENABLED="0",
                            GOCACHE=str(scratch / "cache"), GOTMPDIR=str(scratch), TEMP=str(scratch), TMP=str(scratch))
    subprocess.run([GO_BIN / "gofmt.exe", "-w", *edits, *helpers], env=env, check=True)
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps({"Replace": replacements}), encoding="utf-8")
    flags = ["-mod=readonly", "-overlay", str(overlay)]
    pattern = "^Test(QueryClose|AuditQdrant|AuditSharedQdrant|SemanticQueryBudgetDoesNotOpenDependencyBreaker|SemanticLiveQueryDependencyFailuresStillOpenBreaker)"
    log = out / "go-test.txt"
    with log.open("xb") as dest:
        subprocess.run([GO_BIN / "go.exe", "test", *flags, "-run", pattern, "-count=3", "-v", "./internal/cache"],
                       cwd=BASE, env=env, stdout=dest, stderr=subprocess.STDOUT, check=True)
    gateway = out / "gateway-transport-probe.exe"
    subprocess.run([GO_BIN / "go.exe", "build", *flags, "-trimpath", "-o", gateway, "./cmd/gateway"],
                   cwd=BASE, env=env, check=True)
    receipt = {"scope": "Mock-only connection strategy A/B, default query close, unchanged pool bounds",
               "runtime_switch": "ROUTECACHE_AUDIT_QDRANT_QUERY_REUSE=true",
               "pins": {str(path): sha256(path) for path in (Path(__file__), PRIOR, semantic, orchestrator, *helpers)},
               "outputs": {path.name: sha256(path) for path in (*edits, overlay, log, gateway)}}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(out / "receipt.json")


if __name__ == "__main__":
    main()
