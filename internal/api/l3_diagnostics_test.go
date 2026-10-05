package api

import (
	"net/http/httptest"
	"testing"
)

func TestL3DiagnosticsRequireOptInLoopbackAndTestScope(t *testing.T) {
	r := httptest.NewRequest("POST", "http://localhost/v1/chat/completions", nil)
	r.RemoteAddr = "127.0.0.1:45678"
	t.Setenv("MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS", "")
	if l3DiagnosticsAllowed(r, "test-tenant", "test-model") {
		t.Fatal("diagnostics must be disabled by default")
	}
	t.Setenv("MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS", "1")
	if !l3DiagnosticsAllowed(r, "test-tenant", "test-model") {
		t.Fatal("explicit loopback test scope should enable diagnostics")
	}
	if l3DiagnosticsAllowed(r, "customer-tenant", "test-model") || l3DiagnosticsAllowed(r, "test-tenant", "production-model") {
		t.Fatal("diagnostics must reject non-test scope")
	}
	r.RemoteAddr = "192.0.2.1:45678"
	if l3DiagnosticsAllowed(r, "test-tenant", "test-model") {
		t.Fatal("diagnostics must reject non-loopback peers")
	}
}
