package main

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"sync"
	"testing"
)

// Deliberately mirror the real M0 types' YAML-only tags, not the management
// service's JSON DTO. This catches encoding/json silently ignoring YAML names.
type gatewayYAMLModelContract struct {
	Name          string                        `yaml:"name"`
	BackendModel  string                        `yaml:"backend_model"`
	CacheRevision string                        `yaml:"cache_revision"`
	Endpoints     []gatewayYAMLEndpointContract `yaml:"endpoints"`
}
type gatewayYAMLEndpointContract struct {
	ID             string `yaml:"id"`
	URL            string `yaml:"url"`
	MetricsAdapter string `yaml:"metrics_adapter,omitempty"`
}

func gatewayTopologyFixture(model gatewayYAMLModelContract) map[string]any {
	endpoints := []any{}
	for _, e := range model.Endpoints {
		endpoints = append(endpoints, map[string]any{"id": e.ID, "url": e.URL, "healthy": true})
	}
	return map[string]any{"ok": true, "models": []any{map[string]any{"name": model.Name, "backend_model": model.BackendModel, "cache_revision": model.CacheRevision, "endpoints": endpoints}}}
}

func TestAdminRegistrationUsesActualGoJSONContract(t *testing.T) {
	want := gatewayModelRegistration{Name: "public-alias", BackendModel: "backend-model", CacheRevision: "task-revision", Endpoints: []gatewayEndpointRegistration{{ID: "owned-endpoint", URL: "http://127.0.0.1:61112", MetricsAdapter: "vllm"}}}
	b, e := json.Marshal(want)
	if e != nil {
		t.Fatal(e)
	}
	var actual gatewayYAMLModelContract
	if json.Unmarshal(b, &actual) != nil || actual.Name != want.Name || actual.BackendModel != want.BackendModel || actual.CacheRevision != want.CacheRevision || len(actual.Endpoints) != 1 || actual.Endpoints[0].ID != want.Endpoints[0].ID || actual.Endpoints[0].URL != want.Endpoints[0].URL || actual.Endpoints[0].MetricsAdapter != "vllm" {
		t.Fatal("registration keys do not bind to the gateway's YAML-only Go configuration")
	}
	var oldWire gatewayYAMLModelContract
	if json.Unmarshal([]byte(`{"name":"public-alias","backend_model":"backend-model","cache_revision":"task-revision","endpoints":[{"id":"owned-endpoint","url":"http://127.0.0.1:61112","metrics_adapter":"vllm"}]}`), &oldWire) != nil || oldWire.BackendModel != "" || oldWire.CacheRevision != "" || len(oldWire.Endpoints) != 1 || oldWire.Endpoints[0].MetricsAdapter != "" {
		t.Fatal("regression fixture does not reproduce the actual silently ignored YAML field names")
	}
}

func TestMockRegistrationReadsBackBackendAndEndpoint(t *testing.T) {
	m := testManager(t)
	m.adminKey = strings.Repeat("a", 32)
	q := taskRequest()
	q.Model = "public-mock-alias"
	m.resource.MockModel = "actual-mock-model"
	j := &job{id: strings.Repeat("d", 32)}
	if e := os.Mkdir(m.taskPath(j.id, ""), 0700); e != nil {
		t.Fatal(e)
	}
	var mu sync.Mutex
	var actual gatewayYAMLModelContract
	var revisionMismatch bool
	gateway := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/admin/models" {
			if !bearer(r, m.adminKey) {
				w.WriteHeader(401)
				return
			}
			if r.Method == "POST" {
				var body gatewayYAMLModelContract
				if json.NewDecoder(r.Body).Decode(&body) != nil {
					w.WriteHeader(400)
					return
				}
				mu.Lock()
				actual = body
				mu.Unlock()
				_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "persisted": false})
				return
			}
			mu.Lock()
			model := actual
			wrong := revisionMismatch
			mu.Unlock()
			if wrong {
				model.CacheRevision = "previous-task"
			}
			_ = json.NewEncoder(w).Encode(gatewayTopologyFixture(model))
			return
		}
		if r.URL.Path == "/debug/instances" {
			if !bearer(r, m.gatewayKey) {
				w.WriteHeader(401)
				return
			}
			mu.Lock()
			model := actual
			mu.Unlock()
			items := []any{}
			for _, e := range model.Endpoints {
				items = append(items, map[string]any{"id": e.ID, "model": model.Name, "healthy": true})
			}
			_ = json.NewEncoder(w).Encode(map[string]any{"enabled": true, "instances": items})
			return
		}
		w.WriteHeader(404)
	}))
	defer gateway.Close()
	m.c.GatewayURL = gateway.URL
	if !m.registerTaskMock(j, q) {
		t.Fatal("actual gateway JSON registration failed")
	}
	mu.Lock()
	model := actual
	mu.Unlock()
	if model.Name != q.Model || model.BackendModel != m.resource.MockModel || model.CacheRevision != "acceptance-task-"+j.id || model.Endpoints[0].MetricsAdapter != "vllm" {
		t.Fatal("mock model mapping, cache revision or metrics adapter was ignored")
	}
	want := gatewayModelRegistration{Name: model.Name, BackendModel: model.BackendModel, CacheRevision: model.CacheRevision, Endpoints: []gatewayEndpointRegistration{{ID: model.Endpoints[0].ID, URL: model.Endpoints[0].URL}}}
	mu.Lock()
	revisionMismatch = true
	mu.Unlock()
	if m.registrationMatches(context.Background(), want) {
		t.Fatal("readback accepted another task's cache revision")
	}
}

func TestRegistrationReadbackRejectsSilentlyIgnoredBackend(t *testing.T) {
	m := testManager(t)
	m.adminKey = strings.Repeat("a", 32)
	gateway := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "models": []any{map[string]any{"name": "alias", "backend_model": "", "endpoints": []any{map[string]any{"id": "id", "url": "http://127.0.0.1:61112"}}}}})
	}))
	defer gateway.Close()
	m.c.GatewayURL = gateway.URL
	want := gatewayModelRegistration{Name: "alias", BackendModel: "required-backend", CacheRevision: "new-revision", Endpoints: []gatewayEndpointRegistration{{ID: "id", URL: "http://127.0.0.1:61112"}}}
	if m.registrationMatches(context.Background(), want) {
		t.Fatal("HTTP 200 without decoded backend mapping was treated as usable")
	}
}
