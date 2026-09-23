package api

import (
	"net/http/httptest"
	"testing"

	"maas-smart-gateway/internal/config"
)

// newIdentityServer 构造一个只用于身份推导测试的接入层。
//
// 这里刻意不装配调度器/缓存：本条链路只关心"租户标识从哪来"，
// 依赖越少，测试失败时的定位越直接。
func newIdentityServer(t *testing.T, auth config.AuthConfig) *Server {
	t.Helper()
	cfg := &config.Config{Auth: auth}
	return New(cfg, nil, nil, nil)
}

// TestPrincipalIgnoresSpoofedTenantHeader 是本轮修复的核心回归测试。
//
// 缺陷原状：tenantFromRequest 把 X-Tenant-Id 放在第一优先级且不校验来源，
// 于是**任何**持有合法密钥的调用方都能通过一个请求头把租户改成别人的。
// 租户是缓存键的第一个维度、也是限流的计价单位，因此这一个头同时突破了
// 两件事：读写别人的缓存命名空间、消耗别人的配额。
//
// 修复后的语义：租户来自**鉴权结果**，调用方不能自行声明。
func TestPrincipalIgnoresSpoofedTenantHeader(t *testing.T) {
	s := newIdentityServer(t, config.AuthConfig{
		APIKeys: []string{"sk-legit"},
		// 注意：没有配置 trusted_proxies。
	})

	r := httptest.NewRequest("POST", "/v1/chat/completions", nil)
	r.Header.Set("Authorization", "Bearer sk-legit")
	r.Header.Set("X-Tenant-Id", "victim-tenant") // 伪造：想读别人的缓存

	p := s.principalFromRequest(r)

	if p.TenantID == "victim-tenant" {
		t.Fatal("未配置可信代理时，X-Tenant-Id 绝不能被采信（否则缓存隔离与租户限流同时失效）")
	}
	if p.Source != "key_hash" {
		t.Errorf("租户应回退到由密钥派生，Source 应为 key_hash，实际 %q", p.Source)
	}
	if p.TenantID == "" {
		t.Error("租户标识不能为空——它是缓存键的第一个维度")
	}
}

// TestPrincipalFromConfiguredKeyMapping 验证显式映射优先。
func TestPrincipalFromConfiguredKeyMapping(t *testing.T) {
	s := newIdentityServer(t, config.AuthConfig{
		APIKeys:    []string{"sk-a", "sk-b"},
		KeyTenants: map[string]string{"sk-a": "tenant-a", "sk-b": "tenant-b"},
	})

	ra := httptest.NewRequest("POST", "/v1/chat/completions", nil)
	ra.Header.Set("Authorization", "Bearer sk-a")
	ra.Header.Set("X-Tenant-Id", "tenant-b") // 想冒充 b

	pa := s.principalFromRequest(ra)
	if pa.TenantID != "tenant-a" {
		t.Errorf("显式映射必须优先于请求头：期望 tenant-a，实际 %q", pa.TenantID)
	}
	if pa.Source != "key_map" {
		t.Errorf("Source 应为 key_map，实际 %q", pa.Source)
	}

	rb := httptest.NewRequest("POST", "/v1/chat/completions", nil)
	rb.Header.Set("Authorization", "Bearer sk-b")
	if pb := s.principalFromRequest(rb); pb.TenantID != "tenant-b" {
		t.Errorf("不同密钥应映射到不同租户，实际 %q", pb.TenantID)
	}
}

// TestPrincipalAcceptsTenantHeaderOnlyFromTrustedProxy 验证可信代理场景。
//
// 语义：代理已经完成鉴权与租户判定，把结论放在头里转发过来。
// 只有来源地址在 trusted_proxies 中时才采信它。
func TestPrincipalAcceptsTenantHeaderOnlyFromTrustedProxy(t *testing.T) {
	s := newIdentityServer(t, config.AuthConfig{
		APIKeys:        []string{"sk-legit"},
		TrustedProxies: []string{"127.0.0.1", "10.0.0.0/8"},
	})

	// httptest.NewRequest 的 RemoteAddr 是 192.0.2.1:1234 —— 不在可信列表里。
	r := httptest.NewRequest("POST", "/v1/chat/completions", nil)
	r.Header.Set("Authorization", "Bearer sk-legit")
	r.Header.Set("X-Tenant-Id", "from-proxy")
	if p := s.principalFromRequest(r); p.Source == "trusted_proxy" {
		t.Error("非可信来源不应采信 X-Tenant-Id")
	}

	// 来自可信代理：采信。
	r2 := httptest.NewRequest("POST", "/v1/chat/completions", nil)
	r2.RemoteAddr = "127.0.0.1:54321"
	r2.Header.Set("Authorization", "Bearer sk-legit")
	r2.Header.Set("X-Tenant-Id", "from-proxy")
	p2 := s.principalFromRequest(r2)
	if p2.TenantID != "from-proxy" || p2.Source != "trusted_proxy" {
		t.Errorf("可信代理转发的租户头应被采信，实际 tenant=%q source=%q", p2.TenantID, p2.Source)
	}

	// CIDR 匹配。
	r3 := httptest.NewRequest("POST", "/v1/chat/completions", nil)
	r3.RemoteAddr = "10.1.2.3:9999"
	r3.Header.Set("Authorization", "Bearer sk-legit")
	r3.Header.Set("X-Tenant-Id", "from-cidr")
	if p3 := s.principalFromRequest(r3); p3.Source != "trusted_proxy" {
		t.Errorf("CIDR 内的来源应被采信，实际 source=%q", p3.Source)
	}
}

// TestPrincipalAnonymousMode 验证匿名模式（仅开发环境）。
func TestPrincipalAnonymousMode(t *testing.T) {
	s := newIdentityServer(t, config.AuthConfig{AllowAnonymous: true})

	r := httptest.NewRequest("POST", "/v1/chat/completions", nil)
	r.Header.Set("X-Tenant-Id", "spoofed")
	p := s.principalFromRequest(r)

	if p.TenantID != "anonymous" {
		t.Errorf("匿名模式应使用固定命名空间，实际 %q", p.TenantID)
	}
	if p.Source != "anonymous" {
		t.Errorf("Source 应为 anonymous，实际 %q", p.Source)
	}
}

// TestPrincipalKeyHashIsStableAndDistinct 验证兜底标识的稳定性与隔离性。
//
// 稳定性是缓存能命中的前提：同一个密钥两次请求必须落在同一个命名空间。
// 隔离性是安全底线：不同密钥不能互相命中。
func TestPrincipalKeyHashIsStableAndDistinct(t *testing.T) {
	s := newIdentityServer(t, config.AuthConfig{APIKeys: []string{"sk-1", "sk-2"}})

	mk := func(key string) Principal {
		r := httptest.NewRequest("POST", "/v1/chat/completions", nil)
		r.Header.Set("Authorization", "Bearer "+key)
		return s.principalFromRequest(r)
	}

	if mk("sk-1").TenantID != mk("sk-1").TenantID {
		t.Error("同一密钥的租户标识必须稳定，否则缓存永远命中不了")
	}
	if mk("sk-1").TenantID == mk("sk-2").TenantID {
		t.Error("不同密钥必须落在不同命名空间，否则会跨租户串答案")
	}
	if mk("sk-1").KeyID == "" {
		t.Error("KeyID 应记录身份来源，供审计使用")
	}
}
