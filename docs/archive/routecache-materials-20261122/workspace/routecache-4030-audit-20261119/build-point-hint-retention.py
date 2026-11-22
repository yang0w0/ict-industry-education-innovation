"""Keep locally acknowledged, unchanged point hints across authoritative refreshes."""

import json
import os
from pathlib import Path
import subprocess

from build_qdrant_diagnostic import replace_one
from build_qdrant_transport import CACHE, GO_BIN
from build_steady_guard import BASE
from replay import sha256


HERE = Path(__file__).resolve().parent
PARENT = HERE / "point-refresh-control"


def index_with_retention(source):
    source = replace_one(source, "type semanticIndex struct {", "type semanticIndex struct {\n\tkeepPlanningHints bool")
    source = replace_one(source, "func newSemanticIndex(opts Stage1Options, guardedInteger ...bool) *semanticIndex {\n\treturn &semanticIndex{",
                         "func newSemanticIndex(opts Stage1Options, guardedInteger ...bool) *semanticIndex {\n\treturn &semanticIndex{\n"
                         "\t\tkeepPlanningHints: retainPlanningHints,")
    source = replace_one(source, "\tprevious := make(map[string]indexedEntry, len(x.entries))",
                         "\tvar retentionEpoch uint64\n"
                         "\tif x.keepPlanningHints && x.revision == revision && x.planningRefreshes == 1 && !x.refreshWriteUnknown {\n"
                         "\t\tretentionEpoch = x.planningEpoch\n\t}\n\tprevious := make(map[string]indexedEntry, len(x.entries))")
    source = replace_one(source, "\tnext := newSemanticIndex(x.opts, x.guardedIntegerProof)\n\tfor _, e := range entries {",
                         "\tnext := newSemanticIndex(x.opts, x.guardedIntegerProof)\n\tvar carried []string\n\tnow := time.Now().Unix()\n\tfor _, e := range entries {")
    source = replace_one(source, "\t\t\t// Reusable postings do not establish the origin and answer\n"
                         "\t\t\t// identity of a point observed by a scroll.\n\t\t\tentry.planningSource = nil",
                         "\t\t\tentry.planningSource = entry.planningSource.refreshCopy(e, retentionEpoch, now)\n"
                         "\t\t\tif entry.planningSource != nil {\n\t\t\t\tcarried = append(carried, entry.id)\n\t\t\t}")
    return replace_one(source, "\tx.entries, x.byFence, x.byKey, x.bySlot = next.entries, next.byFence, next.byKey, next.bySlot",
                       "\tx.finishPlanningHintRefresh(next, carried, revision, retentionEpoch, len(entries))\n"
                       "\tx.entries, x.byFence, x.byKey, x.bySlot = next.entries, next.byFence, next.byKey, next.bySlot")


def store_with_receipts(source):
    source = replace_one(source, "type semanticEntry struct {", "type semanticEntry struct {\n\tindexPlanningReceipt string")
    source = replace_one(source, '"slots", "stored_at", "expires_at", "profile_identity_version", "session", "closed_context_free",',
                         '"slots", "stored_at", "expires_at", "profile_identity_version", "session", "closed_context_free", planningReceiptField,')
    old = '\tif completeProof != nil {\n\t\t*completeProof = bytes.Equal(bytes.TrimSpace(out.Status), []byte(`"ok"`)) && out.Result.Points != nil && lastPage\n\t}'
    new = '\tcomplete := bytes.Equal(bytes.TrimSpace(out.Status), []byte(`"ok"`)) && out.Result.Points != nil && lastPage\n' \
          '\tif completeProof != nil {\n\t\t*completeProof = complete\n\t}'
    source = replace_one(source, old, new)
    source = replace_one(source, "\t\te.indexSessionDigest = sha256.Sum256([]byte(e.Session))", "\t\tif complete {\n"
                         "\t\t\tif receipt, ok := p.Payload[planningReceiptField].(string); ok && len(receipt) == sha256.Size*2 {\n"
                         "\t\t\t\te.indexPlanningReceipt = receipt\n\t\t\t}\n\t\t}\n"
                         "\t\te.indexSessionDigest = sha256.Sum256([]byte(e.Session))")
    source = replace_one(source, "type qdrantProfileAcknowledgment struct{ completed bool }",
                         "type qdrantProfileAcknowledgment struct {\n\tcompleted bool\n\tplanningReceipt string\n}")
    anchor = "\tif ack != nil {\n\t\ttarget = ack\n\t}\n\treturn s.do(ctx, http.MethodPut,"
    return replace_one(source, anchor, "\tif ack != nil {\n\t\tif planningPointLookup && e.originProof.valid() &&\n"
                       "\t\t\te.Session == \"\" && e.Evidence == \"\" && len(e.Value) <= 4096 {\n"
                       "\t\t\tack.planningReceipt = planningWriteReceipt(e)\n\t\t\tpayload[planningReceiptField] = ack.planningReceipt\n\t\t}\n"
                       "\t\ttarget = ack\n\t}\n\treturn s.do(ctx, http.MethodPut,")


def main():
    prior = PARENT / "overlay.json"
    receipt = json.loads((PARENT / "receipt.json").read_bytes())
    if any(sha256(PARENT / name) != digest for name, digest in receipt["outputs"].items()):
        raise ValueError("Frozen point refresh artifacts changed")
    replacements = json.loads(prior.read_bytes())["Replace"]
    core, stage1, points, probe = (Path(replacements[str(CACHE / name)]) for name in
                                   ("semantic.go", "semantic_stage1.go", "semantic_planning_points.go", "planning_point_gate_probe.go"))
    point_code = replace_one(points.read_text("utf-8"), "type planningSourceHint struct {", "type planningSourceHint struct {\n\treceipt string")
    point_code = replace_one(point_code, "\treturn &planningSourceHint{\n", "\treturn &planningSourceHint{\n\t\treceipt: ack.planningReceipt,\n")
    probe_code = replace_one(probe.read_text("utf-8"), "type planningPointProbe struct {", "type planningPointProbe struct {\n\trestored atomic.Uint64")
    probe_code = replace_one(probe_code, "\tresult := map[string]uint64{", '\tresult := map[string]uint64{\n\t\t"restored": p.restored.Load(),')
    out = HERE / "point-hint-retention"
    out.mkdir()
    edits = {out / "semantic.go": store_with_receipts(core.read_text("utf-8")), out / stage1.name: index_with_retention(stage1.read_text("utf-8")),
             out / points.name: point_code, out / probe.name: probe_code}
    for path, contents in edits.items():
        path.write_text(contents, encoding="utf-8")
    helpers = [HERE / name for name in ("planning_hint_retention.go", "planning_hint_retention_test.go")]
    replacements.update({str(CACHE / path.name): str(path) for path in (*edits, *helpers)})
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps({"Replace": replacements}), encoding="utf-8")
    tmp = out / "go-tmp"
    tmp.mkdir()
    env = os.environ | dict(GOTOOLCHAIN="go1.27.4", GOOS="windows", GOARCH="amd64", CGO_ENABLED="0",
                            GOCACHE=str(HERE / "qdrant-transport-probe/go-tmp/cache"),
                            GOTMPDIR=str(tmp), TMP=str(tmp), TEMP=str(tmp))
    subprocess.run([GO_BIN / "gofmt.exe", "-w", *edits, *helpers], env=env, check=True)
    flags = ["-mod=readonly", "-overlay", overlay]
    log = out / "go-test.txt"
    with log.open("xb") as stream:
        subprocess.run([GO_BIN / "go.exe", "test", *flags, "-run",
                        "^Test(AuditPlanningHint|AuditPlanningGate|PlanningPoint|AuditSingleShortlist|SourceCorroborationStoredEvidence)",
                        "-count=3", "-v", "./internal/cache"], cwd=BASE, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True)
    exe = out / "gateway-point-hint-retention.exe"
    subprocess.run([GO_BIN / "go.exe", "build", *flags, "-trimpath", "-o", exe, "./cmd/gateway"], cwd=BASE, env=env, check=True)
    evidence = {"scope": "3s refresh with a local acknowledged write fingerprint, unchanged point authorization",
                "pins": {str(p): sha256(p) for p in (Path(__file__), prior, core, stage1, points, probe, *helpers)},
                "outputs": {p.name: sha256(p) for p in (*edits, overlay, log, exe)}}
    (out / "receipt.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out / "receipt.json")


if __name__ == "__main__":
    main()
