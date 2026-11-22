"""Build an isolated r3 variant that records final source-read outcomes."""

import argparse
import json
import os
from pathlib import Path
import subprocess

from build_qdrant_diagnostic import CACHE, HERE, replace_one
from build_steady_guard import BASE
from replay import sha256


def instrument(source):
    old = "\tstore, ok := s.store.(semanticNarrower)\n\tif !ok {\n\t\treturn semanticReasonSourceChanged, nil\n\t}"
    new = """	store, ok := s.store.(semanticNarrower)
	if !ok {
		in.Diagnostic.Add("source_confirmation", map[string]any{"reason": "store_has_no_filtered_read"})
		return semanticReasonSourceChanged, nil
	}"""
    source = replace_one(source, old, new)
    old = "\t\t\tfound, err := store.SearchWithin(ctx, query, vector, 2, ids)\n\t\t\treturn found.Items, err"
    new = """			found, err := store.SearchWithin(ctx, query, vector, 2, ids)
			if in.Diagnostic != nil && (err != nil || len(found.Items) != 2) {
				in.Diagnostic.Add("source_confirmation_search", map[string]any{
					"returned_count": len(found.Items), "rejected_expired": found.ExpiredRejected, "rejected_fence": found.FenceRejected,
				})
			}
			return found.Items, err"""
    source = replace_one(source, old, new)
    old = "\tvar release func()\n\tif s.lifecycle == nil {\n\t\tif !s.profileGate.TryRLock() {"
    new = '''	var release func()
	var evidence map[string]any
	var reason string
	if in.Diagnostic != nil {
		start := time.Now()
		evidence = make(map[string]any)
		defer func() {
			evidence["reason"] = reason
			evidence["elapsed_ms"] = float64(time.Since(start).Microseconds()) / 1000
			in.Diagnostic.Add("source_confirmation", evidence)
		}()
	}
	if s.lifecycle == nil {
		if !s.profileGate.TryRLock() {
			reason = "profile_lock_busy"'''
    source = replace_one(source, old, new)
    old = "\tif err != nil || len(items) != 2 || ctx.Err() != nil || (in.reuseFinalFence != nil && !in.reuseFinalFence()) {\n\t\treturn semanticReasonSourceChanged, release\n\t}"
    new = """	if evidence != nil {
		evidence["returned_count"] = len(items)
	}
	switch {
	case err != nil:
		reason = "read_failed"
		if evidence != nil {
			evidence["kind"] = safeSemanticError(err)
			evidence["query_failure"] = qdrantQueryFailureFields(err)
		}
	case len(items) != 2:
		reason = "read_incomplete"
	case ctx.Err() != nil:
		reason = "context_done"
	case in.reuseFinalFence != nil && !in.reuseFinalFence():
		reason = "final_fence_changed"
	}
	if reason != "" {
		return semanticReasonSourceChanged, release
	}"""
    source = replace_one(source, old, new)
    old = """	if !firstCurrent || !secondCurrent {
		return semanticReasonSourceChanged, release
	}
	return 0, release"""
    new = """	if evidence != nil {
		evidence["first_current"] = firstCurrent
		evidence["second_current"] = secondCurrent
	}
	if !firstCurrent || !secondCurrent {
		reason = "source_snapshot_changed"
		return semanticReasonSourceChanged, release
	}
	reason = "confirmed"
	return 0, release"""
    return replace_one(source, old, new)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--profile-wait-ms", type=int, default=0, help="Opt-in isolated waiting budget")
    args = parser.parse_args()
    if args.profile_wait_ms < 0:
        parser.error("Waiting budget cannot be negative")
    out = args.out.resolve()
    out.mkdir()

    base_overlay = HERE / "qdrant-dedup/overlay.json"
    replacements = json.loads(base_overlay.read_bytes())["Replace"]
    target = str(CACHE / "semantic_corroboration.go")
    source = Path(replacements[target])
    patched = out / source.name
    corroboration = instrument(source.read_text("utf-8"))
    pins = [base_overlay, source]
    generated = [patched]
    helpers = [HERE / "source_confirmation_test.go"]
    if args.profile_wait_ms:
        core_target = str(CACHE / "semantic.go")
        core = Path(replacements[core_target])
        code = core.read_text("utf-8")
        field = "\tprofileGate       sync.RWMutex // Linearizes publication with Reset even without lifecycle."
        code = replace_one(code, field, field + "\n\tprofileWriteWake semanticProfileWriteWake")
        if code.count("s.profileGate.Unlock()") != 4:
            raise ValueError("Frozen profile publication and reset ownership differs")
        patched_core = out / "semantic_profile_wait.go"
        patched_core.write_text(code.replace("s.profileGate.Unlock()", "s.unlockProfileGate()"), encoding="utf-8")
        replacements[core_target] = str(patched_core)
        pins.append(core)
        generated.append(patched_core)
        helpers.extend(HERE / name for name in ("semantic_profile_read_wait.go", "semantic_profile_read_wait_test.go"))
        old = '\t\tif !s.profileGate.TryRLock() {\n\t\t\treason = "profile_lock_busy"'
        new = f'''		acquired := s.profileGate.TryRLock()
		if !acquired {{
			waitStarted := time.Now()
			acquired = s.waitForProfileRead(ctx, {args.profile_wait_ms}*time.Millisecond)
			if evidence != nil {{
				evidence["profile_wait_ms"] = float64(time.Since(waitStarted).Microseconds()) / 1000
			}}
		}}
		if !acquired {{
			reason = "profile_lock_busy"'''
        corroboration = replace_one(corroboration, old, new)
    patched.write_text(corroboration, encoding="utf-8")
    replacements[target] = str(patched)
    for helper in helpers:
        replacements[str(CACHE / helper.name)] = str(helper)
    pins.extend(helpers)
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps({"Replace": replacements}), encoding="utf-8")

    env = os.environ | dict(GOTOOLCHAIN="go1.27.4", GOOS="windows", GOARCH="amd64", CGO_ENABLED="0")
    flags = ["-mod=readonly", "-overlay", str(overlay)]
    pattern = "^Test(AuditSourceConfirmation|AuditProfileReadWait|SourceCorroborationStoredEvidence|PlanningPoint)"
    log = out / "go-test.txt"
    with log.open("xb") as stream:
        subprocess.run(["go", "test", *flags, "-run", pattern, "-count=3", "-v", "./internal/cache"],
                       cwd=BASE, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True)
    exe = out / "gateway-source-diagnostic.exe"
    subprocess.run(["go", "build", *flags, "-trimpath", "-o", str(exe), "./cmd/gateway"], cwd=BASE, env=env, check=True)
    result = {"scope": "final source validation telemetry and isolated waiting trial",
              "profile_wait_ms": args.profile_wait_ms, "pins": {str(path): sha256(path) for path in pins},
              "output": {path.name: sha256(path) for path in (*generated, overlay, log, exe)}}
    (out / "receipt.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
