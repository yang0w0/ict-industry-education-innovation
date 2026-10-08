// --- 模块边界声明 ---
// 模块: M11 接入层 (internal/api/)
// 职责: 限定为隔离 HTTP 机制诊断提供默认关闭的缓存预置入口。
// 允许修改: 本文件、docs/interfaces/api.md。
// 禁止修改: 其他模块实现；缓存键和写入语义只调用 M8 契约。
// 接口文档: docs/interfaces/api.md
// ---

package api

import (
	"encoding/json"
	"io"
	"net"
	"net/http"
	"strings"

	"maas-smart-gateway/internal/cache"
	"maas-smart-gateway/internal/config"
)

type testCacheSeedRequest struct {
	Request       json.RawMessage `json:"request"`
	Response      json.RawMessage `json:"response"`
	ContentType   string          `json:"content_type"`
	StoreSemantic bool            `json:"store_semantic"`
}

// handleTestCacheSeed writes an exact response fixture through M8's existing
// Store path. The fixture entrance is intentionally restricted to loopback,
// authenticated test tenants, and test-prefixed models.
func (s *Server) handleTestCacheSeed(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		w.WriteHeader(http.StatusMethodNotAllowed)
		return
	}
	if !isLoopbackRemote(r.RemoteAddr) {
		http.Error(w, "test fixture route is loopback-only", http.StatusForbidden)
		return
	}
	if authErr := s.authorize(r); authErr != nil {
		WriteError(w, authErr)
		return
	}
	principal := s.principalFromRequest(r)
	if !strings.HasPrefix(principal.TenantID, "test-") {
		http.Error(w, "test tenant required", http.StatusForbidden)
		return
	}
	if s.cache == nil {
		http.Error(w, "cache is not enabled", http.StatusConflict)
		return
	}
	r.Body = http.MaxBytesReader(w, r.Body, 4<<20)
	defer r.Body.Close()
	body, err := io.ReadAll(r.Body)
	if err != nil {
		http.Error(w, "invalid fixture body", http.StatusBadRequest)
		return
	}
	var fixture testCacheSeedRequest
	if err := json.Unmarshal(body, &fixture); err != nil || len(fixture.Request) == 0 || len(fixture.Response) == 0 || !json.Valid(fixture.Response) {
		http.Error(w, "request and valid JSON response are required", http.StatusBadRequest)
		return
	}
	var req chatRequest
	if err := json.Unmarshal(fixture.Request, &req); err != nil || !strings.HasPrefix(req.Model, "test-") {
		http.Error(w, "test-prefixed model required", http.StatusBadRequest)
		return
	}
	cfg := s.cfg.Load()
	var modelCfg *config.ModelConfig
	for i := range cfg.Models {
		if cfg.Models[i].Name == req.Model {
			modelCfg = &cfg.Models[i]
			break
		}
	}
	if modelCfg == nil {
		http.Error(w, "test model is not configured", http.StatusBadRequest)
		return
	}
	lookup, err := s.buildLookup(req.Model, modelCfg, fixture.Request, req, r)
	if err != nil {
		http.Error(w, "fixture request cannot produce a cache key", http.StatusBadRequest)
		return
	}
	if !lookup.Cacheable {
		http.Error(w, "fixture request is not cacheable under the configured policy", http.StatusUnprocessableEntity)
		return
	}
	contentType := fixture.ContentType
	if contentType == "" {
		contentType = "application/json; charset=utf-8"
	}
	if fixture.StoreSemantic && !s.cfg.Load().Cache.L3.Enabled {
		http.Error(w, "semantic fixture requires enabled L3 on this test instance", http.StatusConflict)
		return
	}
	if err := s.cache.Store(lookup.Key, fixture.Response, contentType, false); err != nil {
		http.Error(w, "cache fixture store failed", http.StatusInternalServerError)
		return
	}
	if fixture.StoreSemantic {
		s.cache.StoreSemantic(cache.SemanticInputFromKeyInput(lookup.Input), fixture.Response, contentType)
	}
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusCreated)
	_ = json.NewEncoder(w).Encode(map[string]any{"stored": true, "key": lookup.Key.Hash})
}

func isLoopbackRemote(remote string) bool {
	host, _, err := net.SplitHostPort(remote)
	if err != nil {
		return false
	}
	ip := net.ParseIP(host)
	return ip != nil && ip.IsLoopback()
}
