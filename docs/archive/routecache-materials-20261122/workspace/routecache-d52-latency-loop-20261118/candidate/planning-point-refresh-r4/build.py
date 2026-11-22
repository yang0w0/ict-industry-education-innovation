"""Build and verify a local planning-point refresh candidate from the sealed R3 overlay."""

import hashlib
import json
import os
import subprocess
from pathlib import Path, PureWindowsPath

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "steady-pack/src"
PARENT = HERE.parent / "planning-point-lookup-r3/local-verified"
PARENT_OVERLAY_SHA = "c190c3b5905f52a087057b3e77be182138aa481d684b1f4df20d89cb4635d0a5"
PARENT_GATEWAY_SHA = "d9ce939f0ca7386dae48d2b4af0871b3797cbe39e8d3b82c0b65423854f03261"
FLAG = "ROUTECACHE_PLANNING_RETAIN_REFRESH"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"parent source has drifted: {before[:100]}")
    return source.replace(before, after, 1)


def patch_semantic(source):
    source = replace(source, "\tindexSessionDigest [32]byte\n\toriginProof semanticOriginProof",
                     "\tindexSessionDigest [32]byte\n\toriginProof semanticOriginProof\n\tplanningSourceStamp string")
    source = replace(source, """	if planningPointLookup && s.opts.SourceCorroboration {
		finish := s.index.beginPlanningRefresh()
		defer finish()
	}
	generation, revision := s.index.refreshEpoch()
	var entries []semanticEntry
	var err error
	var completeProof bool
	if store, scoped := s.immediateRefreshStore(); scoped {
		entries, err = store.loadProfileIndex(ctx, s.opts.Stage1.IndexMaxEntries, &completeProof)
	} else {""", """	var planningEpoch uint64
	if planningPointLookup && s.opts.SourceCorroboration {
		var finish func()
		planningEpoch, finish = s.index.beginPlanningRefresh()
		defer finish()
	}
	generation, revision := s.index.refreshEpoch()
	var entries []semanticEntry
	var err error
	var completeProof bool
	store, immediate := s.immediateRefreshStore()
	if immediate || (store != nil && planningRetainRefresh && planningEpoch != 0) {
		entries, err = store.loadProfileIndex(ctx, s.opts.Stage1.IndexMaxEntries, &completeProof)
	} else {""")
    source = replace(source, """	if !s.index.loadContextGeneration(parent, entries, s.semanticQuiesceSignal(), generation, revision, completeProof) {""", """	if !planningRetainRefresh || !completeProof {
		planningEpoch = 0
	}
	if !s.index.loadContextGenerationWithPlanningProof(parent, entries, s.semanticQuiesceSignal(), generation, revision,
		immediate && completeProof, planningEpoch) {""")
    source = replace(source, """		store, scoped := s.immediateRefreshStore()
		var err error
		planningIndexPublished := false
		if scoped {""", """		store, scoped := s.immediateRefreshStore()
		planningPoints := store != nil && planningPointLookup && s.opts.SourceCorroboration && s.opts.Stage1.stage1Enabled()
		if planningPoints && planningRetainRefresh {
			e.planningSourceStamp = planningWriteStamp(e)
		}
		var err error
		planningIndexPublished := false
		if scoped {""")
    source = replace(source, """		} else if points, ok := s.store.(*qdrantSemanticStore); ok && planningPointLookup &&
			s.opts.SourceCorroboration && s.opts.Stage1.stage1Enabled() {
			ack := &qdrantProfileAcknowledgment{}
			err = points.put(writeCtx, e, ack)""", """		} else if planningPoints {
			ack := &qdrantProfileAcknowledgment{}
			err = store.put(writeCtx, e, ack)""")
    source = replace(source, """	body := map[string]any{
		"filter": map[string]any{"must": []map[string]any{{"key": "entry_kind", "match": map[string]string{"value": "routecache_semantic"}}}},
		"limit":  limit,
		"with_payload": map[string]any{"include": []string{
			"tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
			"constraint_scope", "extra_scope", "prompt_scope", "question", "evidence",
			"slots", "stored_at", "expires_at", "profile_identity_version", "session", "closed_context_free",
		}},
		"with_vector": false,
	}""", """	fields := []string{
		"tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
		"constraint_scope", "extra_scope", "prompt_scope", "question", "evidence",
		"slots", "stored_at", "expires_at", "profile_identity_version", "session", "closed_context_free",
	}
	if planningPointLookup && planningRetainRefresh && completeProof != nil {
		fields = append(fields, planningSourceStampField)
	}
	body := map[string]any{
		"filter":       map[string]any{"must": []map[string]any{{"key": "entry_kind", "match": map[string]string{"value": "routecache_semantic"}}}},
		"limit":        limit,
		"with_payload": map[string]any{"include": fields},
		"with_vector":  false,
	}""")
    source = replace(source, """		e.ID = p.ID
		// Keep the proof, not private history, in the vector-free index input.""", """		e.ID = p.ID
		e.planningSourceStamp, _ = p.Payload[planningSourceStampField].(string)
		// Keep the proof, not private history, in the vector-free index input.""")
    return replace(source, '''	payload["closed_context_free"] = e.taskContextFree && e.Evidence == "" && e.Session == ""''',
                   '''	if e.planningSourceStamp != "" {
		payload[planningSourceStampField] = e.planningSourceStamp
	}
	payload["closed_context_free"] = e.taskContextFree && e.Evidence == "" && e.Session == ""''')


def patch_points(source):
    source = replace(source, '\t"sort"\n\t"time"', '\t"sort"\n\t"strconv"\n\t"time"')
    source = replace(source, 'var planningPointLookup = os.Getenv("ROUTECACHE_PLANNING_POINT_LOOKUP") == "1"',
                     '''var planningPointLookup = os.Getenv("ROUTECACHE_PLANNING_POINT_LOOKUP") == "1"
var planningRetainRefresh = os.Getenv("ROUTECACHE_PLANNING_RETAIN_REFRESH") == "1"

const (
	planningSourceStampField = "planning_source_stamp_v1"
	planningSourceMaxAnswerBytes = 4096
)

// The scroll projection carries this stamp in place of the answer and origin
// proof. An index entry still needs a locally acknowledged, verified hint.
func planningWriteStamp(entry semanticEntry) string {
	if entry.Evidence != "" || entry.Session != "" || len(entry.Value) > planningSourceMaxAnswerBytes ||
		!entry.originProof.valid() {
		return ""
	}
	digest := sha256.New()
	for _, field := range [...]string{
		planningSourceStampField, entry.originProof.Request, entry.originProof.Prompt, entry.originProof.Context,
		entry.ContentType, strconv.FormatInt(entry.StoredAt.Unix(), 10), strconv.FormatInt(entry.ExpiresAt.Unix(), 10),
	} {
		writeSemanticRerankKey(digest, field)
	}
	_, _ = digest.Write(entry.Value)
	return hex.EncodeToString(digest.Sum(nil))
}''')
    source = replace(source, "\tmodel     [32]byte\n\tstoredAt  int64",
                     "\tmodel     [32]byte\n\tstamp     string\n\tstoredAt  int64")
    source = replace(source, "if limit == 0 || limit > 4096 {\n\t\tlimit = 4096",
                     "if limit == 0 || limit > planningSourceMaxAnswerBytes {\n\t\tlimit = planningSourceMaxAnswerBytes")
    source = replace(source, "model: sha256.Sum256([]byte(answer.Model)), storedAt: stored, expiresAt: expires,",
                     "model: sha256.Sum256([]byte(answer.Model)), stamp: entry.planningSourceStamp, storedAt: stored, expiresAt: expires,")
    return replace(source, """// Retire local hints even if a refresh fails. Scroll metadata is insufficient
// to reestablish the original completion after a potential overwrite.
func (x *semanticIndex) beginPlanningRefresh() func() {
	x.mu.Lock()
	x.planningEpoch++
	x.planningRefreshes++
	x.mu.Unlock()
	return func() {""", """// Retire local hints as soon as a refresh starts. Only a complete matching
// snapshot can carry an acknowledged hint into the new epoch.
func (x *semanticIndex) beginPlanningRefresh() (uint64, func()) {
	x.mu.Lock()
	x.planningEpoch++
	epoch := x.planningEpoch
	x.planningRefreshes++
	x.mu.Unlock()
	return epoch, func() {""")


def patch_stage1(source):
    old_signature = "func (x *semanticIndex) loadContextGeneration(ctx context.Context, entries []semanticEntry, stop <-chan struct{}, generation, revision uint64, completeProof bool) bool {"
    source = replace(source, old_signature, old_signature + """
	return x.loadContextGenerationWithPlanningProof(ctx, entries, stop, generation, revision, completeProof, 0)
}

func (x *semanticIndex) loadContextGenerationWithPlanningProof(ctx context.Context, entries []semanticEntry, stop <-chan struct{}, generation, revision uint64, completeProof bool, planningEpoch uint64) bool {""")
    source = replace(source, """	next := newSemanticIndex(x.opts, x.guardedIntegerProof)
	for _, e := range entries {""", """	next := newSemanticIndex(x.opts, x.guardedIntegerProof)
	var restore map[string]*planningSourceHint
	for _, e := range entries {""")
    source = replace(source, """			// Reusable postings do not establish the origin and answer
			// identity of a point observed by a scroll.
			entry.planningSource = nil""", """			if hint := entry.planningSource; planningEpoch != 0 && hint != nil &&
				hint.epoch == planningEpoch-1 && hint.stamp != "" && hint.stamp == e.planningSourceStamp &&
				hint.storedAt == e.StoredAt.Unix() && hint.expiresAt == e.ExpiresAt.Unix() {
				if restore == nil {
					restore = make(map[string]*planningSourceHint)
				}
				restore[entry.id] = hint
			}
			entry.planningSource = nil""")
    return replace(source, """	x.refreshProofReady = completeProof && revision == x.revision && next.ready &&
		len(next.entries) == len(entries) && !x.refreshWriteUnknown
	x.revision++""", """	stable := revision == x.revision && next.ready && len(next.entries) == len(entries) && !x.refreshWriteUnknown
	x.refreshProofReady = completeProof && stable
	if stable && planningEpoch == x.planningEpoch && x.planningRefreshes == 1 {
		for id, previous := range restore {
			if previous.expiresAt > next.refreshedAt.Unix() {
				entry := x.entries[id]
				hint := *previous
				hint.epoch = planningEpoch
				entry.planningSource = &hint
				x.entries[id] = entry
			}
		}
	}
	x.revision++""")


def patch_tests(source):
    source = replace(source, '\t"net/http/httptest"\n\t"sync/atomic"', '\t"net/http/httptest"\n\t"strings"\n\t"sync/atomic"')
    source = replace(source, """	oldPolicy, oldMode := planningPolicyDigest, planningPointLookup
	t.Cleanup(func() { planningPolicyDigest, planningPointLookup = oldPolicy, oldMode })""", """	oldPolicy, oldMode, oldRetain := planningPolicyDigest, planningPointLookup, planningRetainRefresh
	t.Cleanup(func() { planningPolicyDigest, planningPointLookup, planningRetainRefresh = oldPolicy, oldMode, oldRetain })""")
    source = replace(source, '\t\t{"refresh_drops_local_hints", 0, 1, true},', '''		{"refresh_drops_local_hints", 0, 1, true},
		{"refresh_retains_local_hints", 2, 0, true},
		{"refresh_changed_stamp", 0, 1, true},
		{"refresh_missing_stamp", 0, 1, true},
		{"refresh_unproved_snapshot", 0, 1, true},
		{"refresh_retained_confirm_changed", 2, 1, false},''')
    source = replace(source, 'planningPointLookup = test.name != "disabled"',
                     '''planningPointLookup = test.name != "disabled"
			refresh := strings.HasPrefix(test.name, "refresh_") || test.name == "scroll_other_replica"
			planningRetainRefresh = refresh && test.name != "refresh_drops_local_hints"''')
    source = replace(source, "\t\t\t\t\t\tpoints = append(points, corroborationPoint",
                     '''						if test.name == "refresh_changed_stamp" {
							payload[planningSourceStampField] = "changed"
						}
						if test.name == "refresh_missing_stamp" {
							delete(payload, planningSourceStampField)
						}
						points = append(points, corroborationPoint''')
    source = replace(source, '''					_ = json.NewEncoder(w).Encode(map[string]any{"status": "ok", "result": map[string]any{''', '''					status := "ok"
					if test.name == "refresh_unproved_snapshot" {
						status = "unproved"
					}
					_ = json.NewEncoder(w).Encode(map[string]any{"status": status, "result": map[string]any{''')
    source = replace(source, 'if test.name == "refresh_drops_local_hints" || test.name == "scroll_other_replica" {',
                     """if refresh {
				if test.name == "refresh_retains_local_hints" {
					o.semantic.warmIndex(ctx)
				}""")
    source = replace(source, 'if test.name == "retired_during_read" && read == 2 {',
                     'if (test.name == "retired_during_read" || test.name == "refresh_retained_confirm_changed") && read == 2 {')
    return source + """

func TestPlanningPointRefreshSnapshot(t *testing.T) {
	for _, name := range []string{"clean", "concurrent_write", "unknown_write", "overlapping_refresh", "expired"} {
		t.Run(name, func(t *testing.T) {
			index := newSemanticIndex(DefaultStage1Options(), false)
			entry := semanticEntry{ID: "point", Question: "question", planningSourceStamp: "verified",
				StoredAt: time.Now(), ExpiresAt: time.Now().Add(time.Hour)}
			if name == "expired" {
				entry.ExpiresAt = time.Now().Add(-time.Second)
			}
			hint := &planningSourceHint{stamp: entry.planningSourceStamp,
				storedAt: entry.StoredAt.Unix(), expiresAt: entry.ExpiresAt.Unix()}
			index.addPlanning(entry, hint)

			epoch, finish := index.beginPlanningRefresh()
			defer finish()
			generation, revision := index.refreshEpoch()
			switch name {
			case "concurrent_write":
				index.add(semanticEntry{ID: "other"})
			case "unknown_write":
				index.invalidateRefreshProof()
			case "overlapping_refresh":
				_, finishOther := index.beginPlanningRefresh()
				defer finishOther()
			}
			if !index.loadContextGenerationWithPlanningProof(context.Background(), []semanticEntry{entry}, nil,
				generation, revision, true, epoch) {
				t.Fatal("expected the normal metadata index to publish")
			}
			retained := index.entries[entry.ID].planningSource
			if (retained != nil) != (name == "clean") {
				t.Fatalf("retained hint = %v", retained)
			}
			if retained != nil && (retained == hint || retained.epoch != epoch || hint.epoch == epoch) {
				t.Fatal("the refreshed hint must be a separate snapshot")
			}
		})
	}
}
"""


def materialize(out):
    manifest_path = PARENT / "overlay.json"
    parent = json.loads((PARENT / "receipt.json").read_text("utf-8"))
    if sha(manifest_path) != PARENT_OVERLAY_SHA or sha(PARENT / "gateway-planning-point-lookup-r3") != PARENT_GATEWAY_SHA:
        raise ValueError("R3 archive hash mismatch")
    manifest = json.loads(manifest_path.read_text("utf-8"))
    patches = {f"{BASE / 'internal/cache' / name}": patch for name, patch in {
        "semantic.go": patch_semantic,
        "semantic_stage1.go": patch_stage1,
        "semantic_planning_points.go": patch_points,
        "semantic_planning_points_test.go": patch_tests,
    }.items()}

    def relocate(value):
        pieces = PureWindowsPath(value).parts
        return HERE.parent.joinpath(*pieces[pieces.index("candidate") + 1:])

    replacements, updated, inputs = {}, [], {}
    for key, value in manifest["Replace"].items():
        original, target = str(relocate(key)), relocate(value)
        if not target.is_file():
            raise FileNotFoundError(target)
        inputs[str(target.relative_to(HERE.parent))] = sha(target)
        if original in patches:
            if sha(target) != parent["sources_sha256"][target.name]:
                raise ValueError(f"R3 source hash mismatch: {target.name}")
            staged = out / Path(original).name
            staged.write_text(patches.pop(original)(target.read_text("utf-8")), encoding="utf-8", newline="\n")
            updated.append(staged)
            target = staged
        replacements[original] = str(target)
    if patches:
        raise ValueError(f"missing R3 source in overlay: {list(patches)}")
    subprocess.run(["gofmt", "-w", *map(str, updated)], check=True)
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps({"Replace": replacements}, indent=2) + "\n", encoding="utf-8", newline="\n")
    return overlay, updated, inputs


def main():
    if os.name != "nt":
        raise RuntimeError("Run this builder on the Windows host of the R3 archive")
    env = {**os.environ, "GOFLAGS": "", "GOENV": "off", "GOWORK": "off",
           "GOTOOLCHAIN": "go1.27.4", "GOPROXY": "off", "CGO_ENABLED": "0", "GOARCH": "amd64"}
    env.pop("GOOS", None)
    version = subprocess.check_output(["go", "version"], cwd=BASE, env=env, text=True).split()[2]
    if version != "go1.27.4":
        raise RuntimeError(f"expected the archived Go toolchain, got {version}")
    out = HERE / "local-verified"
    if (out / "receipt.json").exists():
        raise FileExistsError(out)
    out.mkdir(exist_ok=True)
    overlay, updated, inputs = materialize(out)
    log_path = out / "go-test.log"
    test_filter = "^Test(PlanningPoint|VerifiedPlanningLookup|PlanningDeferPreservesFallbackBudgetAndNonPlanningSpeculation|SourceCorroboration)"
    with log_path.open("wb") as log:
        subprocess.run(["go", "test", "-mod=readonly", "-overlay", str(overlay), "-count=1", "-v", "-run", test_filter, "./internal/cache"],
                       cwd=BASE, env={**env, FLAG: "0"}, check=True, stdout=log, stderr=subprocess.STDOUT)
    binaries = {}
    for target, name in (("windows", "gateway-r4.exe"), ("linux", "gateway-r4")):
        path = out / name
        subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-overlay", str(overlay), "-o", str(path), "./cmd/gateway"],
                       cwd=BASE, check=True, env={**env, "GOOS": target})
        binaries[name] = sha(path)
    receipt = {
        "scope": "local candidate builds with native Windows correctness tests",
        "parent_overlay_sha256": PARENT_OVERLAY_SHA, "parent_gateway_linux_sha256": PARENT_GATEWAY_SHA,
        "flag": FLAG, "default": "0", "go": version, "binaries_sha256": binaries,
        "source_sha256": {path.name: sha(path) for path in updated}, "overlay_sha256": sha(overlay),
        "r3_overlay_inputs_sha256": inputs, "go_test": test_filter, "go_test_log_sha256": sha(log_path),
    }
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(binaries))


if __name__ == "__main__":
    main()
