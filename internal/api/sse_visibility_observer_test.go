package api

import (
	"bufio"
	"bytes"
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"

	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/registry"
)

func TestSSEVisibilityObserverBorrowsAndCompletesEvents(t *testing.T) {
	for _, nl := range []string{"\n", "\r\n"} {
		t.Run(strings.ReplaceAll(nl, "\n", "LF"), func(t *testing.T) {
			o := sseVisibilityObserver{limit: 1024}
			first := []byte(`data: {"choices":[{"delta":{"content":` + nl)
			second := []byte(`data: "visible"}}]}` + nl)
			before := append([]byte(nil), first...)
			if visible, _ := o.Observe(first); visible || &o.data[0] != &first[0] {
				t.Fatal("first line was copied or classified before its separator")
			}
			o.Observe([]byte(": ignored comment" + nl))
			if visible, _ := o.Observe(second); visible || &o.data[0] == &first[0] {
				t.Fatal("multi-data event did not use independent concatenation")
			}
			if !bytes.Equal(first, before) {
				t.Fatal("observer modified a forwarding line")
			}
			if visible, at := o.Observe([]byte(nl)); !visible || at.IsZero() {
				t.Fatal("complete multiline content was not observed")
			}
			if o.data != nil || o.combined || o.overflow {
				t.Fatal("completed event state leaked into the next event")
			}
			o.Observe([]byte(`data: {"choices":[{"delta":{"content":"not visible"}}]}` + nl))
			o.Observe([]byte("data: invalid second payload" + nl))
			if visible, _ := o.Observe([]byte(nl)); visible {
				t.Fatal("valid first JSON line made an invalid complete event visible")
			}
		})
	}
}

func TestSSEVisibilityObserverBoundsAndRecovers(t *testing.T) {
	o := sseVisibilityObserver{limit: 128}
	for i := 0; i < 100; i++ {
		o.Observe([]byte("data: bounded fragment\n"))
		if len(o.data) > o.limit || (o.combined && cap(o.data) > o.limit) {
			t.Fatal("multiline observation exceeded collector limit")
		}
	}
	if !o.overflow {
		t.Fatal("oversized event was not marked unknown")
	}
	if visible, _ := o.Observe([]byte("\n")); visible {
		t.Fatal("overflowed event was classified visible")
	}
	o.Observe([]byte(`data: {"choices":[{"delta":{"content":"visible"}}]}` + "\n"))
	if visible, _ := o.Observe([]byte("\n")); !visible {
		t.Fatal("overflow contaminated subsequent events")
	}
	o.Observe([]byte("data: " + strings.Repeat("x", 256) + "\n"))
	if o.data != nil || !o.overflow {
		t.Fatal("oversized first line was retained")
	}
}

type sseObservationGate struct {
	ch   chan struct{}
	once sync.Once
}

func (g *sseObservationGate) Release() { g.once.Do(func() { close(g.ch) }) }

func TestPipeStreamVisibleObservationAtCompleteHTTPEvent(t *testing.T) {
	cases := []struct {
		name, nl      string
		multiline     bool
		bufferedBlank bool
	}{
		{"LF-multiline-split", "\n", true, false},
		{"CRLF-multiline-split", "\r\n", true, false},
		{"LF-multiline-buffered", "\n", true, true},
		{"CRLF-multiline-buffered", "\r\n", true, true},
		{"LF-singleline-split", "\n", false, false},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			second, blank, done := &sseObservationGate{ch: make(chan struct{})}, &sseObservationGate{ch: make(chan struct{})}, &sseObservationGate{ch: make(chan struct{})}
			wait := func(r *http.Request, gate *sseObservationGate) bool {
				select {
				case <-gate.ch:
					return true
				case <-r.Context().Done():
					return false
				}
			}
			prelude := ": comment" + tc.nl + tc.nl + `data: {"choices":[{"delta":{"role":"assistant"}}]}` + tc.nl + tc.nl +
				`data: {"choices":[{"delta":{"content":"invalid-event"}}]}` + tc.nl + "data: not-json" + tc.nl + tc.nl
			first := `data: {"choices":[{"delta":{"content":"visible"}}]}` + tc.nl
			rest := ""
			if tc.multiline {
				first = `data: {"choices":[{"delta":{"content":` + tc.nl
				rest = `data: "visible"}}]}` + tc.nl
			}
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				_, _ = io.Copy(io.Discard, r.Body)
				w.Header().Set("Content-Type", "text/event-stream")
				_, _ = io.WriteString(w, prelude+first)
				w.(http.Flusher).Flush()
				if !wait(r, second) {
					return
				}
				if tc.bufferedBlank {
					_, _ = io.WriteString(w, rest+tc.nl)
					w.(http.Flusher).Flush()
				} else {
					_, _ = io.WriteString(w, rest)
					w.(http.Flusher).Flush()
					if !wait(r, blank) {
						return
					}
					_, _ = io.WriteString(w, tc.nl)
					w.(http.Flusher).Flush()
				}
				if wait(r, done) {
					// No trailing blank: exercise the synthesized DONE separator.
					_, _ = io.WriteString(w, "data: [DONE]"+tc.nl)
				}
			}))
			defer upstream.Close()
			adapter := backend.NewHTTPAdapterWithTimeout(time.Second)
			s := New(testConfig(), nil, adapter, nil)
			inst := &registry.Instance{ID: "sse-observer", Model: "m1", URL: upstream.URL}
			started := make(chan time.Time, 1)
			completed := make(chan map[string]any, 1)
			gateway := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				start := time.Now()
				started <- start
				resp, err := adapter.Do(r.Context(), inst.ID, upstream.URL, []byte(`{}`), true)
				if err != nil {
					http.Error(w, err.Error(), http.StatusBadGateway)
					return
				}
				defer resp.Close()
				inst.OnRequestStart()
				work := inst.BeginWork(100)
				defer work.Finish()
				fields := map[string]any{"model": "m1", "cache_status": cacheStatusDisabled}
				s.pipeStream(w, r, resp, fields, start, "observer-test", inst.ID, inst, nil, false, nil, streamCacheCtx{state: cacheStatusDisabled}, work)
				completed <- fields
			}))
			defer gateway.Close()
			defer func() { second.Release(); blank.Release(); done.Release() }()
			ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
			defer cancel()
			req, _ := http.NewRequestWithContext(ctx, http.MethodGet, gateway.URL, nil)
			response, err := gateway.Client().Do(req)
			if err != nil {
				t.Fatal(err)
			}
			defer response.Body.Close()
			reader := bufio.NewReader(response.Body)
			var received strings.Builder
			read := func(want string) {
				t.Helper()
				buf := make([]byte, len(want))
				if _, err := io.ReadFull(reader, buf); err != nil || string(buf) != want {
					t.Fatalf("line was delayed or changed: got=%q want=%q err=%v", buf, want, err)
				}
				received.Write(buf)
			}
			read(prelude + first) // Must arrive while all continuation gates are closed.
			if phase := inst.DecodeLoadSnapshot().ActiveDecode; phase != 0 {
				t.Fatalf("incomplete/role/comment/invalid event started decode: %d", phase)
			}
			boundaryLowerBound := time.Now()
			second.Release()
			if !tc.bufferedBlank {
				read(rest)
				if phase := inst.DecodeLoadSnapshot().ActiveDecode; phase != 0 {
					t.Fatalf("content was observed before its event separator: %d", phase)
				}
				boundaryLowerBound = time.Now()
				blank.Release()
			}
			if tc.bufferedBlank {
				read(rest + tc.nl)
			} else {
				read(tc.nl)
			}
			if phase := inst.DecodeLoadSnapshot().ActiveDecode; phase != 1 {
				t.Fatalf("complete visible event did not start decode: %d", phase)
			}
			done.Release()
			tail, err := io.ReadAll(reader)
			if err != nil {
				t.Fatal(err)
			}
			received.Write(tail)
			want := prelude + first + rest + tc.nl + "data: [DONE]" + tc.nl + tc.nl
			if received.String() != want {
				t.Fatalf("SSE bytes changed: got=%q want=%q", received.String(), want)
			}
			select {
			case fields := <-completed:
				elapsed, ok := fields["first_visible_ttft_ns"].(int64)
				if !ok || (<-started).Add(time.Duration(elapsed)).Before(boundaryLowerBound) {
					t.Fatalf("TTFT preceded complete event: %#v", fields["first_visible_ttft_ns"])
				}
				if fields["status"] != http.StatusOK {
					t.Fatalf("stream completion failed: %#v", fields)
				}
			case <-ctx.Done():
				t.Fatal("pipeStream did not complete")
			}
		})
	}
}

func BenchmarkSSEVisibilityObserverSingleData(b *testing.B) {
	line := []byte("data: {\"choices\":[{\"delta\":{\"content\":\"word\"}}]}\n")
	sep := []byte("\n")
	o := sseVisibilityObserver{limit: 1 << 20}
	b.ReportAllocs()
	for b.Loop() {
		o.Observe(line)
		o.Observe(sep)
	}
}
