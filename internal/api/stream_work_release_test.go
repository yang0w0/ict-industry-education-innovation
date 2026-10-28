package api

import (
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"

	"maas-smart-gateway/internal/accesslog"
	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/registry"
)

type terminalLogGate struct {
	entered chan struct{}
	release chan struct{}
	once    sync.Once
}

func (g *terminalLogGate) Write(p []byte) (int, error) {
	g.once.Do(func() { close(g.entered); <-g.release })
	return len(p), nil
}

type terminalErrorReader struct{}

func (terminalErrorReader) Read([]byte) (int, error) { return 0, errors.New("upstream read failed") }

func TestStreamReleasesWorkBeforeBlockedTerminalLog(t *testing.T) {
	for _, terminal := range []string{"done", "upstream_error", "read_error"} {
		t.Run(terminal, func(t *testing.T) {
			gate := &terminalLogGate{entered: make(chan struct{}), release: make(chan struct{})}
			defer close(gate.release)
			s := New(testConfig(), accesslog.New(gate, accesslog.LevelInfo), nil, nil)
			inst := &registry.Instance{ID: "release-test", Model: "m1"}
			inst.OnRequestStart()
			work := inst.BeginWork(100)
			work.StartDecode()
			calls := 0
			releaseWork := func() {
				if work != nil {
					s.releaseWork(work, inst.ID, nil)
					work = nil
					calls++
				}
			}
			var reader io.Reader = strings.NewReader("data: {\"choices\":[{\"delta\":{\"content\":\"ok\"}}]}\n\ndata: [DONE]\n\n")
			if terminal == "read_error" {
				reader = terminalErrorReader{}
			}
			response := &backend.Response{StatusCode: http.StatusOK, Stream: io.NopCloser(reader)}
			fields := map[string]any{"model": "m1", "cache_status": cacheStatusDisabled}
			finished := make(chan struct{})
			go func() {
				defer close(finished)
				defer releaseWork()
				s.pipeStream(httptest.NewRecorder(), httptest.NewRequest(http.MethodPost, "/", nil), response, fields, time.Now(), "release-test", inst.ID, inst, nil, terminal == "upstream_error", nil, streamCacheCtx{state: cacheStatusDisabled, releaseWork: releaseWork}, work)
			}()
			select {
			case <-gate.entered:
			case <-time.After(3 * time.Second):
				t.Fatal("terminal log was not reached")
			}
			// The blocked writer synchronizes after the release, before handler
			// defer cleanup. No timing assumption about when logging completes.
			view := inst.DecodeLoadSnapshot()
			if view.ActiveDecode != 0 || inst.TokensInflight() != 0 || inst.InFlight() != 0 || calls != 1 {
				t.Fatalf("completed work still owns capacity: decode=%d tokens=%d inflight=%d releases=%d", view.ActiveDecode, inst.TokensInflight(), inst.InFlight(), calls)
			}
			gate.release <- struct{}{}
			select {
			case <-finished:
			case <-time.After(3 * time.Second):
				t.Fatal("stream did not finish")
			}
			if calls != 1 {
				t.Fatal("handler defer released the same work twice")
			}
		})
	}
}
