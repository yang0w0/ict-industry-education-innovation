"""Allow the initial point read to overlap writeback in an isolated A/B build."""

import json
import os
from pathlib import Path
import subprocess

from build_qdrant_diagnostic import replace_one
from build_qdrant_transport import CACHE, GO_BIN
from build_steady_guard import BASE
from replay import sha256


HERE = Path(__file__).resolve().parent
PARENT = HERE / "point-hint-retention"


def initial_read(source):
    anchor = 'var planningPointLookup = os.Getenv("ROUTECACHE_PLANNING_POINT_LOOKUP") == "1"'
    source = replace_one(source, anchor, anchor + '\nvar planningPointReadDuringWrite = os.Getenv("ROUTECACHE_AUDIT_POINT_READ_DURING_WRITE") == "true"')
    old = '''	// A concurrent profile write is not a reason to wait on a shortcut.
	if !s.profileGate.TryRLock() {
		probe.reject("profile_write_lock_busy")
		return false
	}
	defer s.profileGate.RUnlock()'''
    new = '''	if s.profileGate.TryRLock() {
		defer s.profileGate.RUnlock()
	} else {
		if probe != nil {
			probe.firstProfileLockBusy = true
		}
		if !planningPointReadDuringWrite {
			probe.reject("profile_write_lock_busy")
			return false
		}
		// The lock is released before the first HTTP read even on the
		// usual path. The second read still holds the publication gate.
	}'''
    source = replace_one(source, old, new)
    source = replace_one(source, "\tif probe != nil {\n\t\tprobe.pointIDs, probe.initialReadInvoked = len(ids), true\n\t}",
                         "\tvar firstReadStarted time.Time\n\tif probe != nil {\n\t\tfirstReadStarted = time.Now()\n"
                         "\t\tprobe.pointIDs, probe.initialReadInvoked = len(ids), true\n\t}")
    return replace_one(source, "\t\tprobe.returned = len(entries)", "\t\tprobe.returned = len(entries)\n"
                       "\t\tprobe.firstReadMS = float64(time.Since(firstReadStarted).Microseconds()) / 1000")


def test_cases(source):
    source = replace_one(source, '"net/http/httptest"\n', '"net/http/httptest"\n\t"strings"\n')
    anchor = "\tt.Cleanup(func() { planningPolicyDigest, planningPointLookup = oldPolicy, oldMode })"
    source = replace_one(source, anchor, "\toldOverlap := planningPointReadDuringWrite\n"
                         "\tt.Cleanup(func() {\n\t\tplanningPolicyDigest, planningPointLookup, planningPointReadDuringWrite = oldPolicy, oldMode, oldOverlap\n\t})")
    source = replace_one(source, '\t\t{"deadline_fallback", 1, 1, true},', '''		{"deadline_fallback", 1, 1, true},
		{"pending_writer_control", 0, 0, false},
		{"pending_writer_overlap_unchanged", 2, 0, true},
		{"pending_writer_overlap_overwrite", 2, 0, false},
		{"pending_writer_overlap_no_release", 1, 0, false},''')
    anchor = '\t\t\tplanningPointLookup = test.name != "disabled"'
    source = replace_one(source, anchor, anchor + '''
			pendingWriter := strings.HasPrefix(test.name, "pending_writer_")
			planningPointReadDuringWrite = pendingWriter && test.name != "pending_writer_control"
			var writeHeld atomic.Bool
			var firstReadWithWriter atomic.Bool''')
    source = replace_one(source, "\t\t\tvar owner atomic.Pointer[Orchestrator]", "\t\t\tvar owner atomic.Pointer[Orchestrator]\n"
                         "\t\t\treleaseWriter := func() {\n\t\t\t\tif writeHeld.CompareAndSwap(true, false) {\n"
                         "\t\t\t\t\towner.Load().semantic.unlockProfileGate()\n\t\t\t\t}\n\t\t\t}")
    anchor = '\t\t\t\t_ = json.NewEncoder(w).Encode(map[string]any{"status": status, "result": points})'
    source = replace_one(source, anchor, anchor + '''
				if pendingWriter && read == 1 {
					firstReadWithWriter.Store(writeHeld.Load())
					if test.name == "pending_writer_overlap_overwrite" {
						point := fixture.points[body.IDs[0]]
						point.Payload = maps.Clone(point.Payload)
						point.Payload["value"] = "e30=" // The new body is {}, with the same point ID.
						fixture.points[point.ID] = point
					}
					if test.name != "pending_writer_overlap_no_release" {
						releaseWriter()
					}
				}''')
    anchor = 'if test.name == "reset_during_first_read" || test.name == "vector_slot_required" {'
    source = replace_one(source, anchor, 'if pendingWriter || test.name == "reset_during_first_read" || test.name == "vector_slot_required" {\n'
                         '\t\t\t\tif pendingWriter {\n\t\t\t\t\to.semantic.profileGate.Lock()\n\t\t\t\t\twriteHeld.Store(true)\n'
                         '\t\t\t\t\tdefer releaseWriter()\n\t\t\t\t}')
    source = replace_one(source, "\t\t\t\tif hit || pointReads.Load() != test.wantPointRPC {",
                         "\t\t\t\tif hit != test.wantHit || pointReads.Load() != test.wantPointRPC {" )
    anchor = '\t\t\t\tif test.name == "reset_during_first_read" && (resetDeletes.Load() != 1'
    return replace_one(source, anchor, '\t\t\t\tif pendingWriter && firstReadWithWriter.Load() != (test.wantPointRPC > 0) {\n'
                       '\t\t\t\t\tt.Fatal("first point read did not observe the held write gate")\n\t\t\t\t}\n' + anchor)


def main():
    prior = PARENT / "overlay.json"
    receipt = json.loads((PARENT / "receipt.json").read_bytes())
    if any(sha256(PARENT / name) != value for name, value in receipt["outputs"].items()):
        raise ValueError("Frozen point hint artifacts changed")
    paths = json.loads(prior.read_bytes())["Replace"]
    points, probe, test = (Path(paths[str(CACHE / name)]) for name in
                           ("semantic_planning_points.go", "planning_point_gate_probe.go", "semantic_planning_points_test.go"))
    evidence = replace_one(probe.read_text("utf-8"), "type planningGateProbe struct {", "type planningGateProbe struct {\n"
                           "\tfirstProfileLockBusy bool\n\tfirstReadMS float64")
    evidence = replace_one(evidence, '"point_ids": p.pointIDs, "initial_read_invoked": p.initialReadInvoked,',
                           '"point_ids": p.pointIDs, "initial_read_invoked": p.initialReadInvoked,\n'
                           '\t\t"first_profile_lock_busy": p.firstProfileLockBusy, "first_read_ms": p.firstReadMS,')
    out = HERE / "point-first-read-overlap"
    out.mkdir()
    edits = {out / points.name: initial_read(points.read_text("utf-8")), out / probe.name: evidence,
             out / test.name: test_cases(test.read_text("utf-8"))}
    for path, content in edits.items():
        path.write_text(content, encoding="utf-8")
    paths.update({str(CACHE / path.name): str(path) for path in edits})
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps({"Replace": paths}), encoding="utf-8")
    tmp = out / "go-tmp"
    tmp.mkdir()
    env = os.environ | dict(GOTOOLCHAIN="go1.27.4", GOOS="windows", GOARCH="amd64", CGO_ENABLED="0",
                            GOCACHE=str(HERE / "qdrant-transport-probe/go-tmp/cache"),
                            GOTMPDIR=str(tmp), TMP=str(tmp), TEMP=str(tmp))
    subprocess.run([GO_BIN / "gofmt.exe", "-w", *edits], env=env, check=True)
    flags = ["-mod=readonly", "-overlay", overlay]
    log = out / "go-test.txt"
    with log.open("xb") as stream:
        subprocess.run([GO_BIN / "go.exe", "test", *flags, "-run",
                        "^Test(PlanningPoint|AuditPlanningHint|AuditPlanningGate|AuditProfileReadWait|SourceCorroborationStoredEvidence)",
                        "-count=3", "-v", "./internal/cache"], cwd=BASE, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True)
    exe = out / "gateway-point-first-read.exe"
    subprocess.run([GO_BIN / "go.exe", "build", *flags, "-trimpath", "-o", exe, "./cmd/gateway"], cwd=BASE, env=env, check=True)
    result = {"scope": "allow first point read under a pending profile write, retain final authority and lock checks",
              "pins": {str(p): sha256(p) for p in (Path(__file__), prior, points, probe, test)},
              "outputs": {p.name: sha256(p) for p in (*edits, overlay, log, exe)}}
    (out / "receipt.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out / "receipt.json")


if __name__ == "__main__":
    main()
