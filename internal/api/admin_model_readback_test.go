package api

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/registry"
)

func TestAdminModelReadbackPreservesBackendAndCacheRevision(t *testing.T) {
	cfg := &config.Config{Auth: config.AuthConfig{AdminAPIKeys: []string{"candidate-admin-test-key"}}}
	s := New(cfg, nil, nil, nil)
	s.reg = registry.New(cfg, registry.Options{})
	model := config.ModelConfig{
		Name: "candidate-model", BackendModel: "actual-backend-model", CacheRevision: "candidate-task-revision",
		Endpoints: []config.EndpointConfig{{ID: "candidate-endpoint", URL: "http://127.0.0.1:1", Weight: 1}},
	}
	// Use the manager's explicit wire spellings against the real decoder. If the
	// configuration later gains JSON tags, this must fail rather than silently
	// adapting both sides of the test to incompatible names.
	body := []byte(`{"Name":"candidate-model","BackendModel":"actual-backend-model","CacheRevision":"candidate-task-revision","Endpoints":[{"ID":"candidate-endpoint","URL":"http://127.0.0.1:1","Weight":1,"MetricsAdapter":"vllm"}]}`)
	post := httptest.NewRequest(http.MethodPost, "/admin/models", bytes.NewReader(body))
	post.Header.Set("Authorization", "Bearer candidate-admin-test-key")
	w := httptest.NewRecorder()
	s.handleAdminModels(w, post)
	if w.Code != http.StatusOK {
		t.Fatalf("model registration failed: %d", w.Code)
	}
	get := httptest.NewRequest(http.MethodGet, "/admin/models", nil)
	get.Header.Set("Authorization", "Bearer candidate-admin-test-key")
	w = httptest.NewRecorder()
	s.handleAdminModels(w, get)
	var snapshot struct {
		OK     bool `json:"ok"`
		Models []struct {
			Name          string `json:"name"`
			BackendModel  string `json:"backend_model"`
			CacheRevision string `json:"cache_revision"`
			Endpoints     []struct {
				ID  string `json:"id"`
				URL string `json:"url"`
			} `json:"endpoints"`
		} `json:"models"`
	}
	if err := json.Unmarshal(w.Body.Bytes(), &snapshot); err != nil {
		t.Fatal(err)
	}
	if !snapshot.OK || len(snapshot.Models) != 1 {
		t.Fatal("registered model missing from authenticated readback")
	}
	got := snapshot.Models[0]
	if got.Name != model.Name || got.BackendModel != model.BackendModel || got.CacheRevision != model.CacheRevision || len(got.Endpoints) != 1 || got.Endpoints[0].ID != model.Endpoints[0].ID || got.Endpoints[0].URL != model.Endpoints[0].URL {
		t.Fatal("registered model, backend, cache identity or endpoint did not survive the real DTO wire round-trip")
	}
}
