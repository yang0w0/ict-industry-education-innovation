"""Build the frozen singleton gateway with read-only point eligibility diagnostics."""

import json
import os
from pathlib import Path
import subprocess

from build_qdrant_diagnostic import replace_one
from build_qdrant_transport import CACHE, GO_BIN
from build_steady_guard import BASE
from replay import sha256


HERE = Path(__file__).resolve().parent
PARENT = HERE / "mock-singleton-reuse-ab-build"


def instrument(code):
    before, refresh = code.split("func (x *semanticIndex) beginPlanningRefresh()")
    refresh_head, tail = refresh.split("type planningPointPair struct")
    put_exits = (
        ("if err != nil || !ack.completed || ctx.Err() != nil {", "pointHintUncertainWrite"),
        ("!entry.originProof.valid() || entry.ID != semanticID(entry) {", "pointHintEntryIneligible"),
        ("if int64(len(entry.Value)) > limit {", "pointHintAnswerTooLarge"),
        ("if !ok || origin != entry.originProof {", "pointHintTaskOrOriginMismatch"),
        ("if hex.EncodeToString(prompt[:]) != origin.Prompt {", "pointHintPromptMismatch"),
        ("if !ok || !task.validAnswer(answer.text) {", "pointHintInvalidAnswer"),
    )
    for anchor, counter in put_exits:
        before = replace_one(before, anchor, anchor + f"\n\t\ts.index.pointProbe.hints[{counter}].Add(1)")
    before = replace_one(before, "\treturn &planningSourceHint{", "\ts.index.pointProbe.hints[pointHintCreated].Add(1)\n\treturn &planningSourceHint{")
    refresh_head = replace_one(refresh_head, "\tx.planningRefreshes++", "\tx.planningRefreshes++\n\tx.pointProbe.refreshStarted.Add(1)")
    refresh_head = replace_one(refresh_head, "\t\tx.planningRefreshes--", "\t\tx.planningRefreshes--\n\t\tx.pointProbe.refreshEnded.Add(1)")
    pair_end = tail.index("func (x *semanticIndex) planningPointIDs(")
    pair, tail = tail[:pair_end], tail[pair_end:]
    pair = replace_one(pair, "origin semanticOriginProof) planningPointPair {", "origin semanticOriginProof, observations ...*planningGateProbe) planningPointPair {\n\tvar probe *planningGateProbe\n\tif len(observations) > 0 {\n\t\tprobe = observations[0]\n\t}")
    pair = replace_one(pair, "if len(plan.CandidateIDs) < 2 || len(plan.CandidateIDs) > len(qualified) || !x.mu.TryRLock() {",
                       "if len(plan.CandidateIDs) < 2 || len(plan.CandidateIDs) > len(qualified) {\n"
                       "\t\tprobe.reject(\"candidate_count_outside_pair_bounds\")\n\t\treturn planningPointPair{}\n\t}\n"
                       "\tif !x.mu.TryRLock() {\n\t\tprobe.reject(\"pair_index_lock_busy\")")
    pair = replace_one(pair, "if !x.planningSnapshotCurrent(plan.planningRevision, now) {", "if !x.planningSnapshotCurrent(plan.planningRevision, now) {\n\t\tprobe.snapshotRejected(x, plan.planningRevision, now)")
    pair = replace_one(pair, "\t\thint := item.planningSource\n", "\t\thint := item.planningSource\n\t\tif probe != nil {\n\t\t\tprobe.checked++\n\t\t}\n")
    pair = replace_one(pair, "hint.storedAt > now.Unix() || hint.expiresAt <= now.Unix() {\n\t\t\tcontinue\n\t\t}",
                       """hint.storedAt > now.Unix() || hint.expiresAt <= now.Unix() {
			if probe != nil {
				switch {
				case hint == nil:
					probe.missing++
				case hint.epoch != x.planningEpoch:
					probe.retired++
				default:
					probe.invalid++
				}
			}
			continue
		}
		if probe != nil {
			probe.valid++
		}""")
    pair = replace_one(pair, "\t\tn++\n\t}\n\treturn planningPointPair{}", "\t\tn++\n\t}\n\tif n < 2 {\n\t\tprobe.reject(\"fewer_than_two_eligible_hints\")\n\t} else {\n\t\tprobe.reject(\"hints_lack_independence\")\n\t}\n\treturn planningPointPair{}")
    pair = replace_one(pair, "pair planningPointPair) bool {", "pair planningPointPair, observations ...*planningGateProbe) bool {\n\tvar probe *planningGateProbe\n\tif len(observations) > 0 {\n\t\tprobe = observations[0]\n\t}")
    pair = replace_one(pair, "if !s.profileGate.TryRLock() {\n\t\treturn false", "if !s.profileGate.TryRLock() {\n\t\tprobe.reject(\"profile_write_lock_busy\")\n\t\treturn false")
    pair = replace_one(pair, "if !x.mu.TryRLock() {\n\t\treturn false", "if !x.mu.TryRLock() {\n\t\tprobe.reject(\"confirmation_index_lock_busy\")\n\t\treturn false")
    pair = replace_one(pair, "\treturn x.planningSnapshotCurrent(plan.planningRevision, now) &&\n\t\tx.planningEpoch == pair.epoch && pair.expiresAt > now.Unix()",
                       "\tif !x.planningSnapshotCurrent(plan.planningRevision, now) {\n\t\tprobe.snapshotRejected(x, plan.planningRevision, now)\n\t\treturn false\n\t}\n"
                       "\tif x.planningEpoch != pair.epoch || pair.expiresAt <= now.Unix() {\n\t\tprobe.reject(\"pair_expired_or_retired\")\n\t\treturn false\n\t}\n\treturn true")

    split = tail.index("func (s *semanticCache) tryPlanningPoints(")
    reads, trial = tail[:split], tail[split:]
    trial = replace_one(trial, "mismatch func(semanticEntry) bool) (semanticEntry, func(), bool) {",
                        "mismatch func(semanticEntry) bool) (semanticEntry, func(), bool) {\n\tvar probe *planningGateProbe\n"
                        "\tif query.diagnostic != nil {\n\t\tprobe = &planningGateProbe{}\n\t\tdefer probe.record(query.diagnostic, time.Now(), len(plan.CandidateIDs))\n\t}")
    for anchor, reason in (
        ("if !ok || plan.Verdict != stage1Candidates || generation != s.profileGeneration.Load() || in.reuseFinalFence == nil {", "lookup_preconditions_failed"),
        ("if len(plan.CandidateIDs) > DefaultStage1Options().PostingFanout {", "candidate_fanout_exceeded"),
        ("if len(ids) < 2 {", "fewer_than_two_point_ids"),
    ):
        trial = replace_one(trial, anchor, anchor + f'\n\t\tprobe.reject("{reason}")')
    trial = replace_one(trial, "\t\tif err != nil {\n\t\t\treturn semanticEntry{}, nil, false", "\t\tif err != nil {\n\t\t\tprobe.reject(\"point_slot_rejected\")\n\t\t\treturn semanticEntry{}, nil, false")
    trial = replace_one(trial, "s.index.planningPair(query, plan, task, proof)", "s.index.planningPair(query, plan, task, proof, probe)")
    trial = replace_one(trial, "if ctx.Err() != nil || generation != s.profileGeneration.Load() || !s.planningPairCurrent(plan, pair) {",
                        "if ctx.Err() != nil || generation != s.profileGeneration.Load() {\n\t\tprobe.reject(\"point_context_or_generation_changed\")\n"
                        "\t\treturn semanticEntry{}, nil, false\n\t}\n\tif !s.planningPairCurrent(plan, pair, probe) {")
    trial = replace_one(trial, "\tentries, err := store.readPlanningPoints(ctx, query, ids)\n\tif err != nil || len(entries) < 2 {",
                        "\tif probe != nil {\n\t\tprobe.pointIDs, probe.initialReadInvoked = len(ids), true\n\t}\n"
                        "\tentries, err := store.readPlanningPoints(ctx, query, ids)\n\tif probe != nil {\n\t\tprobe.returned = len(entries)\n\t}\n"
                        "\tif err != nil || len(entries) < 2 {\n\t\tprobe.reject(\"initial_point_read_failed_or_short\")")
    trial = replace_one(trial, "store.readPlanningPoints)\n\t\t\tnow := time.Now()", "func(ctx context.Context, query semanticEntry, ids []string) ([]semanticEntry, error) {\n"
                        "\t\t\t\tif probe != nil {\n\t\t\t\t\tprobe.finalReads++\n\t\t\t\t}\n\t\t\t\treturn store.readPlanningPoints(ctx, query, ids)\n\t\t\t})\n\t\t\tnow := time.Now()")
    trial = replace_one(trial, "\treturn entry, release, proved", "\tif proved {\n\t\tprobe.reject(\"point_hit\")\n\t} else {\n\t\tprobe.reject(\"point_proof_failed\")\n\t}\n\treturn entry, release, proved")
    return before + "func (x *semanticIndex) beginPlanningRefresh()" + refresh_head + "type planningPointPair struct" + pair + reads + trial


def main():
    out = HERE / "point-gate-probe"
    out.mkdir()
    prior = PARENT / "overlay.json"
    receipt = json.loads((PARENT / "receipt.json").read_bytes())
    if any(sha256(PARENT / name) != digest for name, digest in receipt["outputs"].items()):
        raise ValueError("Frozen singleton artifacts changed")
    replacements = json.loads(prior.read_bytes())["Replace"]
    points, stage1, orch = (Path(replacements[str(CACHE / name)]) for name in
                            ("semantic_planning_points.go", "semantic_stage1.go", "orchestrator.go"))
    index = replace_one(stage1.read_text("utf-8"), "type semanticIndex struct {", "type semanticIndex struct {\n\tpointProbe planningPointProbe")
    index = replace_one(index, "\t\tentry.planningSource = hint\n\t}", "\t\tentry.planningSource = hint\n\t\tx.pointProbe.installed.Add(1)\n"
                        "\t} else if hint != nil {\n\t\tx.pointProbe.blockedByWarm.Add(1)\n\t}")
    stats = replace_one(orch.read_text("utf-8"), "type SemanticStats struct {", 'type SemanticStats struct {\n\tPointProbe map[string]uint64 `json:"planning_point_probe,omitempty"`')
    stats = replace_one(stats, "\t\tQdrantTransport: s.qdrantTransportSnapshot(),", "\t\tQdrantTransport: s.qdrantTransportSnapshot(),\n\t\tPointProbe: s.index.planningPointProbeSnapshot(),")
    edits = {out / points.name: instrument(points.read_text("utf-8")), out / stage1.name: index, out / orch.name: stats}
    for path, content in edits.items():
        path.write_text(content, encoding="utf-8")
    sources = [HERE / name for name in ("planning_point_gate_probe.go", "planning_point_gate_probe_test.go")]
    replacements.update({str(CACHE / path.name): str(path) for path in (*edits, *sources)})
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps({"Replace": replacements}), encoding="utf-8")
    tmp = out / "go-tmp"
    tmp.mkdir()
    go_cache = HERE / "qdrant-transport-probe/go-tmp/cache"
    env = os.environ | dict(GOTOOLCHAIN="go1.27.4", GOOS="windows", GOARCH="amd64", CGO_ENABLED="0",
                            GOCACHE=str(go_cache), GOTMPDIR=str(tmp), TMP=str(tmp), TEMP=str(tmp))
    subprocess.run([GO_BIN / "gofmt.exe", "-w", *edits, *sources], env=env, check=True)
    test = out / "go-test.txt"
    flags = ["-mod=readonly", "-overlay", overlay]
    with test.open("xb") as log:
        subprocess.run([GO_BIN / "go.exe", "test", *flags, "-run", "^Test(AuditPlanningGate|PlanningPoint|AuditSingleShortlist)",
                        "-count=3", "-v", "./internal/cache"], cwd=BASE, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    exe = out / "gateway-point-probe.exe"
    subprocess.run([GO_BIN / "go.exe", "build", *flags, "-trimpath", "-o", exe, "./cmd/gateway"], cwd=BASE, env=env, check=True)
    result = {"scope": "local diagnostics on the frozen singleton gateway",
              "pins": {str(path): sha256(path) for path in (Path(__file__), prior, points, stage1, orch, *sources)},
              "outputs": {path.name: sha256(path) for path in (*edits, overlay, test, exe)}}
    (out / "receipt.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out / "receipt.json")


if __name__ == "__main__":
    main()
