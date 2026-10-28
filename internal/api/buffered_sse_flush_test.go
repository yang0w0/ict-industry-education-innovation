package api

import (
	"bufio"
	"bytes"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/registry"
)

type bufferedFlushRecorder struct {
	*httptest.ResponseRecorder
	bodies [][]byte
}

func (w *bufferedFlushRecorder) Flush() {
	w.bodies = append(w.bodies, bytes.Clone(w.Body.Bytes()))
	w.ResponseRecorder.Flush()
}

func TestBufferedSSEFlushPreservesFirstOutputAndAllEvents(t *testing.T) {
	first := "data: {\"choices\":[{\"delta\":{\"content\":\"first\"}}]}\n\n"
	rest := "data: {\"choices\":[{\"delta\":{\"content\":\"second\"}}]}\n\ndata: {\"choices\":[{\"delta\":{\"content\":\"third\"}}]}\n\ndata: [DONE]\n\n"
	payload := first + rest
	w := &bufferedFlushRecorder{ResponseRecorder: httptest.NewRecorder()}
	inst := &registry.Instance{ID: "buffered-flush", Model: "m1"}
	inst.OnRequestStart()
	work := inst.BeginWork(100)
	defer work.Finish()
	s := New(testConfig(), nil, nil, nil)
	fields := map[string]any{"model": "m1", "cache_status": cacheStatusDisabled}
	s.pipeStream(w, httptest.NewRequest(http.MethodPost, "/", nil), &backend.Response{StatusCode: http.StatusOK, Stream: io.NopCloser(strings.NewReader(payload))}, fields, time.Now(), "buffered-flush", inst.ID, inst, nil, false, nil, streamCacheCtx{state: cacheStatusDisabled}, work)
	if w.Body.String() != payload {
		t.Fatal("buffered flush changed the SSE byte sequence")
	}
	if len(w.bodies) != 3 || len(w.bodies[0]) != 0 || string(w.bodies[1]) != first || string(w.bodies[2]) != payload {
		t.Fatalf("first output must flush separately, followed by one buffered batch: %q", w.bodies)
	}
	if fields["chunks"] != int64(3) {
		t.Fatalf("buffering changed chunk accounting: %v", fields["chunks"])
	}
}

type bufferedLineProbe struct {
	reads int
	text  *strings.Reader
}

func (r *bufferedLineProbe) Read(p []byte) (int, error) { r.reads++; return r.text.Read(p) }

func TestBufferedSSELineProbeNeverReadsUpstream(t *testing.T) {
	for _, text := range []string{"", "data: partial", "data: complete\npartial"} {
		probe := &bufferedLineProbe{text: strings.NewReader(text)}
		reader := bufio.NewReader(probe)
		_, _ = reader.Peek(1)
		reads := probe.reads
		if got := bufferedSSELineReady(reader); got != strings.Contains(text, "\n") {
			t.Fatalf("text=%q ready=%v", text, got)
		}
		if probe.reads != reads {
			t.Fatal("buffer probe read or waited on upstream")
		}
	}
}
