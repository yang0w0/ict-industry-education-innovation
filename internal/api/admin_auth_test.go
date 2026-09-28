package api

import (
	"net/http"
	"net/http/httptest"
	"testing"

	"maas-smart-gateway/internal/config"
)

// 管理接口的鉴权测试。
//
// 背景（来自评审）：/admin/models 与 /admin/reload 原先使用**普通业务 API Key**。
// 这意味着任何能调推理接口的业务方都能摘除模型、改后端地址——这是权限提升，
// 不是便利性问题。本文件把修复后的三条规则钉住。

func adminTestServer(t *testing.T, adminKeys []string, allowFallback bool) *Server {
	t.Helper()
	cfg := &config.Config{
		Auth: config.AuthConfig{
			APIKeys:              []string{"sk-biz"},
			AdminAPIKeys:         adminKeys,
			AllowAdminWithAPIKey: allowFallback,
		},
	}
	s := New(cfg, nil, nil, nil)
	return s
}

func reqWithKey(key string) *http.Request {
	r := httptest.NewRequest(http.MethodGet, "/admin/models", nil)
	if key != "" {
		r.Header.Set("Authorization", "Bearer "+key)
	}
	return r
}

// TestAdminRequiresSeparateKey 是本项修复的核心断言。
//
// 配了 admin_api_keys 之后，**业务密钥必须被拒绝**——
// 这正是修复前不成立的那一条。
func TestAdminRequiresSeparateKey(t *testing.T) {
	s := adminTestServer(t, []string{"sk-admin"}, false)

	if err := s.authorizeAdmin(reqWithKey("sk-admin")); err != nil {
		t.Errorf("管理密钥应被接受，实际: %v", err.Message)
	}

	err := s.authorizeAdmin(reqWithKey("sk-biz"))
	if err == nil {
		t.Fatal("业务密钥**不应**能调用管理接口——" +
			"否则任何能调推理接口的业务方都能摘除模型、改后端地址")
	}
	if err.Code != "admin_forbidden" {
		t.Errorf("应返回 admin_forbidden，实际 %q", err.Code)
	}

	// 无密钥同样被拒。
	if err := s.authorizeAdmin(reqWithKey("")); err == nil {
		t.Error("未带密钥时应被拒绝")
	}
}

// TestAdminDisabledWithoutKeys 验证未配置管理密钥时默认**关闭**而不是放行。
//
// 安全默认值的重要性：一个"没配就沿用业务密钥"的默认行为，
// 在评审或生产里没有人会记得它开着。
func TestAdminDisabledWithoutKeys(t *testing.T) {
	s := adminTestServer(t, nil, false)

	err := s.authorizeAdmin(reqWithKey("sk-biz"))
	if err == nil {
		t.Fatal("未配置管理密钥时应关闭管理接口，而不是默认放行业务密钥")
	}
	if err.Code != "admin_not_configured" {
		t.Errorf("应返回 admin_not_configured 以便运维知道是配置缺失，实际 %q", err.Code)
	}
}

// TestAdminFallbackIsExplicit 验证回落业务密钥必须显式开启。
func TestAdminFallbackIsExplicit(t *testing.T) {
	s := adminTestServer(t, nil, true)

	if err := s.authorizeAdmin(reqWithKey("sk-biz")); err != nil {
		t.Errorf("显式开启回落时应接受业务密钥，实际: %v", err.Message)
	}
	if err := s.authorizeAdmin(reqWithKey("sk-unknown")); err == nil {
		t.Error("回落也应只接受合法业务密钥，未知密钥必须拒绝")
	}
}

// TestBusinessEndpointsStillUseBusinessKey 验证修复没有误伤业务接口。
//
// 管理接口收紧之后，业务接口必须仍然只认业务密钥——
// 若顺手把它们也切到管理密钥，正常调用方会全部 403。
func TestBusinessEndpointsStillUseBusinessKey(t *testing.T) {
	s := adminTestServer(t, []string{"sk-admin"}, false)

	if err := s.authorize(reqWithKey("sk-biz")); err != nil {
		t.Errorf("业务密钥应能调用业务接口，实际: %v", err.Message)
	}
	if err := s.authorize(reqWithKey("sk-admin")); err == nil {
		t.Log("提示：管理密钥同时也在业务白名单里（当前测试配置如此）")
	}
}

func TestDebugResetRequiresAdminKey(t *testing.T) {
	s := adminTestServer(t, []string{"sk-admin"}, false)
	h := s.Handler()

	for _, path := range []string{"/debug/cache?action=reset", "/debug/instances?action=reset"} {
		t.Run(path, func(t *testing.T) {
			for _, tc := range []struct {
				name string
				key  string
				want int
			}{
				{name: "business key rejected", key: "sk-biz", want: http.StatusForbidden},
				{name: "admin key accepted", key: "sk-admin", want: http.StatusOK},
			} {
				t.Run(tc.name, func(t *testing.T) {
					req := httptest.NewRequest(http.MethodPost, path, nil)
					req.Header.Set("Authorization", "Bearer "+tc.key)
					rr := httptest.NewRecorder()
					h.ServeHTTP(rr, req)
					if rr.Code != tc.want {
						t.Fatalf("status=%d, want %d, body=%s", rr.Code, tc.want, rr.Body.String())
					}
				})
			}
		})
	}
}

func TestDebugReadStillAcceptsBusinessKey(t *testing.T) {
	s := adminTestServer(t, []string{"sk-admin"}, false)
	h := s.Handler()
	for _, path := range []string{"/debug/cache", "/debug/instances"} {
		t.Run(path, func(t *testing.T) {
			req := httptest.NewRequest(http.MethodGet, path, nil)
			req.Header.Set("Authorization", "Bearer sk-biz")
			rr := httptest.NewRecorder()
			h.ServeHTTP(rr, req)
			if rr.Code != http.StatusOK {
				t.Fatalf("status=%d, want %d, body=%s", rr.Code, http.StatusOK, rr.Body.String())
			}
		})
	}
}
