package api

import (
	"net"
	"net/http"
	"syscall"
	"testing"

	"maas-smart-gateway/internal/registry"
)

func TestLocalDialExhaustionDoesNotTripHealthyBackend(t *testing.T) {
	localErr := &net.OpError{Op: "dial", Net: "tcp", Err: syscall.EADDRINUSE}
	ad := &scriptedAdapter{behaviour: map[string][]scriptedResult{
		"a": {{err: localErr}}, "b": {{err: localErr}},
	}}
	s, reg := retryTestServer(t, ad, nil)
	preferNodeA(t, reg)
	before := reg.Get("a").Snapshot().Signals
	budget := s.retryBudget.Snapshot()
	for range 6 {
		if rec := doChat(t, s, chatBody); rec.Code != http.StatusBadGateway {
			t.Fatalf("local failures must remain visible as 502, got %d", rec.Code)
		}
	}
	if ad.calls["a"] != 6 || ad.calls["b"] != 0 {
		t.Fatalf("local failure retried or healthy backend excluded: %#v", ad.calls)
	}
	if s.retryBudget.Snapshot() < budget {
		t.Fatal("local failures consumed the retry budget")
	}
	for _, id := range []string{"a", "b"} {
		in := reg.Get(id)
		view := in.Snapshot()
		if view.Breaker != registry.BreakerClosed || in.InFlightLeakCheck() != 0 || in.TokensInflight() != 0 {
			t.Fatalf("local error leaked work or opened backend breaker: %+v", view)
		}
	}
	after := reg.Get("a").Snapshot().Signals
	if after.EWMAErrorRate != before.EWMAErrorRate || after.EWMATTFTMS != before.EWMATTFTMS {
		t.Fatalf("local errors changed backend signals: before=%+v after=%+v", before, after)
	}
}
