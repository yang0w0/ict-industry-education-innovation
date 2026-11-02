package main

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func basicMock() MockConfig {
	return MockConfig{Preset: "轻量正常服务", Seed: 20261102, PrefillMS: 120, DecodeMS: 8, TokensMin: 20, TokensMax: 80, BatchMax: 1, QueueThreshold: 16, QueueSlopeMS: 40, QueueCapMS: 1500, PrefixCapacity: 64, PrefixFactor: .25, MaxInflight: 200}
}
func testManager(t *testing.T) *Manager {
	t.Helper()
	root := t.TempDir()
	secret := filepath.Join(root, "gateway.key")
	if e := os.WriteFile(secret, []byte(strings.Repeat("g", 32)), 0600); e != nil {
		t.Fatal(e)
	}
	manifest := filepath.Join(root, "resource.json")
	if e := writeJSON(manifest, resourceManifest{Schema: "dedicated-installed-v1", ResourceID: "ci-owned-only", GatewayURL: "http://127.0.0.1:61111", Mode: "mock", LeasePath: filepath.Join(root, "resource.lock"), MockURL: "http://127.0.0.1:61112", MockPath: filepath.Join(root, "mock-unused"), MockModel: "test-model"}); e != nil {
		t.Fatal(e)
	}
	c := Config{DataDir: root, GatewayURL: "http://127.0.0.1:61111", GatewayKeyFile: secret, LoadgenPath: filepath.Join(root, "loadgen-unused"), ServerMode: "dedicated", ResourceManifest: manifest, MaxRequests: 4, MaxTraceBytes: 1 << 20, MaxHistory: 20, MaxSubscribers: 4, MaxTaskBytes: 64 << 20, RequestTimeoutSeconds: 1, DrainSeconds: 1}
	m, e := newManager(c, strings.Repeat("t", 32))
	if e != nil {
		t.Fatal(e)
	}
	m.launch = func(*job, TaskRequest) {}
	t.Cleanup(func() {
		m.mu.Lock()
		defer m.mu.Unlock()
		for _, j := range m.jobs {
			j.release(true)
		}
	})
	return m
}
func call(t *testing.T, m *Manager, method, path, key string, v any) *httptest.ResponseRecorder {
	t.Helper()
	b, _ := json.Marshal(v)
	req := httptest.NewRequest(method, "http://localhost/api/v1"+path, bytes.NewReader(b))
	req.Header.Set("Authorization", "Bearer "+m.token)
	if key != "" {
		req.Header.Set("Idempotency-Key", key)
	}
	w := httptest.NewRecorder()
	m.ServeHTTP(w, req)
	return w
}
func taskRequest() TaskRequest {
	c := basicMock()
	return TaskRequest{Mode: "mock", Kind: "custom", Model: "test-model", Concurrency: 1, Duration: 10, Inputs: []string{"hello\nworld"}, Mock: &c}
}

func TestAuthenticationAndInputValidation(t *testing.T) {
	m := testManager(t)
	w := httptest.NewRecorder()
	m.ServeHTTP(w, httptest.NewRequest("GET", "/api/v1/health", nil))
	if w.Code != 401 {
		t.Fatalf("health leaked without auth: %d", w.Code)
	}
	for _, n := range []int{0, 201, -1} {
		q := taskRequest()
		q.Concurrency = n
		if w := call(t, m, "POST", "/tasks", "invalid-params-01", q); w.Code != 400 {
			t.Fatalf("concurrency %d: %d", n, w.Code)
		}
	}
	q := taskRequest()
	q.Inputs = []string{"", strings.Repeat("x", 65537)}
	if e := validateRequest(q); e == nil || e.Line != 1 {
		t.Fatal("input location missing")
	}
	for _, b := range []string{`"\ud800"`, `"\udfff"`, `"\ud800\u0000"`} {
		if validSurrogates([]byte(b)) {
			t.Fatalf("accepted invalid surrogate: %s", b)
		}
	}
	if !validSurrogates([]byte(`"\ud83d\ude00\\ud800"`)) {
		t.Fatal("valid Unicode/literal escape rejected")
	}
	if validateRequest(taskRequest()) != nil {
		t.Fatal("valid multiline input rejected")
	}
}

func TestIdempotentCreateStopAndConflictingBody(t *testing.T) {
	m := testManager(t)
	q := taskRequest()
	w := call(t, m, "POST", "/tasks", "start-request-0001", q)
	if w.Code != 201 {
		t.Fatalf("create: %d %s", w.Code, w.Body.String())
	}
	var first Task
	if json.Unmarshal(w.Body.Bytes(), &first) != nil {
		t.Fatal("task JSON")
	}
	w = call(t, m, "POST", "/tasks", "start-request-0001", q)
	var same Task
	_ = json.Unmarshal(w.Body.Bytes(), &same)
	if w.Code != 200 || same.ID != first.ID {
		t.Fatal("duplicate create launched another task")
	}
	q.Concurrency = 2
	if w = call(t, m, "POST", "/tasks", "start-request-0001", q); w.Code != 409 {
		t.Fatal("same-key different-body accepted")
	}
	for i := 0; i < 2; i++ {
		w = call(t, m, "POST", "/tasks/"+first.ID+"/stop", "", map[string]any{})
		if w.Code != 200 {
			t.Fatal("duplicate stop failed")
		}
	}
	if len(m.jobs) != 1 || m.tasks[first.ID].State != "stop_requested" {
		t.Fatal("stop changed job identity")
	}
}

func TestConcurrentCreateOnlyOneResourceOwner(t *testing.T) {
	m := testManager(t)
	codes := make(chan int, 2)
	var wg sync.WaitGroup
	for _, key := range []string{"parallel-start-01", "parallel-start-02"} {
		wg.Add(1)
		go func(key string) { defer wg.Done(); codes <- call(t, m, "POST", "/tasks", key, taskRequest()).Code }(key)
	}
	wg.Wait()
	close(codes)
	created, busy := 0, 0
	for c := range codes {
		if c == 201 {
			created++
		}
		if c == 409 {
			busy++
		}
	}
	if created != 1 || busy != 1 || len(m.jobs) != 1 {
		t.Fatalf("created %d busy %d jobs %d", created, busy, len(m.jobs))
	}
}

func TestSharedResourcesAndUnsignedStandardStayClosed(t *testing.T) {
	m := testManager(t)
	m.resource = nil
	q := taskRequest()
	if w := call(t, m, "POST", "/tasks", "shared-start-001", q); w.Code != 409 {
		t.Fatal("shared load admitted")
	}
	if _, e := m.probeLease(); e == nil {
		t.Fatal("shared inference probe admitted")
	}
	q.Kind = "standard"
	if w := call(t, m, "POST", "/tasks", "standard-start-01", q); w.Code != 409 || !strings.Contains(w.Body.String(), "standard_not_admitted") {
		t.Fatal("unsigned standard admitted")
	}
}

func TestRestartKeepsUnknownTaskAndResourceLease(t *testing.T) {
	m := testManager(t)
	w := call(t, m, "POST", "/tasks", "restart-start-001", taskRequest())
	if w.Code != 201 {
		t.Fatal(w.Body.String())
	}
	var task Task
	_ = json.Unmarshal(w.Body.Bytes(), &task)
	m.jobs[task.ID].release(false)
	restarted, e := newManager(m.c, m.token)
	if e != nil {
		t.Fatal(e)
	}
	if restarted.tasks[task.ID].State != "interrupted" || restarted.tasks[task.ID].ReportAvailable || !restarted.blocked {
		t.Fatal("unknown run was silently completed/released")
	}
	if _, e = os.Stat(m.resource.LeasePath + ".json"); e != nil {
		t.Fatal("crash lease removed")
	}
	if w = call(t, restarted, "POST", "/tasks", "after-restart-01", taskRequest()); w.Code != 409 {
		t.Fatal("unreconciled lease admitted new load")
	}
}

func TestQuantilesRollingHTTPConcurrencyAndMissingTokens(t *testing.T) {
	start := time.Now().UTC().Add(-10 * time.Second)
	end := start.Add(10 * time.Second)
	one := start.Add(2 * time.Second)
	two := start.Add(7 * time.Second)
	ttft := 100.
	generation := 12.
	j := &job{planned: 4, control: controlReport{Granted: 3}, samples: map[int]liveSample{1: {Index: 1, Granted: true, Class: "success", Terminal: &one, TTFT: &ttft, Generation: &generation}, 3: {Index: 3, Granted: true, Class: "http_error", Failed: true, Terminal: &two}}, intervals: map[int]interval{1: {Start: start.Add(time.Second), Terminal: one}, 2: {Start: start.Add(9 * time.Second)}, 3: {Start: start.Add(6 * time.Second), Terminal: two}}}
	x := metrics(j, start, end)
	if x.Started != 3 || x.Completed != 2 || x.Succeeded != 1 || x.Failed != 1 || x.HTTPInflight != 1 || x.Unfinished != 1 || x.NotDispatched != 1 {
		t.Fatalf("accounting: %+v", x)
	}
	if x.TPOT.P99 != nil || x.Generation.P99 == nil || *x.Generation.P99 != 12 {
		t.Fatal("unreliable tokens fabricated TPOT")
	}
	rolling := metrics(j, start.Add(5*time.Second), end)
	if rolling.Completed != 1 || rolling.Succeeded != 0 || rolling.HTTPInflight != 1 {
		t.Fatal("rolling cumulative conflated")
	}
	values := make([]float64, 100)
	for i := range values {
		values[i] = float64(i + 1)
	}
	p := quantile(values, "ms", "test")
	if *p.P99 != 99 || p.Samples != 100 {
		t.Fatal("nearest rank wrong")
	}
}

func TestDiscoveryFailureThenManualConnectionUsesGateway(t *testing.T) {
	m := testManager(t)
	m.resource.Mode = "real"
	m.adminKey = strings.Repeat("a", 32)
	upstreamKey := "private-upstream-key"
	var upstreamInferences atomic.Int64
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/v1/models" {
			w.WriteHeader(http.StatusForbidden)
			return
		}
		if r.Header.Get("Authorization") != "Bearer "+upstreamKey {
			w.WriteHeader(401)
			return
		}
		upstreamInferences.Add(1)
		w.Header().Set("Content-Type", "text/event-stream")
		io.WriteString(w, "data: {\"choices\":[{\"delta\":{\"role\":\"assistant\"}}]}\n\ndata: {\"choices\":[{\"delta\":{\"content\":\"OK\"}}]}\n\ndata: [DONE]\n\n")
	}))
	defer upstream.Close()
	managerHTTP := httptest.NewServer(m)
	defer managerHTTP.Close()
	m.c.ConnectorURL = managerHTTP.URL
	endpoint := ""
	endpointID := ""
	var adminModel gatewayYAMLModelContract
	var serverState sync.Mutex
	var gatewayProbes atomic.Int64
	gateway := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/admin/models" {
			if !bearer(r, m.adminKey) {
				w.WriteHeader(401)
				return
			}
			if r.Method == "GET" {
				serverState.Lock()
				model := adminModel
				serverState.Unlock()
				_ = json.NewEncoder(w).Encode(gatewayTopologyFixture(model))
				return
			}
			var body gatewayYAMLModelContract
			if json.NewDecoder(r.Body).Decode(&body) != nil || len(body.Endpoints) == 0 {
				w.WriteHeader(400)
				return
			}
			serverState.Lock()
			adminModel = body
			endpoint = body.Endpoints[0].URL
			endpointID = body.Endpoints[0].ID
			serverState.Unlock()
			io.WriteString(w, `{"persisted":false}`)
			return
		}
		if r.URL.Path == "/debug/instances" {
			if !bearer(r, m.gatewayKey) {
				w.WriteHeader(401)
				return
			}
			serverState.Lock()
			id := endpointID
			serverState.Unlock()
			_ = json.NewEncoder(w).Encode(map[string]any{"enabled": true, "instances": []any{map[string]any{"id": id, "model": "manual-model", "healthy": true}}})
			return
		}
		gatewayProbes.Add(1)
		serverState.Lock()
		target := endpoint
		serverState.Unlock()
		req, _ := http.NewRequest("POST", target+"/v1/chat/completions", r.Body)
		req.Header.Set("Authorization", "Bearer "+m.gatewayKey)
		resp, e := http.DefaultClient.Do(req)
		if e != nil {
			w.WriteHeader(502)
			return
		}
		defer resp.Body.Close()
		w.Header().Set("Content-Type", resp.Header.Get("Content-Type"))
		w.WriteHeader(resp.StatusCode)
		io.Copy(w, resp.Body)
	}))
	defer gateway.Close()
	m.c.GatewayURL = gateway.URL
	w := call(t, m, "POST", "/model-connections/discover", "", map[string]any{"base_url": upstream.URL, "api_key": upstreamKey})
	if w.Code != 200 || !strings.Contains(w.Body.String(), `"discovery_available":false`) || upstreamInferences.Load() != 0 {
		t.Fatal("discovery inferred availability or ran inference")
	}
	var discovery struct {
		ID string `json:"discovery_id"`
	}
	if json.Unmarshal(w.Body.Bytes(), &discovery) != nil || discovery.ID == "" {
		t.Fatal("failed discovery did not preserve a private credential session")
	}
	w = call(t, m, "POST", "/model-connections", "", connectionRequest{BaseURL: upstream.URL, DiscoveryID: discovery.ID, ModelID: "manual-model", Default: true})
	if w.Code != 200 || gatewayProbes.Load() != 1 || upstreamInferences.Load() != 1 {
		t.Fatalf("manual gateway validation: %d %s, gateway=%d upstream=%d", w.Code, w.Body.String(), gatewayProbes.Load(), upstreamInferences.Load())
	}
	serverState.Lock()
	actualModel := adminModel
	serverState.Unlock()
	if actualModel.BackendModel != "manual-model" || actualModel.CacheRevision == "" {
		t.Fatal("gateway silently discarded model mapping or cache revision")
	}
	w = call(t, m, "GET", "/models", "", nil)
	if strings.Contains(w.Body.String(), upstreamKey) {
		t.Fatal("model secret leaked")
	}
	if _, code := m.resolveCredential(connectionRequest{BaseURL: upstream.URL, DiscoveryID: discovery.ID}); code != "credential_session_expired" {
		t.Fatal("used credential session retained")
	}
	if !strings.Contains(w.Body.String(), `"default_model_id":"manual-model"`) {
		t.Fatal("default model selection did not take effect")
	}
	serverState.Lock()
	healthURL := endpoint + "/health"
	serverState.Unlock()
	resp, e := http.Get(healthURL)
	if e != nil {
		t.Fatal(e)
	}
	resp.Body.Close()
	if resp.StatusCode != 200 || upstreamInferences.Load() != 1 {
		t.Fatal("connector collector health blocked or generated inference")
	}
	if validStream(strings.NewReader("data: {\"choices\":[{\"delta\":{\"role\":\"assistant\"}}]}\n\n")) {
		t.Fatal("role-only counted as useful content")
	}
	for _, body := range []string{"data: {\"choices\":[{\"delta\":{\"content\":\"partial\"}}]}\n\n", "data: {bad}\n\ndata: [DONE]\n\n", "data: {\"choices\":[{\"delta\":{\"content\":\"OK\"}}]}\n\ndata: [DONE]\n\ndata: {}\n\n"} {
		if validStream(strings.NewReader(body)) {
			t.Fatal("partial/malformed/after-DONE stream accepted")
		}
	}
}

func TestAccountedStopAndTimeoutAreNotEvidenceFailure(t *testing.T) {
	for code, outcome := range map[int]string{0: "completed", 1: "completed_with_failures", 2: "aborted", 3: "drain_timeout"} {
		if !accountedExit(code, outcome) {
			t.Fatalf("closed outcome incorrectly rejected: %d %s", code, outcome)
		}
	}
	if accountedExit(4, "control_failed") || accountedExit(2, "completed") || accountedExit(-1, "aborted") {
		t.Fatal("unknown or mismatched process outcome accepted")
	}
}

func TestQueuedSnapshotAndSSEReconnectKeepOneTask(t *testing.T) {
	m := testManager(t)
	w := call(t, m, "POST", "/tasks", "queued-observer-01", taskRequest())
	var task Task
	if w.Code != 201 || json.Unmarshal(w.Body.Bytes(), &task) != nil {
		t.Fatal("create failed")
	}
	s := m.snapshot(task.ID)
	if s.TaskID != task.ID || s.State != "queued" || !s.Provisional || s.Cumulative.TTFT.P99 != nil {
		t.Fatal("queued snapshot has empty identity or false completion")
	}
	for i := 0; i < 2; i++ {
		ctx, cancel := context.WithCancel(context.Background())
		cancel()
		req := httptest.NewRequest("GET", "/api/v1/tasks/"+task.ID+"/events", nil).WithContext(ctx)
		req.Header.Set("Authorization", "Bearer "+m.token)
		req.Header.Set("Last-Event-ID", "19")
		response := httptest.NewRecorder()
		m.ServeHTTP(response, req)
		if response.Code != 200 || !strings.Contains(response.Body.String(), task.ID) {
			t.Fatal("SSE failed to restore same aggregate")
		}
	}
	if len(m.tasks) != 1 || len(m.jobs) != 1 {
		t.Fatal("observation re-dispatched task")
	}
}

func TestDiscoveryCredentialExpiryAndBaseBinding(t *testing.T) {
	m := testManager(t)
	id, _, e := m.newCredential("https://example.invalid", "private-key")
	if e != nil {
		t.Fatal(e)
	}
	if key, code := m.resolveCredential(connectionRequest{BaseURL: "https://example.invalid", DiscoveryID: id}); code != "" || key != "private-key" {
		t.Fatal("server failed to retain discovery credential")
	}
	if _, code := m.resolveCredential(connectionRequest{BaseURL: "https://different.invalid", DiscoveryID: id}); code != "credential_session_mismatch" {
		t.Fatal("credential escaped its base URL")
	}
	if key, code := m.resolveCredential(connectionRequest{BaseURL: "https://example.invalid", DiscoveryID: id, APIKey: "replacement-key"}); code != "" || key != "replacement-key" {
		t.Fatal("explicit new credential ignored")
	}
	v := m.credentials[id]
	v.Expires = time.Now().Add(-time.Second)
	m.credentials[id] = v
	if _, code := m.resolveCredential(connectionRequest{BaseURL: v.BaseURL, DiscoveryID: id}); code != "credential_session_expired" {
		t.Fatal("expired discovery credential accepted")
	}
}
