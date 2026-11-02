package main

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
)

func TestLocalGatewayRouteDoesNotRequireForwardedBusinessAuthorization(t *testing.T) {
	m := testManager(t)
	m.adminKey = strings.Repeat("a", 32)
	var engineRequests atomic.Int64
	engine := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// The managed llama.cpp process is launched without an API key. The real
		// M3 contract creates a new upstream request without caller Authorization.
		if r.Header.Get("Authorization") != "" {
			t.Error("gateway business key leaked to local engine")
			w.WriteHeader(401)
			return
		}
		if r.URL.Path != "/v1/chat/completions" {
			w.WriteHeader(404)
			return
		}
		engineRequests.Add(1)
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = io.WriteString(w, "data: {\"choices\":[{\"delta\":{\"content\":\"local output\"}}]}\n\ndata: [DONE]\n\n")
	}))
	defer engine.Close()
	id := newID()
	record := localModelRecord{ID: id, ModelID: "local-" + id}
	connection := modelConnection{ID: id, ModelID: record.ModelID, BaseURL: engine.URL, Mode: "real", LocalProcessID: id}
	want := localGenerationRegistration(record, connection, strings.Repeat("d", 64))
	var mu sync.Mutex
	var actual gatewayYAMLModelContract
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
				_, _ = io.WriteString(w, `{"ok":true,"persisted":false}`)
				return
			}
			mu.Lock()
			model := actual
			mu.Unlock()
			_ = json.NewEncoder(w).Encode(gatewayTopologyFixture(model))
			return
		}
		if !bearer(r, m.gatewayKey) {
			w.WriteHeader(401)
			return
		}
		if r.URL.Path == "/debug/instances" {
			_ = json.NewEncoder(w).Encode(map[string]any{"enabled": true, "instances": []any{map[string]any{"id": "managed-" + id, "model": record.ModelID, "healthy": true}}})
			return
		}
		mu.Lock()
		model := actual
		mu.Unlock()
		if r.URL.Path != "/v1/chat/completions" || len(model.Endpoints) != 1 {
			w.WriteHeader(404)
			return
		}
		// Equivalent to the public M3 boundary: create the upstream request with
		// the selected endpoint/body, without copying frontend authentication.
		upstream, e := http.NewRequestWithContext(r.Context(), "POST", model.Endpoints[0].URL+"/v1/chat/completions", r.Body)
		if e != nil {
			w.WriteHeader(502)
			return
		}
		upstream.Header.Set("Content-Type", "application/json")
		response, e := http.DefaultClient.Do(upstream)
		if e != nil {
			w.WriteHeader(502)
			return
		}
		defer response.Body.Close()
		w.Header().Set("Content-Type", response.Header.Get("Content-Type"))
		w.WriteHeader(response.StatusCode)
		_, _ = io.Copy(w, response.Body)
	}))
	defer gateway.Close()
	m.c.GatewayURL = gateway.URL
	response, e := httpJSON(context.Background(), "POST", gateway.URL+"/admin/models", m.adminKey, want)
	if e != nil {
		t.Fatal(e)
	}
	response.Body.Close()
	if !m.registrationMatches(context.Background(), want) || !m.waitEndpoint(context.Background(), record.ModelID, "managed-"+id) {
		t.Fatal("local model registration did not survive topology and health verification")
	}
	probe := map[string]any{"model": record.ModelID, "stream": true, "messages": []any{map[string]string{"role": "user", "content": "test fixture"}}}
	response, e = httpJSON(context.Background(), "POST", gateway.URL+"/v1/chat/completions", "wrong-key", probe)
	if e != nil {
		t.Fatal(e)
	}
	status := response.StatusCode
	response.Body.Close()
	if status != 401 || engineRequests.Load() != 0 {
		t.Fatal("local route bypassed frontend gateway authentication")
	}
	response, e = httpJSON(context.Background(), "POST", gateway.URL+"/v1/chat/completions", m.gatewayKey, probe)
	if e != nil {
		t.Fatal(e)
	}
	defer response.Body.Close()
	if response.StatusCode != 200 || !validStream(response.Body) || engineRequests.Load() != 1 {
		t.Fatal("gateway readiness still depended on forwarding the frontend Bearer key")
	}
	if want.Endpoints[0].URL != engine.URL || strings.Contains(want.Endpoints[0].URL, "/connectors/") {
		t.Fatal("owned local engine was registered through the protected external connector")
	}
	if localGenerationRegistration(record, connection, strings.Repeat("d", 64)).CacheRevision == want.CacheRevision {
		t.Fatal("reload reused the previous cache identity")
	}
}
