package main

import (
	"bufio"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// This child exercises process orchestration only. It never runs a model or
// claims a formal performance PASS; its original result is deliberately FAIL.
func init() {
	if os.Getenv("ROUTECACHE_STANDARD_TEST_CHILD") != "1" {
		return
	}
	args := map[string]string{}
	for i := 1; i+1 < len(os.Args); i++ {
		if strings.HasPrefix(os.Args[i], "--") {
			args[os.Args[i]] = os.Args[i+1]
			i++
		}
	}
	b, e := os.ReadFile(args["--acceptance-bundle"])
	if e != nil {
		os.Exit(9)
	}
	var bundle standardBundle
	if json.Unmarshal(b, &bundle) != nil {
		os.Exit(9)
	}
	payloadBytes, _ := base64.StdEncoding.DecodeString(bundle.Payload)
	var payload standardPayload
	if json.Unmarshal(payloadBytes, &payload) != nil {
		os.Exit(9)
	}
	if os.Getenv("ROUTECACHE_STANDARD_TEST_TIMEOUT_CHILD") == "1" {
		// A compliant child still closes its original result after a timeout stop.
		// That closure must not erase the manager's independent deadline failure.
		if _, e := bufio.NewReader(os.Stdin).ReadString('\n'); e != nil {
			os.Exit(9)
		}
	}
	for i, window := range payload.Windows {
		for _, event := range []string{"window_started", "window_finished"} {
			b, _ := json.Marshal(standardRunnerEvent{Event: event, Window: i + 1, PairID: window.PairID, Arm: window.Arm})
			fmt.Println(string(b))
		}
	}
	valid := false
	result := standardRunnerResult{Schema: "routecache-standard-runner-result-v1", ApprovalSHA256: standardHash(payloadBytes), ResourceID: payload.ResourceID, ProtocolSHA256: payload.ProtocolSHA256, AccountingComplete: true, OutputsClosed: true, ResourceReleased: true, Validity: &valid, Verdict: "FAIL", Report: json.RawMessage(`{"test_fixture_only":true,"performance_claim":false}`)}
	data, _ := json.Marshal(result)
	if os.WriteFile(filepath.Join(args["--output-dir"], "result.json"), data, 0600) != nil {
		os.Exit(9)
	}
	b, _ = json.Marshal(standardRunnerEvent{Event: "FINALIZED", ResultSHA256: standardHash(data)})
	fmt.Println(string(b))
	os.Exit(0)
}

func signedStandardFixture(t *testing.T, m *Manager) standardBundle {
	t.Helper()
	now := time.Now().UTC()
	pub, private, e := ed25519.GenerateKey(rand.Reader)
	if e != nil {
		t.Fatal(e)
	}
	m.resource.Mode = "hybrid"
	m.adminKey = strings.Repeat("a", 32)
	m.c.StandardTrustedKeysFile = filepath.Join(m.c.DataDir, "standard-trust.json")
	if e := writeJSON(m.c.StandardTrustedKeysFile, map[string]any{"schema": "routecache-standard-trust-v1", "keys": []any{map[string]any{"id": "test-review-key", "public_key_base64": base64.StdEncoding.EncodeToString(pub), "not_before": now.Add(-time.Hour), "expires_at": now.Add(time.Hour), "revoked": false}}}); e != nil {
		t.Fatal(e)
	}
	executable, e := os.Executable()
	if e != nil {
		t.Fatal(e)
	}
	assets := map[string]string{"inputs.jsonl": "test-only-input\n", "configuration.json": `{"fixture_only":true}`, "protocol.json": `{"fixture_protocol_only":true}`}
	roles := map[string]string{"inputs.jsonl": "input", "configuration.json": "configuration", "protocol.json": "protocol"}
	files := []map[string]string{}
	envelopeFiles := []map[string]string{}
	for name, data := range assets {
		files = append(files, map[string]string{"name": name, "role": roles[name], "sha256": standardHash([]byte(data))})
		envelopeFiles = append(envelopeFiles, map[string]string{"name": name, "content_base64": base64.StdEncoding.EncodeToString([]byte(data))})
	}
	windows := []standardWindow{{PairID: "pair-1", Arm: "D", InputSHA256: standardHash([]byte(assets["inputs.jsonl"])), ConfigurationSHA256: standardHash([]byte(assets["configuration.json"]))}, {PairID: "pair-1", Arm: "O", InputSHA256: standardHash([]byte(assets["inputs.jsonl"])), ConfigurationSHA256: standardHash([]byte(assets["configuration.json"]))}}
	payload := map[string]any{"schema": "routecache-standard-approval-v1", "approval_id": "test-fixture-only", "resource_id": m.resource.ResourceID, "protocol_id": "fixture-protocol", "protocol_sha256": standardHash([]byte(assets["protocol.json"])), "runner_sha256": hashFile(executable), "backend_type": "real", "issued_at": now.Add(-time.Minute), "not_before": now.Add(-time.Minute), "expires_at": now.Add(time.Hour), "windows": windows, "files": files}
	data, _ := json.Marshal(payload)
	envelope := map[string]any{"schema": "routecache-standard-bundle-v1", "key_id": "test-review-key", "payload_base64": base64.StdEncoding.EncodeToString(data), "signature_base64": base64.StdEncoding.EncodeToString(ed25519.Sign(private, data)), "files": envelopeFiles}
	b, _ := json.Marshal(envelope)
	var bundle standardBundle
	_ = json.Unmarshal(b, &bundle)
	m.c.StandardRunnerManifest = filepath.Join(m.c.DataDir, "standard-runner.json")
	if e := writeJSON(m.c.StandardRunnerManifest, standardRunnerManifest{Schema: "routecache-standard-runner-v1", Enabled: true, RunnerPath: executable, RunnerSHA256: hashFile(executable), ProtocolID: "fixture-protocol", ProtocolSHA256: standardHash([]byte(assets["protocol.json"])), ResourceID: m.resource.ResourceID, MaxRunSeconds: 15, StopGraceSeconds: 1}); e != nil {
		t.Fatal(e)
	}
	return bundle
}

func TestStandardSignatureHashesValidityAndDeploymentRemainIndependent(t *testing.T) {
	m := testManager(t)
	bundle := signedStandardFixture(t, m)
	now := time.Now().UTC()
	a, _, _, e := m.verifyStandardBundle(bundle, now)
	if e != nil || a.State != "verified" || !a.ExecutionAdmitted {
		t.Fatalf("valid signed fixture not admitted: %+v %v", a, e)
	}
	if _, _, _, e := m.verifyStandardBundle(bundle, now.Add(2*time.Hour)); e == nil {
		t.Fatal("expired approval admitted")
	}
	copy := bundle
	copy.KeyID = "untrusted"
	if _, _, _, e := m.verifyStandardBundle(copy, now); e == nil {
		t.Fatal("unknown signing key admitted")
	}
	copy = bundle
	copy.Payload = base64.StdEncoding.EncodeToString([]byte("modified payload"))
	if _, _, _, e := m.verifyStandardBundle(copy, now); e == nil {
		t.Fatal("modified signed payload admitted")
	}
	original := bundle.Files[0].Content
	bundle.Files[0].Content = base64.StdEncoding.EncodeToString([]byte("modified asset"))
	if _, _, _, e := m.verifyStandardBundle(bundle, now); e == nil {
		t.Fatal("modified asset admitted")
	}
	bundle.Files[0].Content = original
	m.c.StandardRunnerManifest = ""
	a, _, _, e = m.verifyStandardBundle(bundle, now)
	if e != nil || a.State != "verified" || a.ExecutionAdmitted || len(a.Blockers) == 0 {
		t.Fatal("material verification was confused with deployment authorization")
	}
}

func TestStandardOwnedRunnerSerialResultAndIdempotentRecovery(t *testing.T) {
	t.Setenv("ROUTECACHE_STANDARD_TEST_CHILD", "1")
	m := testManager(t)
	bundle := signedStandardFixture(t, m)
	w := call(t, m, "POST", "/standard/import", "", bundle)
	var approval standardApproval
	if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &approval) != nil {
		t.Fatalf("import: %s", w.Body.String())
	}
	path := "/standard/approvals/" + approval.ID + "/execute"
	w = call(t, m, "POST", path, "standard-retry-fixture", struct{}{})
	var run standardRun
	if w.Code != 201 || json.Unmarshal(w.Body.Bytes(), &run) != nil {
		t.Fatalf("execute: %s", w.Body.String())
	}
	if w := call(t, m, "POST", path, "standard-retry-fixture", struct{}{}); w.Code != 200 || !strings.Contains(w.Body.String(), run.ID) {
		t.Fatal("retry dispatched another runner")
	}
	deadline := time.Now().Add(10 * time.Second)
	for time.Now().Before(deadline) {
		m.mu.Lock()
		state := m.standard.runs[run.ID].State
		busy := m.probeActive
		m.mu.Unlock()
		if !standardActive(state) && !busy {
			break
		}
		time.Sleep(10 * time.Millisecond)
	}
	w = call(t, m, "GET", "/standard/runs/"+run.ID, "", nil)
	_ = json.Unmarshal(w.Body.Bytes(), &run)
	if run.State != "completed" || !run.AccountingSealed || run.Validity == nil || *run.Validity || run.Verdict != "FAIL" || run.CompletedWindows != 2 {
		t.Fatalf("original failed runner result changed or not sealed: %s", w.Body.String())
	}
	resultPath := "/standard/runs/" + run.ID + "/result"
	if w := call(t, m, "GET", resultPath, "", nil); w.Code != 200 || !strings.Contains(w.Body.String(), `"test_fixture_only":true`) {
		t.Fatal("original runner result unavailable")
	}
	restored, e := newManager(m.c, m.token)
	if e != nil {
		t.Fatal(e)
	}
	if w := call(t, restored, "POST", path, "standard-retry-fixture", struct{}{}); w.Code != 200 || !strings.Contains(w.Body.String(), run.ID) {
		t.Fatal("restart lost standard idempotency")
	}
	if w := call(t, restored, "POST", "/standard/approvals/"+strings.Repeat("a", 64)+"/execute", "standard-retry-fixture", struct{}{}); w.Code != 409 {
		t.Fatal("same key admitted another approval")
	}
	if e := os.WriteFile(m.standardRunPath(run.ID, filepath.Join("output", "result.json")), []byte(`{"modified":true}`), 0600); e != nil {
		t.Fatal(e)
	}
	if w := call(t, restored, "GET", resultPath, "", nil); w.Code != 500 {
		t.Fatal("modified sealed runner result was served as original")
	}
}

func TestStandardRestartKeepsInterruptedLeaseAndRetryIdentity(t *testing.T) {
	m := testManager(t)
	id := newID()
	now := time.Now().UTC()
	if e := os.Mkdir(m.standardRunPath(id, ""), 0700); e != nil {
		t.Fatal(e)
	}
	run := &standardRun{ID: id, ApprovalID: strings.Repeat("b", 64), State: "running", Created: now, Updated: now, IdempotencyKey: "interrupted-standard-run"}
	if e := m.persistStandardRun(run); e != nil {
		t.Fatal(e)
	}
	if e := writeJSON(m.resource.LeasePath+".json", map[string]string{"run_id": id}); e != nil {
		t.Fatal(e)
	}
	restored, e := newManager(m.c, m.token)
	if e != nil {
		t.Fatal(e)
	}
	if !restored.blocked || restored.standard.runs[id].State != "interrupted" || restored.standard.runs[id].Validity != nil {
		t.Fatal("unknown runner ownership was promoted or automatically cleared")
	}
	if w := call(t, restored, "POST", "/standard/approvals/"+run.ApprovalID+"/execute", run.IdempotencyKey, struct{}{}); w.Code != 200 || !strings.Contains(w.Body.String(), id) {
		t.Fatal("interrupted retry dispatched a second run")
	}
	if _, e := os.Stat(m.resource.LeasePath + ".json"); e != nil {
		t.Fatal("unknown runner marker was removed")
	}
}

func TestStandardDeadlineRetainsFailureAfterCooperativeFinalizedResult(t *testing.T) {
	t.Setenv("ROUTECACHE_STANDARD_TEST_CHILD", "1")
	t.Setenv("ROUTECACHE_STANDARD_TEST_TIMEOUT_CHILD", "1")
	m := testManager(t)
	bundle := signedStandardFixture(t, m)
	b, e := os.ReadFile(m.c.StandardRunnerManifest)
	if e != nil {
		t.Fatal(e)
	}
	var manifest standardRunnerManifest
	if json.Unmarshal(b, &manifest) != nil {
		t.Fatal("bad fixture manifest")
	}
	manifest.MaxRunSeconds = 1
	if e := writeJSON(m.c.StandardRunnerManifest, manifest); e != nil {
		t.Fatal(e)
	}
	w := call(t, m, "POST", "/standard/import", "", bundle)
	var approval standardApproval
	if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &approval) != nil {
		t.Fatalf("import: %s", w.Body.String())
	}
	w = call(t, m, "POST", "/standard/approvals/"+approval.ID+"/execute", "standard-timeout-fixture", struct{}{})
	var run standardRun
	if w.Code != 201 || json.Unmarshal(w.Body.Bytes(), &run) != nil {
		t.Fatalf("execute: %s", w.Body.String())
	}
	until := time.Now().Add(8 * time.Second)
	for time.Now().Before(until) {
		m.mu.Lock()
		active := standardActive(m.standard.runs[run.ID].State) || m.probeActive
		m.mu.Unlock()
		if !active {
			break
		}
		time.Sleep(10 * time.Millisecond)
	}
	w = call(t, m, "GET", "/standard/runs/"+run.ID, "", nil)
	_ = json.Unmarshal(w.Body.Bytes(), &run)
	if run.State != "failed" || run.Validity != nil || run.AccountingSealed || run.ResultAvailable || !m.blocked || !strings.Contains(run.Message, "deadline") {
		t.Fatalf("cooperative timed-out runner was promoted: %s", w.Body.String())
	}
	if _, e := os.Stat(m.resource.LeasePath + ".json"); e != nil {
		t.Fatal("deadline failure cleared resource marker")
	}
	if _, e := os.Stat(m.standardRunPath(run.ID, filepath.Join("output", "result.json"))); e != nil {
		t.Fatal("original timed-out child output was discarded")
	}
}

func TestStandardEventSinkRejectsOverlappingOrReorderedWindows(t *testing.T) {
	windows := []standardWindow{{PairID: "p", Arm: "D"}, {PairID: "p", Arm: "O"}}
	for _, data := range []string{`{"event":"window_started","window_index":2,"pair_id":"p","arm":"O"}` + "\n", `{"event":"window_started","window_index":1,"pair_id":"p","arm":"D"}` + "\n" + `{"event":"window_started","window_index":2,"pair_id":"p","arm":"O"}` + "\n"} {
		sink := &standardEventSink{windows: windows}
		_, _ = sink.Write([]byte(data))
		if !sink.invalid {
			t.Fatal("parallel/reordered signed windows were accepted")
		}
	}
}
