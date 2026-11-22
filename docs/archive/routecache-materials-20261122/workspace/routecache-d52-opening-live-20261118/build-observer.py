"""Build an isolated Linux gateway from the sealed source and insert only passive measurement hooks."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
OFFLINE = HERE.parent/"routecache-c64-opening-20261118"
spec = importlib.util.spec_from_file_location("sealed_replay", OFFLINE/"replay.py")
sealed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sealed)


def insert(path, old, new, expected=1):
    data = path.read_text(encoding="utf-8")
    if data.count(old) != expected:
        raise ValueError(f"Unexpected insertion point in {path.name}")
    path.write_text(data.replace(old, new), encoding="utf-8", newline="\n")


def main():
    values, _, _, _ = sealed.verify_inputs()
    with tempfile.TemporaryDirectory(prefix="rc-d52-observer-") as directory:
        tree = sealed.materialize(HERE.parent/"routecache-stage-delivery-20261106/ch15-main", Path(directory))
        reg = tree/"internal/registry/registry.go"
        work = tree/"internal/registry/workload.go"
        routing = tree/"internal/routing/scheduler.go"
        api = tree/"internal/api/server.go"
        insert(reg, "type Signals struct {", 'type Signals struct {\n OpeningCompletedLoad int64 `json:"-"`\n OpeningLiveLoad int64 `json:"-"`')
        needle = "func (in *Instance) OnRequestEnd(alpha float64, ttftMS float64, failed bool) {\n\tin.mu.Lock()\n\tdefer in.mu.Unlock()"
        insert(reg, needle, needle+"\n\topeningLoadBeforeRelease := in.signals.Concurrency")
        insert(reg, "in.signals.LastSampleAt = time.Now()", "in.signals.LastSampleAt = time.Now()\n in.signals.OpeningCompletedLoad = openingLoadBeforeRelease", 2)
        insert(work, "sig.LiveTTFTAt = t.lastAt", "sig.LiveTTFTAt = t.lastAt\n sig.OpeningLiveLoad = sig.Concurrency")
        insert(routing, "type ScoreBreakdown struct {", 'type ScoreBreakdown struct {\n OpeningTTFTSource string `json:"-"`')
        insert(routing, "type Decision struct {", 'type Decision struct {\n Opening *OpeningPick `json:"-"`')
        insert(routing, "b.Cost = math.Max(b.Cost, observed)", 'b.Cost = math.Max(b.Cost, observed)\n b.OpeningTTFTSource = "completed"')
        insert(routing, "b.RawTTFTMS = b.Cost\n", 'b.RawTTFTMS = b.Cost\n b.OpeningTTFTSource = "live"\n')
        at = "s.finishDecodeGuardDecision(decision, c.InstanceID, decision.DecidedAt)"
        insert(routing, at, at+"\n decision.Opening = openingObservation(decision, candidates, cfg, preferred.InstanceID, firstTokenProbeID)")
        at = "func (s *Server) recordDecisionEvidence(fields map[string]any, dec *routing.Decision, selected string) {"
        insert(api, at, at+'''
            if dec != nil && dec.Opening != nil {
                prior, _ := fields["d52_opening_picks"].([]*routing.OpeningPick)
                fields["d52_opening_picks"] = append(prior, dec.Opening)
            }''')
        at = 'fields["backend_id"] = endpointID\n\t\t\tif attempt > 0 {'
        insert(api, at, '''fields["backend_id"] = endpointID
            if decision != nil && decision.Opening != nil {
                prior, _ := fields["d52_opening_origin"].([]map[string]any)
                fields["d52_opening_origin"] = append(prior, map[string]any{"pick_seq":decision.Opening.Sequence,
                    "node":endpointID, "attempt":attempt, "committed":lease != nil && lease.Committed(), "dispatch_unix_ns":time.Now().UnixNano()})
            }
            if attempt > 0 {''')
        observer = tree/"internal/routing/d52_opening_observer.go"
        shutil.copyfile(HERE/"observer.go", observer)
        env = dict(os.environ, GOTOOLCHAIN="go1.27.4", GOWORK="off", GOPROXY="off", GOFLAGS="", OPENING_INPUT=str(sealed.WORKLOAD),
                   OPENING_CONFIG=str(sealed.SEALED/"validation-enforce.yaml"),
                   OPENING_GROUPS=json.dumps(sealed.load(sealed.SEALED/"joint-enforce.json")["routing"]["first_token_joint"]["shared_gpu"]),
                   OPENING_TRACE=str(Path(directory)/"local.jsonl"))
        env["RC_OPENING_GPU_MAP"] = env["OPENING_GROUPS"]
        subprocess.run(["gofmt", "-w", *map(str, (reg, work, routing, api, observer))], check=True, cwd=tree)
        pattern = "^("+"|".join(sealed.TESTS)+")$"
        subprocess.run(["go", "test", "-count=1", "-tags=c64diagnostic", "-run", pattern, "./cmd/gateway", "./internal/routing"],
                       check=True, cwd=tree, env=env)
        expected = (OFFLINE/"picks.jsonl").read_text(encoding="utf-8").splitlines()
        actual = (Path(directory)/"local.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(actual) == len(expected) == 640
        for a, b in zip(actual, expected):
            raw, annotated = json.loads(a), json.loads(b)
            assert raw == {k: annotated[k] for k in raw}
        binary = HERE/"gateway-opening-linux"
        subprocess.run(["go", "build", "-trimpath", "-o", str(binary), "./cmd/gateway"], check=True, cwd=tree,
                       env=dict(env, GOOS="linux", GOARCH="amd64", CGO_ENABLED="0"))
        fields = dict(base=values["base_commit"], sealed_source_sha256=values["source_delta_sha256"], toolchain="go1.27.4",
                      binary_sha256=sealed.digest(binary), local_picks_identical=640, tests=sealed.TESTS,
                      observer_sha256=sealed.digest(HERE/"observer.go"), builder_sha256=sealed.digest(Path(__file__)),
                      instrumented_files={p.relative_to(tree).as_posix(): sealed.digest(p) for p in (reg, work, routing, api, observer)})
        (HERE/"observer-build.json").write_text(json.dumps(fields, indent=2), encoding="utf-8")
        print("Linux diagnostic built", fields["binary_sha256"])


if __name__ == "__main__":
    main()
